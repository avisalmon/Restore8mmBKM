"""
run_keep.py — B8 face restoration runner (KEEP), called as a subprocess.

Runner contract (file-based, no pipes):
    --stage NAME --in PATH --out PATH [--log PATH]
    exit 0 on success.

This runs in runners/keep/env (its own CUDA torch), NOT the orchestrator env.

Two modes, chosen by the recipe's faces params ("mode"):

  "tracks" (December 2026, tier 1 item 4): every face in the shot, one restoration per
      face track. tracks.py finds and follows each face (YuNet, CPU), cuts a steady square
      window per track as 512 px frames, KEEP restores that short clip (one big centred face,
      a window of --max_length frames on the GPU), and the result is pasted back blended
      at `blend` only where KEEP changed pixels. Memory is one track window, not the shot;
      the restorer never reads or writes a full (4K after upscale) frame.
  "whole" (the old path): KEEP's own driver on the full frames: the largest face only,
      the whole shot stacked on the GPU, a Haar size gate in front of it.

Both: decode the lossless input MKV to PNG frames (KEEP's CLI reads folders and mp4, not
mkv), run, encode the frames back to lossless FFV1 at the original fps.

Graceful fallback: if KEEP errors, finds no faces, or returns a different frame count, the
shot (or in tracks mode, that track) passes through untouched and the runner exits 0, so a
face-free shot never fails the reel. A bad recipe parameter is a real error (exit 2).

The log carries a timing line per phase: decode, detect, each track's KEEP run, paste,
encode. That is the profile the December 2026 review asked for.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import cv2

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import tracks as T  # noqa: E402

REPO = HERE / "repo"
INFERENCE = REPO / "inference_keep.py"
PYTHON = sys.executable           # this runner's own interpreter (keep env)

MODES = ("tracks", "whole")
DEFAULT_MODE = "whole"            # flips to "tracks" when the A/B on the sample has been judged

# --- "whole" mode knobs -------------------------------------------------------
MAX_LENGTH = 16                   # temporal chunk size; lower for tighter VRAM
MIN_FACE_HEIGHT_FRAC = 0.10       # Haar gate: restore only shots with a sustained face this tall
MIN_BIG_FACE_FRAC = 0.30          # ... present in at least this fraction of sampled frames

# Detection tuning for soft/distant 8mm faces (read by patched KEEP via env):
CONF_THRESHOLD = 0.5
EYE_DIST = 2.0


def _log(log, msg: str) -> None:
    line = f"[keep] {msg}\n"
    if log:
        log.write(line.encode())
        log.flush()
    sys.stderr.write(line)


def probe_fps(src: Path) -> str:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=r_frame_rate", "-of", "csv=p=0", str(src)],
        capture_output=True, text=True,
    ).stdout.strip()
    return out if "/" in out else "20/1"


def count_frames(path: Path) -> int:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
         "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True,
    ).stdout.strip()
    return int(out) if out.isdigit() else 0


def copy_lossless(src: Path, dst: Path, log) -> int:
    rc = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-c", "copy", str(dst)],
        stdout=subprocess.DEVNULL, stderr=log or subprocess.DEVNULL,
    ).returncode
    if rc != 0:
        shutil.copyfile(src, dst)
    return 0


def decode(src: Path, frames: Path, log) -> bool:
    rc = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-start_number", "0", str(frames / "%08d.png")],
        stdout=subprocess.DEVNULL, stderr=log or subprocess.DEVNULL,
    ).returncode
    return rc == 0


def encode(frames: Path, fps: str, dst: Path, log) -> bool:
    rc = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-framerate", fps, "-start_number", "0",
         "-i", str(frames / "%08d.png"), "-c:v", "ffv1", "-level", "3", "-g", "1", str(dst)],
        stdout=subprocess.DEVNULL, stderr=log or subprocess.DEVNULL,
    ).returncode
    return rc == 0


def run_keep(folder: Path, outdir: Path, max_length: int, log) -> list[Path]:
    """KEEP's own driver on a folder of frames; the pasted-back frames it wrote, in order."""
    env = {**os.environ, "KEEP_CONF_THRESHOLD": str(CONF_THRESHOLD), "KEEP_EYE_DIST": str(EYE_DIST)}
    rc = subprocess.run(
        [PYTHON, str(INFERENCE), "-i", str(folder), "-o", str(outdir), "-s", "1",
         "--max_length", str(max_length)],
        cwd=str(REPO), env=env, stdout=log or subprocess.DEVNULL,
        stderr=subprocess.STDOUT if log else subprocess.DEVNULL,
    ).returncode
    if rc != 0:
        _log(log, f"KEEP inference rc={rc}")
        return []
    return sorted((outdir / folder.name / "final_results").glob("*.png"))


# ----------------------------------------------------------------------------- whole mode

def _has_big_face(frames_dir: Path, log, sample_every: int = 4) -> bool:
    """Haar size gate of the old path: restore the shot only if a face taller than
    MIN_FACE_HEIGHT_FRAC is present in at least MIN_BIG_FACE_FRAC of the sampled frames."""
    try:
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        if cascade.empty():
            return True
        pngs = sorted(frames_dir.glob("*.png"))[::sample_every]
        n_total = n_big = 0
        biggest = 0.0
        for p in pngs:
            img = cv2.imread(str(p))
            if img is None:
                continue
            n_total += 1
            fh = img.shape[0]
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(24, 24))
            big = False
            for (_, _, _, h) in faces:
                biggest = max(biggest, h / fh)
                big = big or h >= int(MIN_FACE_HEIGHT_FRAC * fh)
            n_big += big
        frac = (n_big / n_total) if n_total else 0.0
        if frac >= MIN_BIG_FACE_FRAC:
            return True
        _log(log, f"big face in {frac * 100:.0f}% of frames (< {MIN_BIG_FACE_FRAC * 100:.0f}% gate); "
                  f"largest ~{biggest * 100:.1f}%")
        return False
    except Exception as e:
        _log(log, f"face gate error {e!r} -> assume faces present")
        return True


def restore_whole(src: Path, dst: Path, frames: Path, outdir: Path, fps: str, n_in: int,
                  params: dict, log) -> int:
    if not _has_big_face(frames, log):
        _log(log, "face-size gate: no big-enough face -> passthrough (skip KEEP)")
        return copy_lossless(src, dst, log)
    t0 = time.time()
    pngs = run_keep(frames, outdir, int(params.get("max_length", MAX_LENGTH)), log)
    _log(log, f"timing keep_whole {time.time() - t0:.1f}s")
    if not pngs:
        _log(log, "no faces / no final_results -> passthrough")
        return copy_lossless(src, dst, log)
    if n_in and len(pngs) != n_in:
        _log(log, f"frame count mismatch ({len(pngs)} != {n_in}) -> passthrough")
        return copy_lossless(src, dst, log)
    t0 = time.time()
    if not encode(pngs[0].parent, fps, dst, log):
        _log(log, "encode failed -> passthrough")
        return copy_lossless(src, dst, log)
    _log(log, f"timing encode {time.time() - t0:.1f}s")
    _log(log, f"restored {len(pngs)} frames -> {dst.name}")
    return 0


# ----------------------------------------------------------------------------- tracks mode

def _frame_path(frames: Path, i: int) -> Path:
    return frames / f"{i:08d}.png"


def restore_tracks(src: Path, dst: Path, frames: Path, outdir: Path, fps: str, n_in: int,
                   params: dict, log) -> int:
    blend = float(params.get("blend", 0.75))
    min_face_frac = float(params.get("min_face_frac", 0.08))
    max_tracks = int(params.get("max_tracks", 6))
    max_length = int(params.get("max_length", 12))
    scale = float(params.get("scale", 2.2))
    every = int(params.get("detect_every", 2))
    if not (0.0 < blend <= 1.0):
        raise ValueError(f"faces: blend must be in (0, 1], got {blend}")

    # 1) detect and track, on the CPU, reading only every `every`-th frame
    t0 = time.time()

    probe = cv2.imread(str(_frame_path(frames, 0)))
    if probe is None:
        _log(log, "no frames decoded -> passthrough")
        return copy_lossless(src, dst, log)
    h, w = probe.shape[:2]
    sampled = (cv2.imread(str(_frame_path(frames, i))) if i % every == 0 else None for i in range(n_in))
    dets, _, _ = T.detect_sequence(sampled, every=every)
    all_tracks = T.build_tracks(dets, n_in)
    kept, why = T.select_tracks(all_tracks, h, min_face_frac=min_face_frac, max_tracks=max_tracks)
    _log(log, f"timing detect+track {time.time() - t0:.1f}s: {len(all_tracks)} tracks, {len(kept)} to restore")
    for t in kept:
        _log(log, f"track {t.id}: frames {t.start}-{t.end}, face {t.height / h * 100:.1f}% of height, "
                  f"seen on {t.hits}/{len(t.boxes)} frames")
    for line in why:
        _log(log, line)
    if not kept:
        _log(log, "no face worth restoring -> passthrough")
        return copy_lossless(src, dst, log)

    # 2) cut every track's windows from the ORIGINAL frames before any paste
    windows = {t.id: T.crop_windows(t, w, h, scale) for t in kept}
    crops_root = outdir.parent / "crops"
    for t in kept:
        folder = crops_root / f"track_{t.id:02d}"
        folder.mkdir(parents=True, exist_ok=True)
        for j in range(len(t.boxes)):
            frame = cv2.imread(str(_frame_path(frames, t.start + j)))
            cv2.imwrite(str(folder / f"{j:08d}.png"), T.cut(frame, windows[t.id][j]))

    # 3) KEEP per track, then paste back into the frame files (biggest face first)
    restored_tracks = 0
    for t in kept:
        folder = crops_root / f"track_{t.id:02d}"
        t0 = time.time()
        pngs = run_keep(folder, outdir, max_length, log)
        dt = time.time() - t0
        if len(pngs) != len(t.boxes):
            _log(log, f"track {t.id}: KEEP returned {len(pngs)} of {len(t.boxes)} frames in {dt:.1f}s -> left alone")
            continue
        _log(log, f"timing keep track {t.id} {dt:.1f}s for {len(pngs)} frames "
                  f"({dt / len(pngs):.2f} s/frame, window {int(windows[t.id][0, 2])} px)")
        t0 = time.time()
        for j, p in enumerate(pngs):
            fp = _frame_path(frames, t.start + j)
            frame = cv2.imread(str(fp))
            restored = cv2.imread(str(p))
            if frame is None or restored is None:
                continue
            cv2.imwrite(str(fp), T.paste(frame, restored, windows[t.id][j], blend))
        _log(log, f"timing paste track {t.id} {time.time() - t0:.1f}s")
        restored_tracks += 1
        shutil.rmtree(outdir / folder.name, ignore_errors=True)

    if restored_tracks == 0:
        _log(log, "KEEP restored no track -> passthrough")
        return copy_lossless(src, dst, log)

    # 4) encode the frames (restored faces pasted in) back to lossless
    t0 = time.time()
    if not encode(frames, fps, dst, log):
        _log(log, "encode failed -> passthrough")
        return copy_lossless(src, dst, log)
    _log(log, f"timing encode {time.time() - t0:.1f}s")
    _log(log, f"restored {restored_tracks} face track(s) on {n_in} frames -> {dst.name}")
    return 0


# ----------------------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True)
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", dest="dst", required=True)
    ap.add_argument("--log", default=None)
    args = ap.parse_args()

    src, dst = Path(args.src).resolve(), Path(args.dst).resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    log = open(args.log, "wb") if args.log else None

    if not src.exists():
        _log(log, f"input not found: {src}")
        return 2

    try:
        params = json.loads(os.environ.get("STAGE_PARAMS", "{}"))
    except (ValueError, TypeError):
        params = {}
    mode = str(params.get("mode", DEFAULT_MODE))
    if mode not in MODES:
        _log(log, f"bad params: faces mode {mode!r} (tracks or whole)")
        return 2

    tmp = dst.parent / "_keep_tmp"
    frames = tmp / "frames"
    outdir = tmp / "out"
    try:
        if tmp.exists():
            shutil.rmtree(tmp, ignore_errors=True)
        frames.mkdir(parents=True, exist_ok=True)
        outdir.mkdir(parents=True, exist_ok=True)

        fps = probe_fps(src)
        n_in = count_frames(src)
        _log(log, f"input {src.name}: {n_in} frames @ {fps}fps, mode {mode}")

        t0 = time.time()
        if not decode(src, frames, log):
            _log(log, "frame extract failed -> passthrough")
            return copy_lossless(src, dst, log)
        _log(log, f"timing decode {time.time() - t0:.1f}s")

        if mode == "tracks":
            return restore_tracks(src, dst, frames, outdir, fps, n_in, params, log)
        return restore_whole(src, dst, frames, outdir, fps, n_in, params, log)

    except ValueError as e:
        _log(log, f"bad params: {e}")
        return 2
    except Exception as e:  # never fail the reel on a face stage
        _log(log, f"exception {e!r} -> passthrough")
        try:
            return copy_lossless(src, dst, log)
        except Exception:
            return 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if log:
            log.close()


if __name__ == "__main__":
    raise SystemExit(main())

"""
run_keep.py — B8 face restoration runner (KEEP), called as a subprocess.

Runner contract (file-based, no pipes):
    --stage NAME --in PATH --out PATH [--log PATH]
    exit 0 on success.

This runs in runners/keep/env (its own CUDA torch), NOT the orchestrator env.

Flow:
  1. probe input fps (ffprobe).
  2. decode the lossless input MKV -> a temp PNG frame folder (KEEP's CLI only
     accepts .mp4/.mov/.avi or an image folder, never .mkv).
  3. run KEEP's inference_keep.py on that folder (cwd=repo so its relative
     weight paths resolve). It writes full pasted-back frames to
     <out>/<folder>/final_results/*.png — one lossless PNG per input frame.
  4. encode those PNGs back to a lossless FFV1/MKV at the original fps.

Graceful fallback: if KEEP errors, finds no faces, or returns a different frame
count (e.g. a shot with no people), we lossless-copy input -> output and exit 0,
so a face-free shot passes through untouched instead of failing the reel.

VRAM note (8GB): KEEP stacks every face crop onto the GPU at once, so very long
shots can OOM. MAX_LENGTH caps the temporal chunk; lower it if needed.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE / "repo"
INFERENCE = REPO / "inference_keep.py"
PYTHON = sys.executable           # this runner's own interpreter (keep env)

MAX_LENGTH = 16                   # temporal chunk size; lower for tighter VRAM

# Minimum face height as a fraction of frame height for KEEP to RESTORE a shot.
# Tiny heads have too few pixels — KEEP hallucinates wrong features — so shots
# whose largest face is smaller than this are passed through untouched (the real,
# un-invented face is kept). Big faces (which KEEP does well) still get restored.
MIN_FACE_HEIGHT_FRAC = 0.10   # ~130px face in a 1296px frame; tune up to skip more
MIN_BIG_FACE_FRAC = 0.30      # restore only if a big face is present in >= this
                              # fraction of sampled frames (ignores single-frame
                              # false-positive detections that would otherwise make
                              # a mostly-tiny-face shot run KEEP and hallucinate)

# Detection tuning for soft/distant 8mm faces (read by patched KEEP via env):
#   CONF_THRESHOLD — RetinaFace confidence (KEEP default 0.8 rejects soft faces)
#   EYE_DIST       — min eye distance px (KEEP default 5 rejects small faces)
CONF_THRESHOLD = 0.5
EYE_DIST = 2.0


def _log(log, msg: str) -> None:
    line = f"[keep] {msg}\n"
    if log:
        log.write(line.encode())
        log.flush()
    sys.stderr.write(line)


def probe_fps(src: Path) -> str:
    """Exact frame rate as 'num/den' for lossless passthrough; default 20/1."""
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


def _has_big_face(frames_dir: Path, log, sample_every: int = 4) -> bool:
    """Size-aware gate, robust to outliers. Scan sampled frames with a Haar cascade
    and restore the shot only if a face >= MIN_FACE_HEIGHT_FRAC of frame height is
    present in at least MIN_BIG_FACE_FRAC of the frames — i.e. a SUSTAINED big face,
    not a single-frame false positive. Shots that are mostly small/distant heads
    (which KEEP would hallucinate) are passed through. Fail OPEN on error."""
    try:
        import cv2
        cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        if cascade.empty():
            return True
        pngs = sorted(frames_dir.glob("*.png"))[::sample_every]
        if not pngs:
            return False
        n_total = 0
        n_big = 0
        biggest_frac = 0.0
        for p in pngs:
            img = cv2.imread(str(p))
            if img is None:
                continue
            n_total += 1
            fh = img.shape[0]
            min_px = int(MIN_FACE_HEIGHT_FRAC * fh)
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4,
                                             minSize=(24, 24))
            frame_big = False
            for (_, _, _, h) in faces:
                biggest_frac = max(biggest_frac, h / fh)
                if h >= min_px:
                    frame_big = True
            if frame_big:
                n_big += 1
        frac = (n_big / n_total) if n_total else 0.0
        if frac >= MIN_BIG_FACE_FRAC:
            return True
        _log(log, f"big face in {frac*100:.0f}% of frames "
                  f"(< {MIN_BIG_FACE_FRAC*100:.0f}% gate); largest ~{biggest_frac*100:.1f}%")
        return False
    except Exception as e:
        _log(log, f"face gate error {e!r} -> assume faces present")
        return True


def copy_lossless(src: Path, dst: Path, log) -> int:
    rc = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-c", "copy", str(dst)],
        stdout=subprocess.DEVNULL, stderr=log or subprocess.DEVNULL,
    ).returncode
    if rc != 0:  # fall back to a plain file copy if remux refuses
        shutil.copyfile(src, dst)
    return 0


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
        _log(log, f"input {src.name}: {n_in} frames @ {fps}fps")

        # 1) decode MKV -> PNG folder (KEEP can't read .mkv directly)
        rc = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(src),
             "-start_number", "0", str(frames / "%08d.png")],
            stdout=subprocess.DEVNULL, stderr=log or subprocess.DEVNULL,
        ).returncode
        if rc != 0:
            _log(log, "frame extract failed -> passthrough")
            return copy_lossless(src, dst, log)

        # 1b) fast face-presence gate: KEEP (load + detect + restore) costs minutes
        # per shot, and most reel shots have no usable face. A cheap Haar pass over
        # sampled frames lets a face-free shot pass through in ~1s instead.
        if not _has_big_face(frames, log):
            _log(log, "face-size gate: no big-enough face -> passthrough (skip KEEP)")
            return copy_lossless(src, dst, log)

        # 2) run KEEP (cwd=repo for its relative weight paths; detection knobs via env)
        env = {**os.environ,
               "KEEP_CONF_THRESHOLD": str(CONF_THRESHOLD),
               "KEEP_EYE_DIST": str(EYE_DIST)}
        rc = subprocess.run(
            [PYTHON, str(INFERENCE), "-i", str(frames), "-o", str(outdir),
             "-s", "1", "--max_length", str(MAX_LENGTH)],
            cwd=str(REPO), env=env, stdout=log or subprocess.DEVNULL,
            stderr=subprocess.STDOUT if log else subprocess.DEVNULL,
        ).returncode
        if rc != 0:
            _log(log, f"KEEP inference rc={rc} -> passthrough")
            return copy_lossless(src, dst, log)

        # 3) collect pasted-back frames
        final = outdir / frames.name / "final_results"
        pngs = sorted(final.glob("*.png"))
        if not pngs:
            _log(log, "no faces / no final_results -> passthrough")
            return copy_lossless(src, dst, log)
        if n_in and len(pngs) != n_in:
            _log(log, f"frame count mismatch ({len(pngs)} != {n_in}) -> passthrough")
            return copy_lossless(src, dst, log)

        # 4) encode PNGs -> lossless FFV1 at original fps
        rc = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-framerate", fps,
             "-start_number", "0", "-i", str(final / "%08d.png"),
             "-c:v", "ffv1", "-level", "3", "-g", "1", str(dst)],
            stdout=subprocess.DEVNULL, stderr=log or subprocess.DEVNULL,
        ).returncode
        if rc != 0:
            _log(log, f"encode rc={rc} -> passthrough")
            return copy_lossless(src, dst, log)

        _log(log, f"restored {len(pngs)} frames -> {dst.name}")
        return 0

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

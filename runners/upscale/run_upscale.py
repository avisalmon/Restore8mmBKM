"""
run_upscale.py — B7 super-resolution runner (Real-ESRGAN), called as a subprocess.

Runner contract (file-based, no pipes between us and the orchestrator):
    --stage NAME --in PATH --out PATH [--log PATH]
    exit 0 on success.

Runs in runners/upscale/env (its own CUDA torch), NOT the orchestrator env.

Real-ESRGAN x4plus restores detail and upscales each frame. We stream frames
through ffmpeg (decode -> model -> encode) so nothing but one frame is ever held
in RAM, and tile the model so the 4x intermediate fits in 8GB VRAM.

OUTSCALE controls the final factor (the x4 model output is resized to this):
2x is a good default for 8mm — sharper, and faces become big enough for the
KEEP face stage downstream to detect many more of them.

Graceful fallback: on any error we lossless-copy input -> output and exit 0, so
an upscale failure degrades to "original resolution" instead of failing the reel.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
WEIGHT = HERE / "weights" / "RealESRGAN_x4plus.pth"

OUTSCALE = 2        # final upscale factor (model is native x4)
TILE = 512          # tile size for VRAM safety on 8GB (0 = no tiling)
TILE_PAD = 10
HALF = True         # fp16: faster + less VRAM


def log_line(log, msg: str) -> None:
    line = f"[upscale] {msg}\n"
    if log:
        log.write(line.encode()); log.flush()
    sys.stderr.write(line)


def probe(src: Path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,r_frame_rate", "-of", "csv=p=0:s=x", str(src)],
        capture_output=True, text=True,
    ).stdout.strip()
    # format: WIDTHxHEIGHTxNUM/DEN
    w, h, rate = out.split("x")
    return int(w), int(h), (rate if "/" in rate else "20/1")


def copy_lossless(src: Path, dst: Path, log) -> int:
    rc = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-c", "copy", str(dst)],
        stdout=subprocess.DEVNULL, stderr=log or subprocess.DEVNULL,
    ).returncode
    if rc != 0:
        shutil.copyfile(src, dst)
    return 0


# Hero gate thresholds: a shot is a "hero close-up" (worth the slow x4plus pass)
# only if a face at least MIN_FACE_FRAC of frame height is present in at least
# SUSTAINED_FRAC of sampled frames. Higher MIN_FACE_FRAC than the KEEP gate (0.10)
# so only genuine close-ups qualify, not medium/group shots.
GATE_MIN_FACE_FRAC = 0.18
GATE_SUSTAINED_FRAC = 0.30


def _has_big_face(src: Path, log) -> bool:
    """True if the shot holds a sustained BIG (close-up) face. Samples ~2 fps at
    low res and runs a Haar cascade. Fails OPEN (upscale) on any error so a hero
    shot is never wrongly skipped; returns False only on a confident 'no'."""
    import tempfile
    try:
        import cv2
    except Exception as e:
        log_line(log, f"hero gate: cv2 unavailable ({e!r}) -> assume hero")
        return True
    tmp = Path(tempfile.mkdtemp(prefix="upgate_"))
    try:
        subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(src), "-vf", "fps=2,scale=-2:360",
             str(tmp / "%04d.png")],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        pngs = sorted(tmp.glob("*.png"))
        if cascade.empty() or not pngs:
            return True  # can't judge -> don't wrongly skip a hero
        n_total = n_big = 0
        biggest = 0.0
        for p in pngs:
            img = cv2.imread(str(p))
            if img is None:
                continue
            n_total += 1
            fh = img.shape[0]
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            faces = cascade.detectMultiScale(gray, 1.1, 4, minSize=(24, 24))
            if any(h / fh >= GATE_MIN_FACE_FRAC for (_, _, _, h) in faces):
                n_big += 1
            for (_, _, _, h) in faces:
                biggest = max(biggest, h / fh)
        frac = (n_big / n_total) if n_total else 0.0
        log_line(log, f"hero gate: big face in {frac*100:.0f}% of {n_total} sampled "
                      f"frames (largest ~{biggest*100:.0f}% of height)")
        return frac >= GATE_SUSTAINED_FRAC
    except Exception as e:
        log_line(log, f"hero gate error {e!r} -> assume hero (upscale)")
        return True
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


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
        log_line(log, f"input not found: {src}")
        return 2

    # Recipe params via STAGE_PARAMS env (see dispatch_subproc):
    #   outscale   — Real-ESRGAN factor (default 2)
    #   fit        — downscale the enhanced frames back to the SOURCE size (AI
    #                detail baked into a sharper same-res image; keeps downstream
    #                stages/RIFE at 1080p so VRAM stays safe).
    #   hero_gate  — only upscale shots with a sustained big (close-up) face; a
    #                fast passthrough elsewhere (the hybrid: x4plus where it shows).
    try:
        params = json.loads(os.environ.get("STAGE_PARAMS", "{}"))
    except (ValueError, TypeError):
        params = {}
    outscale = float(params.get("outscale", OUTSCALE))
    fit = bool(params.get("fit", False))

    # Hero gate runs BEFORE the torch import so a skipped shot costs ~1s, not a
    # full model load.
    if bool(params.get("hero_gate", False)) and not _has_big_face(src, log):
        log_line(log, "hero gate: no sustained close-up face -> passthrough (skip upscale)")
        return copy_lossless(src, dst, log)

    dec = enc = None
    try:
        import torch
        from realesrgan import RealESRGANer
        from basicsr.archs.rrdbnet_arch import RRDBNet

        if not torch.cuda.is_available():
            log_line(log, "CUDA not available -> passthrough")
            return copy_lossless(src, dst, log)

        w, h, fps = probe(src)
        log_line(log, f"input {src.name}: {w}x{h} @ {fps} -> x{outscale}"
                      f"{' -> fit back to '+str(w)+'x'+str(h) if fit else ''}")

        model = RRDBNet(num_in_ch=3, num_out_ch=3, num_feat=64,
                        num_block=23, num_grow_ch=32, scale=4)
        up = RealESRGANer(scale=4, model_path=str(WEIGHT), model=model,
                          tile=TILE, tile_pad=TILE_PAD, pre_pad=0,
                          half=HALF, device="cuda")

        frame_bytes = w * h * 3
        dec = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-i", str(src),
             "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"],
            stdout=subprocess.PIPE, stderr=log or subprocess.DEVNULL,
        )

        n = 0
        while True:
            buf = dec.stdout.read(frame_bytes)
            if not buf or len(buf) < frame_bytes:
                break
            frame = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
            out_img, _ = up.enhance(frame, outscale=outscale)
            if enc is None:
                oh, ow = out_img.shape[:2]
                enc_cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo",
                           "-pix_fmt", "bgr24", "-s", f"{ow}x{oh}", "-r", fps,
                           "-i", "pipe:0"]
                if fit:   # downscale AI-enhanced frames back to source resolution
                    enc_cmd += ["-vf", f"scale={w}:{h}:flags=lanczos"]
                enc_cmd += ["-c:v", "ffv1", "-level", "3", "-g", "1", str(dst)]
                enc = subprocess.Popen(
                    enc_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                    stderr=log or subprocess.DEVNULL,
                )
            enc.stdin.write(np.ascontiguousarray(out_img).tobytes())
            n += 1

        dec.stdout.close(); dec.wait()
        if enc is None:
            log_line(log, "no frames decoded -> passthrough")
            return copy_lossless(src, dst, log)
        enc.stdin.close()
        rc = enc.wait()
        if rc != 0:
            log_line(log, f"encode rc={rc} -> passthrough")
            return copy_lossless(src, dst, log)

        log_line(log, f"upscaled {n} frames -> {dst.name}")
        return 0

    except Exception as e:
        log_line(log, f"exception {e!r} -> passthrough")
        try:
            return copy_lossless(src, dst, log)
        except Exception:
            return 1
    finally:
        for p in (dec, enc):
            try:
                if p and p.poll() is None:
                    p.kill()
            except Exception:
                pass
        if log:
            log.close()


if __name__ == "__main__":
    raise SystemExit(main())

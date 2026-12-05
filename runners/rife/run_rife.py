"""
run_rife.py — frame interpolation (B12) via Practical-RIFE, as a subprocess.

Runner contract (file-based):
    --stage interpolate --in PATH --out PATH [--log PATH]
    exit 0 on success.

Runs in runners/rife/env (its own CUDA torch). Doubles the frame rate (2x): for
each consecutive pair it synthesizes one middle frame, so motion becomes smooth
(20 -> 40 fps). Run PER SHOT by the orchestrator, so it never interpolates across
a scene cut (which would morph between unrelated frames).

Streams frames through ffmpeg (decode -> model -> encode) so only a couple of
frames are in memory; the model runs on the GPU. Output fps = 2x input fps.

Graceful fallback: on any error -> lossless-copy input->output, exit 0.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE / "repo"
SCALE = 1.0   # RIFE flow scale; drop to 0.5 if VRAM is tight on big frames


def log_line(log, msg: str) -> None:
    line = f"[rife] {msg}\n"
    if log:
        log.write(line.encode()); log.flush()
    sys.stderr.write(line)


def probe(src: Path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,r_frame_rate", "-of", "csv=p=0:s=x", str(src)],
        capture_output=True, text=True,
    ).stdout.strip()
    w, h, rate = out.split("x")
    return int(w), int(h), (rate if "/" in rate else "20/1")


def double_fps(rate: str) -> str:
    num, den = rate.split("/")
    return f"{int(num) * 2}/{den}"


def copy_lossless(src: Path, dst: Path, log) -> int:
    rc = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-c", "copy", str(dst)],
        stdout=subprocess.DEVNULL, stderr=log or subprocess.DEVNULL,
    ).returncode
    if rc != 0:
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
        log_line(log, f"input not found: {src}")
        return 2

    dec = enc = None
    try:
        import torch
        import torch.nn.functional as F
        if not torch.cuda.is_available():
            log_line(log, "CUDA not available -> passthrough")
            return copy_lossless(src, dst, log)

        w, h, fps = probe(src)
        ofps = double_fps(fps)
        log_line(log, f"input {src.name}: {w}x{h} @ {fps} -> {ofps} (2x)")

        # load RIFE (cwd=repo for train_log import + relative flownet.pkl)
        os.chdir(str(REPO))
        sys.path.insert(0, str(REPO))
        from train_log.RIFE_HDv3 import Model
        model = Model()
        model.load_model("train_log", -1)
        model.eval()
        model.device()

        # pad to a multiple of 64 for the flow network (RIFE 4.x)
        tmp = max(64, int(64 / SCALE))
        ph = ((h - 1) // tmp + 1) * tmp
        pw = ((w - 1) // tmp + 1) * tmp
        pad = (0, pw - w, 0, ph - h)

        def to_tensor(buf):
            a = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
            t = torch.from_numpy(a.copy()).permute(2, 0, 1).unsqueeze(0).float().to("cuda") / 255.
            return F.pad(t, pad)

        def to_bytes(t):
            t = t[:, :, :h, :w].clamp(0, 1) * 255.
            a = t[0].permute(1, 2, 0).byte().cpu().numpy()
            return np.ascontiguousarray(a).tobytes()

        frame_bytes = w * h * 3
        dec = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-i", str(src),
             "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"],
            stdout=subprocess.PIPE, stderr=log or subprocess.DEVNULL,
        )
        enc = subprocess.Popen(
            ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
             "-s", f"{w}x{h}", "-r", ofps, "-i", "pipe:0",
             "-c:v", "ffv1", "-level", "3", "-g", "1", str(dst)],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log or subprocess.DEVNULL,
        )

        n_out = 0
        prev_buf = dec.stdout.read(frame_bytes)
        if not prev_buf or len(prev_buf) < frame_bytes:
            log_line(log, "no frames -> passthrough")
            return copy_lossless(src, dst, log)
        prev_t = to_tensor(prev_buf)
        enc.stdin.write(prev_buf); n_out += 1   # first original frame

        with torch.no_grad():
            while True:
                cur_buf = dec.stdout.read(frame_bytes)
                if not cur_buf or len(cur_buf) < frame_bytes:
                    break
                cur_t = to_tensor(cur_buf)
                mid = model.inference(prev_t, cur_t, scale=SCALE)
                enc.stdin.write(to_bytes(mid)); n_out += 1     # synthesized middle
                enc.stdin.write(cur_buf); n_out += 1           # original
                prev_t = cur_t

        dec.stdout.close(); dec.wait()
        enc.stdin.close()
        rc = enc.wait()
        if rc != 0:
            log_line(log, f"encode rc={rc} -> passthrough")
            return copy_lossless(src, dst, log)
        log_line(log, f"interpolated -> {n_out} frames @ {ofps}")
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

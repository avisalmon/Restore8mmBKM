"""
sharpen.py — classical CV sharpening, per shot.

Two complementary FFmpeg sharpeners, both optional/tunable:
  * cas  — Contrast-Adaptive Sharpening (AMD FidelityFX): crispens detail while
           leaving flat areas alone, so almost no halos or grain amplification.
  * unsharp — a classic unsharp mask for extra edge "bite" beyond what CAS gives,
           luma-only (chroma_amount=0) so it doesn't introduce color fringing.

Runs after denoise (so it sharpens clean detail, not grain) and before the grain
re-injection. Classical FFmpeg file->file, in-proc.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from .. import ffio

FFMPEG = "ffmpeg"


def run(src: str | Path, dst: str | Path, params: dict | None = None,
        log_path: str | Path | None = None) -> Path:
    params = params or {}
    cas = max(0.0, min(1.0, float(params.get("strength", 0.8))))     # CAS strength 0..1
    unsharp = max(0.0, float(params.get("unsharp", 0.0)))            # unsharp luma amount
    msize = int(params.get("unsharp_size", 5))                       # unsharp kernel (odd)

    filters = []
    if cas > 0:
        filters.append(f"cas=strength={cas}")
    if unsharp > 0:
        filters.append(f"unsharp=luma_msize_x={msize}:luma_msize_y={msize}"
                       f":luma_amount={unsharp}:chroma_amount=0")
    if not filters:
        return ffio.copy_lossless(src, dst, log_path)

    src, dst = Path(src), Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    log = open(log_path, "wb") if log_path else subprocess.DEVNULL
    try:
        cmd = [FFMPEG, "-y", "-v", "error", "-i", str(src),
               "-vf", ",".join(filters),
               "-c:v", "ffv1", "-level", "3", "-g", "1", str(dst)]
        rc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=log).returncode
        if rc != 0:
            raise RuntimeError(f"sharpen failed (rc={rc}); see {log_path}")
    finally:
        if log not in (subprocess.DEVNULL, None):
            log.close()
    return dst

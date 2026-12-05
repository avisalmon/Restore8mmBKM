"""
grain.py — B11 film grain re-injection, per shot.

Denoising removes the ugly original grain but can leave footage looking flat /
"plastic". Re-injecting a fine, temporally-varying grain restores a natural film
texture. FFmpeg's `noise` filter with the temporal flag gives independent grain
per frame (like real film), not a static fixed-pattern overlay.

Runs LAST (after interpolation) so the grain is fresh on every final frame and
isn't smeared by the frame interpolator. Classical FFmpeg file->file, in-proc.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from .. import ffio

FFMPEG = "ffmpeg"


def run(src: str | Path, dst: str | Path, params: dict | None = None,
        log_path: str | Path | None = None) -> Path:
    params = params or {}
    strength = int(params.get("strength", 0))   # 0..100; ~8-12 = subtle film grain
    if strength <= 0:
        return ffio.copy_lossless(src, dst, log_path)
    strength = max(1, min(100, strength))

    src, dst = Path(src), Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    log = open(log_path, "wb") if log_path else subprocess.DEVNULL
    try:
        # temporal (t) + uniform (u) noise on luma mainly; keep chroma noise low
        # so we get mono-ish film grain rather than colored speckle.
        cmd = [FFMPEG, "-y", "-v", "error", "-i", str(src),
               "-vf", f"noise=c0s={strength}:c0f=t+u:c1s={strength//3}:c2s={strength//3}",
               "-c:v", "ffv1", "-level", "3", "-g", "1", str(dst)]
        rc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=log).returncode
        if rc != 0:
            raise RuntimeError(f"grain re-inject failed (rc={rc}); see {log_path}")
    finally:
        if log not in (subprocess.DEVNULL, None):
            log.close()
    return dst

"""
denoise.py — B5 denoise (temporal + spatial), per shot.

The Phase-3 plan is VapourSynth TemporalDegrain2 + BM3DCUDA (GPU). This is a
fast classical stopgap using FFmpeg's hqdn3d so the pipeline has real denoise
now — important because denoise runs BEFORE upscale, and super-resolution must
not amplify film grain ("denoise before super-resolution", spec ordering rule).

hqdn3d is a high-quality spatio-temporal denoiser. The temporal terms smooth
across frames (great for film grain, which is uncorrelated frame to frame) while
preserving real detail/motion. Strength comes from the preset.

Runs as a file->file FFmpeg job (no Python frame loop), so it fits the in-proc
classical model alongside stabilize.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from .. import ffio

FFMPEG = "ffmpeg"

# preset strength -> hqdn3d (luma_spatial : chroma_spatial : luma_tmp : chroma_tmp)
# higher = more smoothing. Temporal terms (last two) do most of the grain removal.
_STRENGTH = {
    "light":      (2.0, 1.5, 3.0, 3.0),
    "medium":     (4.0, 3.0, 6.0, 4.5),
    "aggressive": (6.0, 4.5, 9.0, 9.0),
}


def run(src: str | Path, dst: str | Path, params: dict | None = None,
        log_path: str | Path | None = None) -> Path:
    params = params or {}
    strength = str(params.get("strength", "light")).lower()
    if strength in ("none", "off", "0"):
        return ffio.copy_lossless(src, dst, log_path)
    ls, cs, lt, ct = _STRENGTH.get(strength, _STRENGTH["light"])

    src, dst = Path(src), Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    log = open(log_path, "wb") if log_path else subprocess.DEVNULL
    try:
        cmd = [FFMPEG, "-y", "-v", "error", "-i", str(src),
               "-vf", f"hqdn3d={ls}:{cs}:{lt}:{ct}",
               "-c:v", "ffv1", "-level", "3", "-g", "1", str(dst)]
        rc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=log).returncode
        if rc != 0:
            raise RuntimeError(f"hqdn3d denoise failed (rc={rc}); see {log_path}")
    finally:
        if log not in (subprocess.DEVNULL, None):
            log.close()
    return dst

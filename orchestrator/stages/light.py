"""
light.py — tone / "light" correction, per shot.

Fixes exposure and the milky low-contrast VEIL old film picks up (blacks that
never reach black). LUMA-oriented and kept separate from `color` so light and
color tune independently. Runs after denoise (so lifting contrast doesn't
amplify grain) and before color (so WB/saturation land on the corrected tone).

Black point:
  * auto=true (recommended) — MEASURE this shot's real black floor (the `black_pct`
    luma percentile) and lift exactly that to 0. A hazy bright shot gets a big
    lift; a genuinely dark shot gets almost none — no crushing. `black_max` caps
    the lift for safety. This is a per-shot dehaze, matching how `color` estimates
    per shot.
  * auto=false — use a fixed `black` value for every shot.

Then, on top: `white` (highlight anchor), `gamma` (midtone exposure), `contrast`
(punch). black/white via `colorlevels` (same on all channels -> colour balance
preserved); gamma/contrast via `eq`.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

from .. import ffio

FFMPEG = "ffmpeg"

# BT.601 luma weights in OpenCV BGR order.
_BGR_LUMA = np.array([0.114, 0.587, 0.299], dtype=np.float32)


def _measure_black(src: str | Path, black_pct: float, crop: float = 0.15) -> float:
    """The luma value (0..1) at the given low percentile — this shot's black floor.

    Measured on a CENTRE crop (default: drop the outer 15% each side) so the black
    scan borders old film has don't poison the estimate — otherwise the floor reads
    as 0 and nothing lifts."""
    hist = np.zeros(256, dtype=np.float64)
    for frame in ffio.read_frames(src):
        h, w = frame.shape[:2]
        cy, cx = int(h * crop), int(w * crop)
        center = frame[cy:h - cy, cx:w - cx]
        lum = center.astype(np.float32) @ _BGR_LUMA
        hist += np.bincount(lum.astype(np.uint8).ravel(), minlength=256)
    total = hist.sum()
    if total <= 0:
        return 0.0
    cdf = np.cumsum(hist)
    return float(np.searchsorted(cdf, black_pct / 100.0 * total)) / 255.0


def run(src: str | Path, dst: str | Path, params: dict | None = None,
        log_path: str | Path | None = None) -> Path:
    params = params or {}
    auto = bool(params.get("auto", False))
    if auto:
        black_pct = float(params.get("black_pct", 0.5))       # percentile = black floor
        black_strength = float(params.get("black_strength", 1.0))  # lift this fraction of it
        black_max = float(params.get("black_max", 0.2))       # safety cap on the lift
        black = min(_measure_black(src, black_pct) * black_strength, black_max)
    else:
        black = max(0.0, min(0.5, float(params.get("black", 0.0))))
    white = max(0.5, min(1.0, float(params.get("white", 1.0))))
    gamma = max(0.1, float(params.get("gamma", 1.0)))
    contrast = max(0.0, float(params.get("contrast", 0.0)))

    filters = []
    if black > 0.001 or white < 0.999:
        filters.append(
            f"colorlevels=rimin={black:.5f}:gimin={black:.5f}:bimin={black:.5f}"
            f":rimax={white:.5f}:gimax={white:.5f}:bimax={white:.5f}")
    eq = []
    if abs(gamma - 1.0) > 1e-3:
        eq.append(f"gamma={gamma}")
    if contrast > 0.0:
        eq.append(f"contrast={1.0 + contrast}")
    if eq:
        filters.append("eq=" + ":".join(eq))

    if not filters:
        return ffio.copy_lossless(src, dst, log_path)

    src, dst = Path(src), Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    log = open(log_path, "wb") if log_path else subprocess.DEVNULL
    try:
        if auto and log not in (subprocess.DEVNULL, None):
            log.write(f"[light] auto black floor -> {black:.4f}\n".encode()); log.flush()
        cmd = [FFMPEG, "-y", "-v", "error", "-i", str(src),
               "-vf", ",".join(filters),
               "-c:v", "ffv1", "-level", "3", "-g", "1", str(dst)]
        rc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=log).returncode
        if rc != 0:
            raise RuntimeError(f"light failed (rc={rc}); see {log_path}")
    finally:
        if log not in (subprocess.DEVNULL, None):
            log.close()
    return dst

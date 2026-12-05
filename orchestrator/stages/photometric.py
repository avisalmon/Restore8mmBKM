"""
photometric.py — B4 photometric normalization (deflicker), per shot.

8mm exposure "breathes": frame-to-frame brightness pulses even within a single
shot. We remove that pulse while preserving genuine, slow exposure changes (a
pan into light, a lamp switching on) by pulling each frame's luminance toward a
temporally *smoothed* target rather than a global constant.

Algorithm (scale-time luminance normalization):
  * target_i = rolling mean of per-frame luminance over `window` frames
  * gain_i   = target_i / luminance_i   (clamped so a near-black frame can't
               explode), applied to all channels so hue is preserved.

Two passes keep memory flat regardless of shot length — full-res frames are
never all held at once:
  pass 1: stream frames, record per-frame mean luminance (a few bytes/frame).
  pass 2: stream again, scale each frame by its gain, write lossless FFV1.

This is the first, deliberately simple implementation. A future refinement could
swap the per-frame scalar gain for full midway/histogram matching against the
smoothed reference; the stage interface stays the same.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .. import ffio

# BT.601 luma weights in OpenCV's BGR channel order (B, G, R).
_BGR_LUMA = np.array([0.114, 0.587, 0.299], dtype=np.float64)

# Safety rails so a single dark/blown frame can't be driven to an extreme.
_GAIN_MIN, _GAIN_MAX = 0.5, 2.0


def _rolling_mean(values: np.ndarray, window: int) -> np.ndarray:
    """Centered rolling mean with windows that shrink at the sequence edges."""
    n = len(values)
    half = window // 2
    csum = np.concatenate([[0.0], np.cumsum(values)])
    out = np.empty(n, dtype=np.float64)
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        out[i] = (csum[hi] - csum[lo]) / (hi - lo)
    return out


# --- tiled (local) deflicker helpers ------------------------------------
# 8mm flicker is often LOCAL: a projector-lamp hotspot or uneven fading makes
# one side of the frame breathe differently than the other, which a single gain
# per frame can't touch. With params["tiles"]=T (>=2) we estimate a T x T grid of
# temporally-smoothed gains and bilinearly interpolate them across the frame.
# params["tiles"]<=1 keeps the original global behaviour (bit-identical).


def _tile_means(frame: np.ndarray, T: int) -> np.ndarray:
    """Mean luminance of each cell of a T x T grid over the frame -> (T, T)."""
    h, w = frame.shape[:2]
    lum = frame.astype(np.float32) @ _BGR_LUMA.astype(np.float32)
    ys = np.linspace(0, h, T + 1).astype(int)
    xs = np.linspace(0, w, T + 1).astype(int)
    out = np.empty((T, T), dtype=np.float32)
    for iy in range(T):
        for ix in range(T):
            out[iy, ix] = lum[ys[iy]:ys[iy + 1], xs[ix]:xs[ix + 1]].mean()
    return out


def _axis_weights(n: int, T: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Linear-interp indices/weights mapping T tile CENTRES onto n pixel rows/cols.
    Flat extrapolation past the outer centres (no edge seams)."""
    centres = (np.arange(T) + 0.5) * (n / T)
    q = np.arange(n)
    lo = np.clip(np.searchsorted(centres, q, side="right") - 1, 0, T - 2)
    hi = lo + 1
    w = (q - centres[lo]) / (centres[hi] - centres[lo])
    return lo, hi, np.clip(w, 0.0, 1.0).astype(np.float32)


class _Upsampler:
    """Precomputed separable bilinear upsample of a T x T grid -> (H, W).
    Weights depend only on (H, W, T), so they're built once and reused per frame."""

    def __init__(self, H: int, W: int, T: int) -> None:
        self.ylo, self.yhi, self.wy = _axis_weights(H, T)
        self.xlo, self.xhi, self.wx = _axis_weights(W, T)

    def apply(self, grid: np.ndarray) -> np.ndarray:
        rows = grid[:, self.xlo] * (1.0 - self.wx) + grid[:, self.xhi] * self.wx  # (T, W)
        out = (rows[self.ylo] * (1.0 - self.wy)[:, None]
               + rows[self.yhi] * self.wy[:, None])                                # (H, W)
        return out.astype(np.float32)


def _run_tiled(src, dst, info, window: int, T: int, params: dict,
               log_path) -> Path:
    # spread caps how far a tile's gain may stray from the frame's GLOBAL gain, so
    # we calm local flicker without inventing a breathing vignette (the failure
    # mode of unconstrained tiled gain). Default: +/-15%.
    spread = float(params.get("tile_spread", 0.15))

    # pass 1: per-tile + global mean luminance per frame
    tile_lum, glob_lum = [], []
    for frame in ffio.read_frames(src):
        tile_lum.append(_tile_means(frame, T))
        glob_lum.append(float(frame.mean(axis=(0, 1)) @ _BGR_LUMA))
    if not tile_lum:
        raise ValueError("photometric: source yielded no frames")
    tile_lum = np.stack(tile_lum, axis=0)              # (N, T, T)
    glob_lum = np.asarray(glob_lum, dtype=np.float64)  # (N,)

    # temporally smooth each tile's target independently, then form its gain
    target = np.empty_like(tile_lum)
    for iy in range(T):
        for ix in range(T):
            target[:, iy, ix] = _rolling_mean(tile_lum[:, iy, ix], window)
    gain = np.where(tile_lum > 1e-3, target / tile_lum, 1.0)
    gain = np.clip(gain, _GAIN_MIN, _GAIN_MAX)

    # global gain (same as the non-tiled path) as the anchor for the spatial guard
    gglob = np.where(glob_lum > 1e-3, _rolling_mean(glob_lum, window) / glob_lum, 1.0)
    gglob = np.clip(gglob, _GAIN_MIN, _GAIN_MAX)
    lo = gglob[:, None, None] * (1.0 - spread)
    hi = gglob[:, None, None] * (1.0 + spread)
    gain = np.clip(gain, lo, hi)

    up = _Upsampler(info.height, info.width, T)

    def corrected():
        for i, frame in enumerate(ffio.read_frames(src)):
            gmap = up.apply(gain[i])
            out = frame.astype(np.float32) * gmap[:, :, None]
            yield np.clip(out, 0, 255).astype(np.uint8)

    return ffio.write_frames(corrected(), dst, fps=info.fps_str, log_path=log_path)


def run(src: str | Path, dst: str | Path, params: dict | None = None,
        log_path: str | Path | None = None) -> Path:
    params = params or {}
    window = int(params.get("window", 31))
    tiles = int(params.get("tiles", 1))
    if window <= 1:
        # Nothing to smooth against — pass through unchanged.
        return ffio.copy_lossless(src, dst, log_path)

    info = ffio.probe(src)

    if tiles >= 2:
        return _run_tiled(src, dst, info, window, tiles, params, log_path)

    # --- global (single gain per frame) — original behaviour -------------
    # --- pass 1: per-frame mean luminance --------------------------------
    lum = [float(frame.mean(axis=(0, 1)) @ _BGR_LUMA)
           for frame in ffio.read_frames(src)]
    if not lum:
        raise ValueError("photometric: source yielded no frames")
    lum = np.asarray(lum, dtype=np.float64)

    target = _rolling_mean(lum, window)
    gain = np.where(lum > 1e-3, target / lum, 1.0)
    gain = np.clip(gain, _GAIN_MIN, _GAIN_MAX)

    # --- pass 2: apply per-frame gain, stream out ------------------------
    def corrected():
        for i, frame in enumerate(ffio.read_frames(src)):
            g = gain[i]
            if abs(g - 1.0) < 1e-3:
                yield frame
            else:
                out = frame.astype(np.float32) * g
                yield np.clip(out, 0, 255).astype(np.uint8)

    return ffio.write_frames(corrected(), dst, fps=info.fps_str, log_path=log_path)

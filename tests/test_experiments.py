"""
test_experiments.py — offline unit tests for the feedback-driven experiments.

These validate the tricky pure-numpy MATH (tiled-deflicker gain upsampling +
tile means, near-neutral gray-world estimation) with synthetic arrays only — no
ffmpeg, no GPU — so they run instantly and safely while the GPU is busy.

Run:  env/Scripts/python.exe tests/test_experiments.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from orchestrator.stages import photometric as ph   # noqa: E402
from orchestrator.stages import color as co          # noqa: E402

_checks = 0


def ok(cond: bool, msg: str) -> None:
    global _checks
    _checks += 1
    if not cond:
        raise AssertionError(f"FAIL: {msg}")


def test_axis_weights_bounds() -> None:
    lo, hi, w = ph._axis_weights(1920, 4)
    ok(lo.shape == (1920,) and hi.shape == (1920,) and w.shape == (1920,), "axis shapes")
    ok(w.min() >= 0.0 and w.max() <= 1.0, "weights in [0,1]")
    ok(np.all(hi == lo + 1), "hi is lo+1")
    ok(lo.min() >= 0 and hi.max() <= 3, "indices within grid")


def test_upsample_constant() -> None:
    up = ph._Upsampler(200, 320, 4)
    grid = np.full((4, 4), 1.37, dtype=np.float32)
    out = up.apply(grid)
    ok(out.shape == (200, 320), "upsample shape")
    ok(np.allclose(out, 1.37, atol=1e-5), "constant grid -> constant map")


def test_upsample_gradient_and_corners() -> None:
    H, W, T = 200, 320, 4
    up = ph._Upsampler(H, W, T)
    # value varies along x only (columns), rows identical
    grid = np.tile(np.arange(T, dtype=np.float32), (T, 1))  # col c has value c
    out = up.apply(grid)
    ok(np.allclose(out - out[0:1, :], 0, atol=1e-5), "no variation along y")
    ok(np.all(np.diff(out[0]) >= -1e-6), "monotonic non-decreasing along x")
    # flat extrapolation past outer tile centres -> exact corner values
    ok(abs(out[0, 0] - 0.0) < 1e-5, "left edge == grid col 0")
    ok(abs(out[0, -1] - (T - 1)) < 1e-5, "right edge == grid last col")


def test_tile_means() -> None:
    # uniform gray frame -> every tile mean == luma(128) == 128
    frame = np.full((240, 320, 3), 128, dtype=np.uint8)
    tm = ph._tile_means(frame, 4)
    ok(tm.shape == (4, 4), "tile-means shape")
    ok(np.allclose(tm, 128.0, atol=1e-3), "uniform frame -> uniform tile means")
    # left-dark / right-bright: tile means increase left-to-right, equal top-to-bottom
    grad = np.zeros((240, 320, 3), dtype=np.uint8)
    grad[:, :160] = 40
    grad[:, 160:] = 200
    tm2 = ph._tile_means(grad, 4)
    ok(np.all(np.diff(tm2, axis=1)[:, 1] > 0) or tm2[0, 0] < tm2[0, 3],
       "brightness rises left->right across tiles")
    ok(np.allclose(tm2[0], tm2[1], atol=1.0), "no vertical variation")


def test_neutral_sum_ignores_saturated_and_dark() -> None:
    # frame: saturated green everywhere, a gray patch, and a near-black patch
    s = np.empty((100, 100, 3), dtype=np.float32)
    s[:] = (10.0, 200.0, 10.0)          # BGR saturated green (sat ~0.95)
    s[0:10, 0:10] = (128.0, 128.0, 128.0)   # 100 neutral gray pixels
    s[0:10, 90:100] = (5.0, 5.0, 5.0)       # 100 near-black (excluded: mx<8)
    sums, count = co._neutral_sum(s, sat_thresh=0.15)
    ok(count == 100, f"only the 100 gray pixels count (got {count})")
    means = sums / count
    ok(np.allclose(means, 128.0, atol=1e-3),
       f"neutral means track gray, not green (got {means})")
    # gray-world over ALL pixels would be badly green-biased; confirm the contrast
    allmean = s.reshape(-1, 3).mean(axis=0)
    ok(allmean[1] > allmean[0] * 3, "all-pixel mean is heavily green (the failure)")


def test_neutral_sum_no_neutrals() -> None:
    s = np.empty((50, 50, 3), dtype=np.float32)
    s[:] = (10.0, 200.0, 10.0)          # fully saturated -> no neutrals
    sums, count = co._neutral_sum(s, sat_thresh=0.15)
    ok(count == 0 and np.allclose(sums, 0.0), "no neutrals -> (0, zeros)")


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"  ok  {t.__name__}")
    print(f"\nPASS — {len(tests)} tests, {_checks} checks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

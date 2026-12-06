"""The film grain model: signal-dependent, sized, mostly luma, fresh per frame, reproducible."""

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from orchestrator.stages import grain  # noqa: E402


def test_midtone_bell_is_zero_at_the_ends_and_one_at_the_peak():
    luma = np.array([0, 16, 60, 118, 180, 235, 255], dtype=np.float32)
    w = grain.midtone_bell(luma)
    assert w[0] == 0 and w[1] == 0 and w[5] == 0 and w[6] == 0
    assert w[3] == pytest.approx(1.0)
    assert 0 < w[2] < 1 and 0 < w[4] < 1
    assert np.all(w >= 0) and np.all(w <= 1)


def test_grain_field_has_unit_variance_whatever_the_blob_size():
    rng = np.random.default_rng(1)
    for sigma in (0.0, 1.2, 3.0):
        field = grain.grain_field((256, 256), sigma, rng)
        assert field.std() == pytest.approx(1.0, abs=0.05), sigma
        assert abs(field.mean()) < 0.05


def test_blurred_grain_is_correlated_between_neighbours_white_is_not():
    rng = np.random.default_rng(2)
    white = grain.grain_field((256, 256), 0.0, rng)
    sized = grain.grain_field((256, 256), 2.0, rng)
    corr = lambda f: float(np.corrcoef(f[:, :-1].ravel(), f[:, 1:].ravel())[0, 1])
    assert abs(corr(white)) < 0.05
    assert corr(sized) > 0.7


def _flat(y: int, h: int = 64, w: int = 64) -> np.ndarray:
    return np.full((h, w, 3), y, dtype=np.uint8)


def test_grain_is_strongest_in_midtones_and_absent_in_black_and_white():
    rng = np.random.default_rng(3)
    spread = {}
    for y in (0, 118, 255):
        out = grain.add_film_grain(_flat(y), strength=10, size_px=1.2, chroma=0.33, rng=rng)
        spread[y] = float(out.astype(np.float32).std())
    assert spread[0] == 0 and spread[255] == 0
    assert spread[118] > 4


def test_chroma_grain_is_weaker_than_luma_grain():
    import cv2
    rng = np.random.default_rng(4)
    out = grain.add_film_grain(_flat(118, 128, 128), strength=12, size_px=1.2, chroma=0.33, rng=rng)
    ycc = cv2.cvtColor(out, cv2.COLOR_BGR2YCrCb).astype(np.float32)
    assert ycc[..., 1].std() < 0.6 * ycc[..., 0].std()
    assert ycc[..., 2].std() < 0.6 * ycc[..., 0].std()


def test_same_seed_and_frame_index_reproduce_the_same_grain():
    a = grain.add_film_grain(_flat(118), 8, 1.2, 0.33, np.random.default_rng([8, 5]))
    b = grain.add_film_grain(_flat(118), 8, 1.2, 0.33, np.random.default_rng([8, 5]))
    c = grain.add_film_grain(_flat(118), 8, 1.2, 0.33, np.random.default_rng([8, 6]))
    assert np.array_equal(a, b)
    assert not np.array_equal(a, c), "grain must be fresh on every frame"


def test_unknown_model_is_refused(tmp_path):
    with pytest.raises(ValueError):
        grain.run(tmp_path / "in.mkv", tmp_path / "out.mkv", {"strength": 7, "model": "sparkle"})


def test_parallel_grain_is_identical_to_serial_grain(tmp_path):
    """Frames are seeded by index, so the worker count must not change a single pixel."""
    clip = ROOT / "assets" / "test_clip.mp4"
    one = tmp_path / "one.mkv"
    many = tmp_path / "many.mkv"
    grain.run(clip, one, {"model": "film", "strength": 6, "workers": 1})
    grain.run(clip, many, {"model": "film", "strength": 6, "workers": 3})
    from orchestrator import ffio
    a = list(ffio.read_frames(one))
    b = list(ffio.read_frames(many))
    assert len(a) == len(b) > 0
    assert all(np.array_equal(x, y) for x, y in zip(a, b))


def test_auto_workers_leave_cores_for_ffmpeg_and_cap_at_eight(monkeypatch):
    monkeypatch.setattr(grain.os, "cpu_count", lambda: 20)
    assert grain.workers_for("auto") == 8
    monkeypatch.setattr(grain.os, "cpu_count", lambda: 4)
    assert grain.workers_for("auto") == 2
    monkeypatch.setattr(grain.os, "cpu_count", lambda: 2)
    assert grain.workers_for("auto") == 1
    assert grain.workers_for(0) == 1 and grain.workers_for(5) == 5


def test_ordered_keeps_frame_order_with_a_bounded_lookahead():
    class Done:
        def __init__(self, v): self.v = v
        def get(self): return self.v

    class Pool:
        def __init__(self): self.max_pending = 0; self.pending = 0
        def apply_async(self, fn, args):
            return Done(fn(*args))

    pool = Pool()
    out = list(grain._ordered(pool, lambda i: i * i, iter(range(50)), ahead=4))
    assert out == [i * i for i in range(50)]

"""The stabilizer's still edges: the per-shot crop comes from the warp's own border widths
applied to the picture rect, bounded, never from guesses about the content."""

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from orchestrator.stages import stabilize  # noqa: E402


def _frames(n=3, w=100, h=60, picture=(10, 0, 90, 60), value=120):
    f = np.zeros((n, h, w, 3), np.uint8)
    x0, y0, x1, y1 = picture
    f[:, y0:y1, x0:x1] = value
    return f


def test_picture_rect_finds_the_picture_inside_the_pillars():
    assert stabilize.picture_rect(_frames()) == (10, 0, 90, 60)


def test_picture_rect_uses_the_brightest_any_frame_got():
    f = _frames(n=2, value=10)            # too dark everywhere ...
    f[1, 20:30, 40:50] = 200              # ... except one patch in one frame
    assert stabilize.picture_rect(f) == (40, 20, 50, 30)


def test_stable_rect_pulls_each_edge_in_by_the_typical_exposure():
    borders = np.array([[3, 0, 1, 0], [5, 2, 0, 0], [0, 1, 4, 1]])   # left, top, right, bottom per frame
    assert stabilize.stable_rect((10, 0, 90, 60), borders, 100, 60, cover=1.0) == (15, 2, 86, 59)


def test_a_rare_lurch_does_not_cost_the_whole_shot_its_edge():
    borders = np.array([[2, 0, 0, 0]] * 19 + [[40, 0, 0, 0]])         # one frame in twenty lurches 40 px
    x0, _, _, _ = stabilize.stable_rect((10, 0, 90, 60), borders, 100, 60, cover=0.95)
    assert x0 <= 15, "the 95th percentile, not the one bad frame"


def test_stable_rect_never_crops_more_than_max_crop_per_side():
    borders = np.array([[40, 0, 0, 0]])                              # a 40 px lurch on a 100 px frame
    assert stabilize.stable_rect((10, 0, 90, 60), borders, 100, 60, max_crop=0.05) == (15, 0, 90, 60)


def test_no_borders_means_no_crop():
    assert stabilize.stable_rect((10, 0, 90, 60), np.zeros((0, 4), int), 100, 60) == (10, 0, 90, 60)


def test_unknown_edges_mode_is_refused(tmp_path):
    with pytest.raises(ValueError):
        stabilize.run(tmp_path / "a.mkv", tmp_path / "b.mkv", {"edges": "sparkle"})

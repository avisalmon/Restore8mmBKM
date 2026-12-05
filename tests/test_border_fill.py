"""The stabilizer's border fill: border pixels take what neighbouring frames showed there."""

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from orchestrator.stages import stabilize  # noqa: E402


def _scene(value: int, h=8, w=10) -> np.ndarray:
    return np.full((h, w, 3), value, dtype=np.uint8)


def test_forward_hold_fills_a_border_from_the_previous_frame():
    frames = [_scene(100), _scene(100), _scene(100)]
    masks = [np.zeros((8, 10), bool) for _ in frames]
    masks[2][:, :2] = True            # frame 2 exposes a 2 px strip on the left
    frames[2][:, :2] = 0
    out = list(stabilize.fill_borders(iter(frames), iter(masks), lookahead=2))
    assert len(out) == 3
    assert out[2][:, :2].min() == 100, "the strip is taken from frame 1"
    assert np.array_equal(out[0], frames[0])


def test_opening_frames_are_filled_backwards_from_the_future():
    frames = [_scene(100) for _ in range(4)]
    masks = [np.zeros((8, 10), bool) for _ in frames]
    for i in (0, 1):                  # the first two frames have a strip, no past to copy from
        masks[i][:3, :] = True
        frames[i][:3, :] = 0
    out = list(stabilize.fill_borders(iter(frames), iter(masks), lookahead=3))
    assert out[0][:3, :].min() == 100 and out[1][:3, :].min() == 100


def test_a_pixel_no_frame_ever_covered_stays_black():
    frames = [_scene(100) for _ in range(3)]
    masks = [np.zeros((8, 10), bool) for _ in frames]
    for i in range(3):
        masks[i][0, 0] = True
        frames[i][0, 0] = 0
    out = list(stabilize.fill_borders(iter(frames), iter(masks), lookahead=10))
    assert all(int(f[0, 0].max()) == 0 for f in out)


def test_short_shot_shorter_than_the_lookahead_still_comes_out_whole():
    frames = [_scene(7), _scene(8)]
    masks = [np.zeros((8, 10), bool), np.zeros((8, 10), bool)]
    out = list(stabilize.fill_borders(iter(frames), iter(masks), lookahead=24))
    assert [int(f[0, 0, 0]) for f in out] == [7, 8]

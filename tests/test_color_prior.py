"""The reel white-balance prior: a shot's gains are pulled toward the reel's, the reel's gains
are the median of its shots', and the prior lives in the same space as the stage's own estimate."""

import shutil
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from orchestrator.stages import color  # noqa: E402

CLIP = ROOT / "assets" / "test_clip.mp4"


def test_gray_world_gains_equalise_the_means():
    g = color.wb_gains([100.0, 120.0, 140.0])
    assert np.allclose(np.array(g) * np.array([100.0, 120.0, 140.0]), 120.0)


def test_blend_pulls_toward_the_reel_and_the_ends_are_exact():
    shot, reel = [1.2, 1.0, 0.8], [0.9, 1.0, 1.1]
    assert color.blend_gains(shot, reel, 0.0) == shot
    assert np.allclose(color.blend_gains(shot, reel, 1.0), reel)
    mid = color.blend_gains(shot, reel, 0.5)
    assert shot[0] > mid[0] > reel[0] and shot[2] < mid[2] < reel[2]
    assert color.blend_gains(shot, None, 0.6) == shot, "no prior: the shot stands alone"


def test_a_pink_shot_is_not_balanced_as_if_the_dress_were_gray():
    # a shot whose neutrals are honest but whose average is pink: on its own, gray-world
    # over-corrects toward green; with the reel prior at 0.6 most of that is undone
    pink_means = [110.0, 100.0, 150.0]           # B, G, R
    alone = color.wb_gains(pink_means)
    reel = [1.02, 1.0, 0.98]
    with_prior = color.blend_gains(alone, reel, 0.6)
    assert abs(with_prior[2] - 1.0) < abs(alone[2] - 1.0) * 0.5


@pytest.mark.skipif(shutil.which("ffprobe") is None, reason="needs ffmpeg")
def test_reel_prior_on_the_test_clip_gives_three_positive_gains():
    import subprocess
    n = int(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                            "stream=nb_read_frames", "-of", "csv=p=0", str(CLIP)], capture_output=True,
                           text=True).stdout.strip())
    prior = color.reel_prior(CLIP, [(0, n // 2), (n // 2, n)], 20.0, {"neutral_wb": True})
    assert prior["shots"] >= 1
    assert len(prior["gains"]) == 3 and all(0.3 < g < 3.0 for g in prior["gains"])


def test_shot_gains_fall_back_to_all_pixels_when_nothing_is_neutral():
    frames = [np.full((40, 60, 3), (200, 40, 40), np.uint8)]     # saturated blue, no neutrals
    g = color.shot_gains(frames, 0.5, 0.15)
    assert g is not None and len(g) == 3

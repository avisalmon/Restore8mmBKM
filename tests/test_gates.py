"""Per-shot gates: the conditions, the recipe validation, and the features on the bundled clip."""

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from orchestrator import analyze, pipeline  # noqa: E402


def test_gate_conditions_all_must_hold():
    f = {"faces": 2, "face_frac": 0.2, "motion": 3.0}
    assert analyze.gate_ok(f, None) == (True, "")
    assert analyze.gate_ok(f, {"faces_min": 1, "faces_max": 3, "face_frac_min": 0.12}) == (True, "")
    ok, why = analyze.gate_ok(f, {"faces_min": 1, "face_frac_min": 0.3})
    assert not ok and why == "face_frac 0.2 < 0.3"
    ok, why = analyze.gate_ok(f, {"faces_max": 1})
    assert not ok and why == "faces 2 > 1"
    assert analyze.gate_ok({}, {"motion_min": 1}) == (False, "motion 0.0 < 1")


def test_bad_gates_are_refused_with_a_clear_message():
    for bad in ({"faces_between": 1}, {"beauty_min": 1}, {"faces_min": "two"}):
        with pytest.raises(SystemExit, match="bad gate"):
            analyze.validate_gate(bad, "here")


def test_a_recipe_with_a_bad_gate_does_not_load(tmp_path):
    r = json.loads((ROOT / "recipes" / "family.json").read_text(encoding="utf-8"))
    r["pipeline"][0]["when"] = {"nonsense_min": 1}
    p = tmp_path / "broken.json"
    p.write_text(json.dumps(r), encoding="utf-8")
    with pytest.raises(SystemExit, match="bad gate"):
        pipeline.load_recipe(str(p))


def test_the_max_recipe_gates_its_two_slow_stages():
    r = pipeline.load_recipe("max")
    gated = {e["stage"]: e["when"] for e in r["pipeline"] if e.get("when")}
    assert set(gated) == {"upscale", "faces"}
    assert gated["faces"]["faces_min"] >= 1 and gated["faces"]["face_frac_min"] > 0


def test_the_yunet_model_ships_with_the_repo():
    assert analyze.YUNET.exists() and analyze.YUNET.stat().st_size > 200_000
    assert (analyze.YUNET.parent / "LICENSE").read_text(encoding="utf-8").startswith("MIT License")


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_features_of_the_test_pattern_clip():
    f = analyze.shot_features(ROOT / "assets" / "test_clip.mp4")
    assert set(f) == set(analyze.FEATURES)
    assert f["faces"] == 0 and f["face_frac"] == 0
    assert f["motion"] > 0 and 0 < f["luma"] < 255

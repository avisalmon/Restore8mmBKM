"""The domain toolkit: the four recipes load and validate, point only at what exists, and the reels never land
inside the tracked repo."""

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from orchestrator import paths, pipeline  # noqa: E402

RECIPES = ["faithful", "family", "vivid", "max"]


def test_exactly_the_four_menu_recipes_ship():
    assert sorted(p.stem for p in (ROOT / "recipes").glob("*.json")) == sorted(RECIPES)


@pytest.mark.parametrize("name", RECIPES)
def test_recipe_loads_and_its_name_matches_the_file(name):
    recipe = pipeline.load_recipe(name)
    assert recipe["name"] == name, "the name inside is used for output file names"
    assert recipe["description"]


@pytest.mark.parametrize("name", RECIPES)
def test_recipe_luts_exist(name):
    for entry in json.loads((ROOT / "recipes" / f"{name}.json").read_text(encoding="utf-8"))["pipeline"]:
        lut = entry.get("params", {}).get("lut")
        if lut:
            assert (ROOT / "config" / "luts" / f"{lut}.cube").exists(), lut


def test_family_is_the_tested_baseline():
    """Family is the v3-bkm2 baseline: local deflicker, near-neutral white balance, interpolation, no AI upscale."""
    stages = [e["stage"] for e in pipeline.load_recipe("family")["pipeline"]]
    assert stages == ["stabilize", "photometric", "scratch", "denoise", "light", "sharpen", "color", "interpolate", "grain"]


def test_reels_live_in_the_git_ignored_folder_by_default():
    ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "my_reels/*" in ignore
    assert paths.HOME == ROOT / "my_reels"
    if not paths.LOCATION_FILE.exists():
        assert paths.INPUTS == ROOT / "my_reels" / "scans"


def test_users_own_recipes_win(tmp_path, monkeypatch):
    mine = tmp_path / "family.json"
    data = json.loads((ROOT / "recipes" / "family.json").read_text(encoding="utf-8"))
    data["description"] = "my tweak"
    mine.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(pipeline, "USER_RECIPES", tmp_path)
    assert pipeline.load_recipe("family")["description"] == "my tweak"


def test_no_personal_names_in_shipped_files():
    """The examples are real family reels: their people's names stay out of the repo."""
    names = re.compile(r"(yossi|eran|bar.?mitzva)", re.I)
    for path in ROOT.rglob("*"):
        if path.is_file() and path.suffix in {".py", ".md", ".json", ".html", ".txt", ".yml"} and not {
            "env", ".git", "my_reels", "repo", "_dl"} & set(path.relative_to(ROOT).parts):
            if path.name != "test_toolkit.py":
                assert not names.search(path.read_text(encoding="utf-8", errors="ignore")), path


def _job(tmp_path, lines):
    logs = tmp_path / "reel1__family" / "logs"
    logs.mkdir(parents=True)
    for name, text in lines.items():
        (logs / name).write_text(text, encoding="utf-8")
    return tmp_path


def test_run_report_catches_a_stage_that_passed_through(tmp_path, monkeypatch, capsys):
    """A guard that cannot be tripped is worthless: a runner that copied a shot through must FAIL the report."""
    from tools import run_report

    work = _job(tmp_path, {"shot_000_interpolate.log": "[12:00:00] CUDA not available -> passthrough\n",
                           "shot_000_denoise.log": "[12:00:00] done\n"})
    monkeypatch.setattr(run_report, "WORK", work)
    assert run_report.main(["reel1", "family"]) == 1
    assert "FAIL  interpolate" in capsys.readouterr().out


def test_run_report_accepts_faces_skipping_a_shot_without_faces(tmp_path, monkeypatch):
    from tools import run_report

    work = _job(tmp_path, {"shot_000_faces.log": "[12:00:00] no faces / no final_results -> passthrough\n"})
    monkeypatch.setattr(run_report, "WORK", work)
    assert run_report.main(["reel1", "family"]) == 0

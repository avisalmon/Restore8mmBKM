"""The judge: the local metrics come out as finite numbers on the shipped test clip, a pair makes
contact sheets and a questions file with no model and no key, and the AI in the chat records its
answers with `answer`, translated back from the shuffled letters."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import judge  # noqa: E402

CLIP = ROOT / "assets" / "test_clip.mp4"
PY = Path(sys.executable)   # the interpreter running the tests, on any OS


def _run(*args):
    return subprocess.run([str(PY), str(ROOT / "tools" / "judge.py"), *map(str, args)],
                          capture_output=True, text=True, cwd=str(ROOT))


@pytest.mark.skipif(shutil.which("ffprobe") is None, reason="needs ffmpeg")
def test_metrics_are_finite_numbers_on_the_test_clip():
    m = judge.clip_metrics(CLIP)
    for key in ("flicker_pct", "sharpness", "halo", "grain", "shimmer", "ssim_t", "saturation"):
        assert np.isfinite(m[key]), key
    assert 0.0 < m["ssim_t"] <= 1.0
    assert m["frames"] > 0


@pytest.mark.skipif(shutil.which("ffprobe") is None, reason="needs ffmpeg")
def test_a_pair_writes_sheets_questions_and_a_record_without_any_model(tmp_path):
    out = tmp_path / "pair"
    r = _run("pair", CLIP, CLIP, "--out", out, "--frames", "2", "--seed", "7")
    assert r.returncode == 0, r.stdout + r.stderr
    rec = json.loads((out / "pair.json").read_text(encoding="utf-8"))
    assert rec["judge"] is None, "nobody has judged yet"
    assert len(rec["sheets"]) >= 1 and all(Path(s).exists() for s in rec["sheets"])
    assert {rec["shown_as_A"], rec["shown_as_B"]} == {str(CLIP)}
    q = (out / "questions.md").read_text(encoding="utf-8")
    for key in judge.QUESTIONS:
        assert f"**{key}**" in q
    assert "answer" in q and "A, B or same" in q


def test_the_judge_needs_no_key_and_no_sdk():
    src = (ROOT / "tools" / "judge.py").read_text(encoding="utf-8")
    assert "ANTHROPIC_API_KEY" not in src and "import anthropic" not in src
    assert "anthropic" not in (ROOT / "requirements.txt").read_text(encoding="utf-8")


def test_answer_translates_the_shown_letters_back_to_the_callers_sides(tmp_path):
    out = tmp_path / "pair"
    out.mkdir()
    rec = {"a": "x.mp4", "b": "y.mp4", "shown_as_A": "y.mp4", "shown_as_B": "x.mp4",
           "sheets": [], "metrics": {}, "judge": None}
    (out / "pair.json").write_text(json.dumps(rec), encoding="utf-8")
    answers = {q: {"choice": "A", "reason": "sharper"} for q in judge.QUESTIONS}
    answers["overall"] = {"choice": "same", "reason": "cannot tell"}
    answers["halo"] = {"choice": "B", "reason": "an outline"}
    (out / "answers.json").write_text(json.dumps(answers), encoding="utf-8")
    r = _run("answer", out, "--answers", out / "answers.json", "--by", "test")
    assert r.returncode == 0, r.stdout + r.stderr
    got = json.loads((out / "pair.json").read_text(encoding="utf-8"))["judge"]
    assert got["wax"]["winner"] == "b", "shown A was the caller's b"
    assert got["halo"]["winner"] == "a"
    assert got["overall"]["winner"] == "same"
    assert got["_by"] == "test" and got["wax"]["reason"] == "sharper"


def test_answer_refuses_a_missing_question_or_a_bare_choice(tmp_path):
    out = tmp_path / "pair"
    out.mkdir()
    (out / "pair.json").write_text(json.dumps({"a": "x", "b": "y", "shown_as_A": "x", "shown_as_B": "y",
                                               "sheets": [], "metrics": {}, "judge": None}), encoding="utf-8")
    partial = {"wax": {"choice": "C", "reason": ""}}
    r = _run("answer", out, "--json", json.dumps(partial))
    assert r.returncode == 2
    assert "halo: missing" in r.stdout and "choice must be" in r.stdout and "reason is required" in r.stdout
    assert json.loads((out / "pair.json").read_text(encoding="utf-8"))["judge"] is None


def test_calibrate_reads_the_chat_judge(tmp_path):
    out = tmp_path / "pair"
    out.mkdir()
    rec = {"a": "x", "b": "y", "shown_as_A": "x", "shown_as_B": "y", "sheets": [], "metrics": {},
           "judge": {q: {"winner": "a", "reason": "r"} for q in judge.QUESTIONS}}
    (out / "pair.json").write_text(json.dumps(rec), encoding="utf-8")
    cal = tmp_path / "cal.json"
    cal.write_text(json.dumps([{"pair": str(out), "human": {"wax": "a", "halo": "b"}}]), encoding="utf-8")
    r = _run("calibrate", cal)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "wax" in r.stdout and "need more pairs" in r.stdout


def test_every_question_has_a_schema_entry_with_a_forced_choice():
    for q in judge.QUESTIONS:
        assert judge.SCHEMA["properties"][q]["properties"]["choice"]["enum"] == ["A", "B", "same"]
    assert judge.SCHEMA["additionalProperties"] is False

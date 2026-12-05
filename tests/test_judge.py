"""The judge: the local metrics come out as finite numbers on the shipped test clip, a pair makes
contact sheets without any model, and without a key nothing is sent anywhere."""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import judge  # noqa: E402

CLIP = ROOT / "assets" / "test_clip.mp4"
PY = ROOT / "env" / "Scripts" / "python.exe"


def test_metrics_are_finite_numbers_on_the_test_clip():
    m = judge.clip_metrics(CLIP)
    for key in ("flicker_pct", "sharpness", "halo", "grain", "shimmer", "ssim_t", "saturation"):
        assert np.isfinite(m[key]), key
    assert 0.0 < m["ssim_t"] <= 1.0
    assert m["frames"] > 0


def test_a_pair_without_a_model_writes_sheets_and_a_record(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    out = tmp_path / "pair"
    rc = subprocess.run([str(PY), str(ROOT / "tools" / "judge.py"), "pair", str(CLIP), str(CLIP),
                         "--out", str(out), "--frames", "2", "--seed", "7"],
                        capture_output=True, text=True, cwd=str(ROOT), env={**__import__("os").environ, "ANTHROPIC_API_KEY": ""}).returncode
    assert rc == 0
    rec = json.loads((out / "pair.json").read_text(encoding="utf-8"))
    assert rec["model"] is None, "no key: nothing was asked"
    assert len(rec["sheets"]) >= 1 and all(Path(s).exists() for s in rec["sheets"])
    assert {rec["shown_as_A"], rec["shown_as_B"]} == {str(CLIP)}


def test_ask_model_refuses_to_run_without_a_key(monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert judge.ask_model([]) is None
    assert "nothing was sent" in capsys.readouterr().out


def test_every_question_has_a_schema_entry_with_a_forced_choice():
    for q in judge.QUESTIONS:
        assert judge.SCHEMA["properties"][q]["properties"]["choice"]["enum"] == ["A", "B", "same"]
    assert judge.SCHEMA["additionalProperties"] is False

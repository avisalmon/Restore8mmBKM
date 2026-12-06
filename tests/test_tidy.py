"""tidy: lists what a finished run left, never touches scans, results or an unfinished run, and
deletes only on --yes."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import tidy  # noqa: E402


def _tree(tmp: Path) -> tuple[Path, Path, Path]:
    home, out, work = tmp / "my_reels", tmp / "my_reels" / "restored", tmp / "my_reels" / "work"
    (home / "scans").mkdir(parents=True)
    (home / "scans" / "reel.mp4").write_bytes(b"scan")
    (out / "reel").mkdir(parents=True)
    for n in ("reel_family_1.viewing.mp4", "reel_family_1.sharing.mp4", "reel_family_1.recipe.json",
              "reel_family_1.archival.mkv", "reel_max_2.archival.mkv"):
        (out / "reel" / n).write_bytes(b"x" * 10)
    done = work / "reel__family"
    done.mkdir(parents=True)
    (done / "seg.mp4").write_bytes(b"x" * 100)
    (done / "manifest.json").write_text(json.dumps({"shots": {"_reel": {"encode": {"outputs": {
        "viewing": str(out / "reel" / "reel_family_1.viewing.mp4"), "_viewing_encoder": "svt"}}}}}))
    running = work / "reel__vivid"
    running.mkdir()
    (running / "manifest.json").write_text(json.dumps({"shots": {"_reel": {}}}))
    (running / "half.mkv").write_bytes(b"x" * 100)
    exp = home / "experiments" / "grain"
    exp.mkdir(parents=True)
    (exp / "A.mkv").write_bytes(b"x" * 50)
    (exp / "A.mp4").write_bytes(b"x" * 5)
    (exp / "notes.txt").write_text("keep")
    (home / "run.err").write_bytes(b"")
    return home, out, work


def test_candidates_pick_the_leftovers_and_spare_the_results(tmp_path):
    home, out, work = _tree(tmp_path)
    g = tidy.candidates(home, out, work)
    assert [p.name for p in g["work folders of finished reels"]] == ["reel__family"], "the running job stays"
    assert [p.name for p in g["archival mkv next to its mp4s"]] == ["reel_family_1.archival.mkv"], \
        "an archival with no mp4 beside it is the only copy and stays"
    assert [p.name for p in g["experiment intermediates"]] == ["A.mkv"]
    assert [p.name for p in g["stale logs"]] == ["run.err"]
    flat = {p for items in g.values() for p in items}
    for kept in (home / "scans" / "reel.mp4", out / "reel" / "reel_family_1.viewing.mp4",
                 out / "reel" / "reel_family_1.recipe.json", home / "experiments" / "grain" / "A.mp4",
                 home / "experiments" / "grain" / "notes.txt"):
        assert kept not in flat


def test_keep_work_leaves_every_work_folder(tmp_path):
    home, out, work = _tree(tmp_path)
    g = tidy.candidates(home, out, work, keep_work=True)
    assert g["work folders of finished reels"] == []


def test_finished_needs_outputs_that_exist(tmp_path):
    job = tmp_path / "job"
    job.mkdir()
    (job / "manifest.json").write_text(json.dumps({"shots": {"_reel": {"encode": {"outputs": {
        "viewing": str(tmp_path / "missing.mp4")}}}}}))
    assert not tidy.finished(job)
    assert not tidy.finished(tmp_path / "nowhere")

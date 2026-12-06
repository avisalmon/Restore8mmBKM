"""tidy.py — what a finished run left behind, and how much it weighs; deletes only on --yes.

A reel under --clean still leaves its per-shot mp4 segments and logs in the work folder (about one
reel's worth of finished output again), a sample run leaves a lossless archival .mkv many times the
size of its mp4s, and experiments leave lossless intermediates. None of it is needed once the result
has been watched: the viewing/sharing mp4s and the recipe.json are the result, and the pipeline can
redo a run from the scan and the recipe.

    python tools/tidy.py            list what could go, by group, with sizes (changes nothing)
    python tools/tidy.py --yes      delete it (the chat asks the user first: CLAUDE.md rule 5)
    python tools/tidy.py --keep-work    list/delete everything except work folders (a run you may resume)

Never touched: my_reels/scans (the originals), any .mp4 or .recipe.json in my_reels/restored, the judge
folder, recipes, PROGRESS.md, location.txt, and any work folder whose reel has no finished output yet.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from orchestrator.paths import HOME, OUT, WORK  # noqa: E402

INTERMEDIATE = {".mkv", ".ffindex", ".avs", ".npy", ".trf"}


def size_of(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def gb(n: int) -> str:
    return f"{n / 1e9:5.1f} GB"


def finished(job_dir: Path) -> bool:
    """A work folder is done when its manifest names outputs that exist on disk."""
    m = job_dir / "manifest.json"
    if not m.exists():
        return False
    try:
        data = json.loads(m.read_text(encoding="utf-8"))
        outs = data["shots"]["_reel"]["encode"]["outputs"]
    except (KeyError, TypeError, ValueError):
        return False
    files = [Path(v) for k, v in outs.items() if not k.startswith("_") and isinstance(v, str)]
    return bool(files) and all(f.exists() for f in files)


def candidates(home: Path = HOME, out: Path = OUT, work: Path = WORK, keep_work: bool = False) -> dict[str, list[Path]]:
    groups: dict[str, list[Path]] = {"work folders of finished reels": [], "archival mkv next to its mp4s": [],
                                     "experiment intermediates": [], "stale logs": []}
    if work.exists() and not keep_work:
        for job in sorted(p for p in work.iterdir() if p.is_dir()):
            if finished(job):
                groups["work folders of finished reels"].append(job)
    if out.exists():
        for mkv in sorted(out.rglob("*.archival.mkv")):
            stem = mkv.name[: -len(".archival.mkv")]
            if (mkv.parent / f"{stem}.viewing.mp4").exists() or (mkv.parent / f"{stem}.sharing.mp4").exists():
                groups["archival mkv next to its mp4s"].append(mkv)
    exp = home / "experiments"
    if exp.exists():
        for p in sorted(exp.rglob("*")):
            if p.is_file() and p.suffix.lower() in INTERMEDIATE:
                groups["experiment intermediates"].append(p)
    for p in sorted(home.glob("*.err")) + sorted(home.glob("*.pid")):
        if p.is_file() and p.stat().st_size == 0:
            groups["stale logs"].append(p)
    return groups


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yes", action="store_true", help="delete what is listed")
    ap.add_argument("--keep-work", action="store_true", help="leave work folders alone (a run you may resume)")
    args = ap.parse_args()
    groups = candidates(keep_work=args.keep_work)
    total = 0
    for name, items in groups.items():
        if not items:
            continue
        sub = sum(size_of(p) for p in items)
        total += sub
        print(f"{name}  ({len(items)}, {gb(sub).strip()})")
        for p in items[:12]:
            print(f"   {gb(size_of(p))}  {p}")
        if len(items) > 12:
            print(f"   ... and {len(items) - 12} more")
    if total == 0:
        print("nothing to tidy")
        return 0
    print(f"\ntotal {gb(total).strip()}")
    if not args.yes:
        print("nothing deleted; run again with --yes to delete (ask the user first)")
        return 0
    freed = 0
    for items in groups.values():
        for p in items:
            freed += size_of(p)
            if p.is_dir():
                shutil.rmtree(p, ignore_errors=True)
            else:
                p.unlink(missing_ok=True)
    print(f"deleted {gb(freed).strip()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""After a run: did every stage really do its work?

The GPU and AviSynth runners never crash a reel: on any error they copy the shot through unchanged
("passthrough") and the run still finishes. That is good for a 10-hour run, and dangerous for a judgment,
because a "restored" file may be missing a stage. This reads the run's logs and says so.

    .\\env\\Scripts\\python.exe tools\\run_report.py <scan name> [<recipe>]

Exit 0 = every stage worked (faces skipping shots with no face is normal), 1 = something passed through.
"""

from __future__ import annotations

import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from orchestrator.paths import WORK  # noqa: E402

# A passthrough for these reasons is expected behaviour, not a problem.
NORMAL = ("no big-enough face", "no faces")


def jobs(scan: str, recipe: str | None) -> list[Path]:
    pattern = f"{Path(scan).stem}__{recipe}*" if recipe else f"{Path(scan).stem}__*"
    return sorted(p for p in WORK.glob(pattern) if (p / "logs").is_dir())


def report(job: Path) -> int:
    problems: dict[str, Counter] = defaultdict(Counter)
    normal: Counter = Counter()
    logs = list((job / "logs").glob("*.log"))
    for log in logs:
        stage = log.stem.split("_", 2)[-1] if log.stem.startswith("shot_") else log.stem
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
            if "passthrough" not in line:
                continue
            if any(n in line for n in NORMAL):
                normal[stage] += 1
            else:
                problems[stage][line.split("] ", 1)[-1].strip()[:90]] += 1
    shots = len({p.stem.split("_")[1] for p in logs if p.stem.startswith("shot_")})
    print(f"\n{job.name}: {shots} shots, {len(logs)} logs")
    for stage, n in sorted(normal.items()):
        print(f"  OK    {stage}: {n} shot(s) skipped because they have no usable face (normal)")
    if not problems:
        print("  OK    every other stage did its work on every shot")
        return 0
    for stage, reasons in sorted(problems.items()):
        total = sum(reasons.values())
        print(f"  FAIL  {stage}: {total} shot(s) passed through UNCHANGED")
        for reason, n in reasons.most_common(3):
            print(f"          {n} x {reason}")
    print("  -> see the fix-a-failed-run skill; the logs are in", job / "logs")
    return 1


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    found = jobs(argv[0], argv[1] if len(argv) > 1 else None)
    if not found:
        print(f"No run found for {argv[0]} under {WORK}")
        return 2
    return max(report(j) for j in found)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

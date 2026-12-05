"""Make a before/after video: the original scan on the left, the restored result on the right, labeled,
played in sync at the restored frame rate. This is what the user watches to judge a recipe.

    .\\env\\Scripts\\python.exe tools\\before_after.py <scan> <recipe or restored file> [--cut 2:10-2:40]

<scan>      a file name in my_reels/scans/ (or a path)
<recipe>    a recipe name: uses the newest <scan>_<recipe>_*.viewing.mp4 in my_reels/restored/<scan>/
            or a path to any restored .mp4
--cut       the same ranges the restored clip was made with (so the original shows the same moments)

Output: my_reels/restored/<scan>/_before_after_<recipe>.mp4  (H.264, plays everywhere)
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from orchestrator.paths import INPUTS, OUT  # noqa: E402

FONT = "C\\:/Windows/Fonts/arial.ttf"


def to_seconds(t: str) -> float:
    secs = 0.0
    for part in t.split(":"):
        secs = secs * 60 + float(part)
    return secs


def probe(path: Path, entry: str) -> str:
    return subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", f"stream={entry}",
                           "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True).stdout.strip()


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scan")
    ap.add_argument("restored")
    ap.add_argument("--cut", help="ranges like 2:10-2:40 or 0-10,0:43-0:47")
    a = ap.parse_args(argv)

    scan = Path(a.scan) if Path(a.scan).exists() else INPUTS / a.scan
    if not scan.exists():
        print(f"scan not found: {a.scan} (looked in {INPUTS})")
        return 2
    restored = Path(a.restored)
    label = restored.stem if restored.exists() else a.restored
    if not restored.exists():
        found = sorted((OUT / scan.stem).glob(f"{scan.stem}_{a.restored}_*.viewing.mp4"))
        if not found:
            print(f"no restored file for recipe '{a.restored}' in {OUT / scan.stem}")
            return 2
        restored = found[-1]

    fps = probe(restored, "r_frame_rate") or "40/1"
    height = int(probe(restored, "height") or 720)
    height -= height % 2
    trims = ""
    if a.cut:
        parts = []
        for i, r in enumerate(a.cut.split(",")):
            s, e = (to_seconds(x) for x in r.split("-"))
            parts.append(f"[0:v]trim={s}:{e},setpts=PTS-STARTPTS[c{i}]")
        n = len(parts)
        trims = ";".join(parts) + ";" + "".join(f"[c{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[orig];"
        src = "[orig]"
    else:
        src = "[0:v]"
    text = "fontfile='{f}':fontcolor=white:fontsize=h/18:box=1:boxcolor=black@0.5:boxborderw=8:x=20:y=20:text='{t}'"
    graph = (f"{trims}{src}fps={fps},scale=-2:{height},setsar=1,drawtext={text.format(f=FONT, t='Original scan')}[l];"
             f"[1:v]scale=-2:{height},setsar=1,drawtext={text.format(f=FONT, t='Restored')}[r];"
             f"[l][r]hstack=inputs=2:shortest=1,format=yuv420p[v]")
    out = OUT / scan.stem / f"_before_after_{label}.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(scan), "-i", str(restored),
           "-filter_complex", graph, "-map", "[v]", "-c:v", "libx264", "-crf", "18", "-preset", "medium", str(out)]
    if subprocess.run(cmd).returncode != 0:
        print("ffmpeg failed; command was:\n" + " ".join(cmd))
        return 1
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

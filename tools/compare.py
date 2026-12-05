"""
compare.py — build a synced, labeled side-by-side GRID of recipe outputs so you
can live-compare looks in one window.

For a given input, it finds the LATEST viewing.mp4 of each named recipe under
my_reels/restored/<input>/ and tiles them into one looping mp4 (each clip plays in
parallel, in sync, looped N times).

Usage (from the repo root, inside env):
  python tools/compare.py scan_zb4qFtgDwsM faithful clean_pop clean_vivid
  python tools/compare.py scan_zb4qFtgDwsM faithful clean_vivid --cols 2 --loops 6
  python tools/compare.py scan_zb4qFtgDwsM --all         # every recipe that has an output

Output: my_reels/restored/<input>/_compare_<r1>-<r2>-...mp4
"""

from __future__ import annotations

import argparse
import math
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from orchestrator.paths import OUT  # noqa: E402
TILE_W, TILE_H = 640, 360   # both EVEN so any grid stays even-dimensioned (libx264 needs it)


def latest_output(stem: str, recipe: str) -> Path | None:
    cands = sorted((OUT / stem).glob(f"{stem}_{recipe}_*.viewing.mp4"))
    return cands[-1] if cands else None


def discover_recipes(stem: str) -> list[str]:
    """Every recipe that has at least one viewing output for this input."""
    seen = []
    for f in sorted((OUT / stem).glob(f"{stem}_*.viewing.mp4")):
        # <stem>_<recipe>_<timestamp>.viewing.mp4  -> recipe is the middle chunk
        mid = f.name[len(stem) + 1:].rsplit("_", 1)[0]
        if mid not in seen:
            seen.append(mid)
    return seen


def build(stem: str, recipes: list[str], cols: int, loops: int) -> Path:
    pairs = [(r, latest_output(stem, r)) for r in recipes]
    missing = [r for r, f in pairs if f is None]
    if missing:
        sys.exit(f"no output found for recipe(s): {', '.join(missing)} "
                 f"(looked in {OUT / stem})")
    pairs = [(r, f) for r, f in pairs if f]

    cols = max(1, min(cols, len(pairs)))
    rows = math.ceil(len(pairs) / cols)

    # a colon-free relative font path (ffmpeg drawtext chokes on the Windows drive colon)
    font = ROOT / "_compare_font.ttf"
    src_font = Path("C:/Windows/Fonts/arial.ttf")
    if src_font.exists() and not font.exists():
        shutil.copyfile(src_font, font)
    label_opts = "x=14:y=12:fontsize=30:fontcolor=white:box=1:boxcolor=black@0.6"
    use_font = font.exists()

    n = len(pairs)
    total = cols * rows                     # pad the grid so xstack has no gaps
    cmd = ["ffmpeg", "-y", "-v", "error"]
    for _, f in pairs:                       # real recipe clips (looped, in sync)
        cmd += ["-stream_loop", str(loops - 1), "-i", str(f)]
    for _ in range(total - n):               # black filler tiles for empty cells
        cmd += ["-f", "lavfi", "-i", f"color=c=black:s={TILE_W}x{TILE_H}:r=36"]

    chains, positions = [], []
    for k in range(total):
        col, row = k % cols, k // cols
        positions.append(f"{col * TILE_W}_{row * TILE_H}")
        if k < n:
            r = pairs[k][0]
            draw = f",drawtext=fontfile={font.name}:text={r}:{label_opts}" if use_font else ""
            chains.append(f"[{k}:v]scale={TILE_W}:{TILE_H}{draw}[v{k}]")
        else:
            chains.append(f"[{k}:v]scale={TILE_W}:{TILE_H}[v{k}]")
    inputs_lbl = "".join(f"[v{k}]" for k in range(total))
    filt = ";".join(chains) + \
        f";{inputs_lbl}xstack=inputs={total}:layout={'|'.join(positions)}[o]"

    out = OUT / stem / ("_compare_" + "-".join(r for r, _ in pairs) + ".mp4")
    cmd += ["-filter_complex", filt, "-map", "[o]", "-frames:v", str(loops * 72),
            "-c:v", "libx264", "-crf", "18", "-preset", "medium",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]
    try:
        rc = subprocess.run(cmd, stderr=subprocess.STDOUT).returncode
    finally:
        if font.exists():
            font.unlink()
    if rc != 0:
        sys.exit(f"ffmpeg grid build failed (rc={rc})")
    print(f"grid -> {out}  ({cols}x{rows}, {len(pairs)} recipes)")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Build a synced labeled grid of recipe outputs.")
    ap.add_argument("input", help="input stem, e.g. scan_zb4qFtgDwsM")
    ap.add_argument("recipes", nargs="*", help="recipe names to compare (in grid order)")
    ap.add_argument("--all", action="store_true", help="compare every recipe that has an output")
    ap.add_argument("--cols", type=int, default=2, help="grid columns (default 2)")
    ap.add_argument("--loops", type=int, default=5, help="times to loop the clip (default 5)")
    args = ap.parse_args()

    recipes = discover_recipes(args.input) if args.all else args.recipes
    if not recipes:
        sys.exit("give recipe names, or --all")
    build(args.input, recipes, args.cols, args.loops)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

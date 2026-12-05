"""
golden_frames.py — a fixed "golden frames" harness for eyes-off A/B iteration.

You tuned by eye. This makes the comparison automatic and repeatable: pick a
handful of telling MOMENTS once (a face close-up, a fast pan, a dark interior, a
scratch-heavy shot) and this exports a labeled contact sheet of those exact
moments across every recipe — and, optionally, the original source (before/after).

Why moments (seconds), not frame numbers: `interpolate` (RIFE) and `--cut` change
the frame COUNT/timing, so frame N of an interpolated 40fps output is not frame N
of the source. Seeking by timestamp keeps the same wall-clock instant aligned
across every output regardless of fps.

Usage (from the repo root, inside env):
  # default 6 evenly-spread moments, all recipes that have an output:
  python tools/golden_frames.py scan_zb4qFtgDwsM --all

  # named recipes + explicit moments + original source column (before/after):
  python tools/golden_frames.py my_reel family vivid \
      --at 8.3,12.0,45.5 --source

  # pixel-peep a crop (region of the FULL frame), scaled up 3x, for banding/halos:
  python tools/golden_frames.py my_reel family --at 30 \
      --crop 480x270+700+400 --zoom 3

Output: my_reels/restored/<input>/_golden_<r1>-<r2>-...png
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from orchestrator.paths import OUT, INPUTS  # noqa: E402
TILE_W, TILE_H = 480, 270          # per-cell size (even dims; libx264-friendly if reused)

_LABEL = "x=10:y=8:fontsize=22:fontcolor=white:box=1:boxcolor=black@0.6"


def latest_output(stem: str, recipe: str) -> Path | None:
    cands = sorted((OUT / stem).glob(f"{stem}_{recipe}_*.viewing.mp4"))
    return cands[-1] if cands else None


def discover_recipes(stem: str) -> list[str]:
    seen: list[str] = []
    for f in sorted((OUT / stem).glob(f"{stem}_*.viewing.mp4")):
        mid = f.name[len(stem) + 1:].rsplit("_", 1)[0]
        if mid not in seen:
            seen.append(mid)
    return seen


def resolve_source(stem: str, explicit: str | None) -> Path | None:
    if explicit:
        p = Path(explicit)
        return p if p.exists() else None
    for cand in sorted(INPUTS.glob(f"{stem}.*")):
        if cand.suffix.lower() in (".mp4", ".mkv", ".mov", ".avi", ".m4v", ".mkv"):
            return cand
    return None


def duration_s(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nokey=1:noprint_wrappers=1", str(path)],
        capture_output=True, text=True).stdout.strip()
    try:
        return float(out)
    except ValueError:
        return 0.0


def parse_crop(spec: str | None) -> str | None:
    """'WxH+X+Y' -> ffmpeg 'crop=W:H:X:Y' (a region of the full frame)."""
    if not spec:
        return None
    try:
        wh, x, y = spec.replace("-", "+").split("+")
        w, h = wh.lower().split("x")
        return f"crop={int(w)}:{int(h)}:{int(x)}:{int(y)}"
    except (ValueError, IndexError):
        sys.exit(f"bad --crop {spec!r}; want WxH+X+Y, e.g. 480x270+700+400")


def font_path() -> Path | None:
    """A colon-free relative font copy (ffmpeg drawtext chokes on 'C:' on Windows)."""
    font = ROOT / "_golden_font.ttf"
    src = Path("C:/Windows/Fonts/arial.ttf")
    if src.exists() and not font.exists():
        import shutil
        shutil.copyfile(src, font)
    return font if font.exists() else None


def extract_cell(video: Path, t: float, out_png: Path, label: str,
                 crop: str | None, zoom: float, font: Path | None) -> bool:
    vf = []
    if crop:
        vf.append(crop)
    if zoom and zoom != 1.0:
        vf.append(f"scale=iw*{zoom}:ih*{zoom}:flags=neighbor")
    vf.append(f"scale={TILE_W}:{TILE_H}:force_original_aspect_ratio=decrease")
    vf.append(f"pad={TILE_W}:{TILE_H}:(ow-iw)/2:(oh-ih)/2:black")
    if font:
        safe = label.replace(":", r"\:").replace("'", "")
        vf.append(f"drawtext=fontfile={font.name}:text='{safe}':{_LABEL}")
    cmd = ["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video),
           "-frames:v", "1", "-vf", ",".join(vf), str(out_png)]
    # cwd=ROOT so the relative font name resolves; harmless otherwise.
    return subprocess.run(cmd, cwd=str(ROOT),
                          stderr=subprocess.DEVNULL).returncode == 0 and out_png.exists()


def build(stem: str, recipes: list[str], times: list[float], source: Path | None,
          crop: str | None, zoom: float) -> Path:
    cols_src = [("source", source)] if source else []
    pairs = cols_src + [(r, latest_output(stem, r)) for r in recipes]
    missing = [r for r, f in pairs if f is None]
    if missing:
        sys.exit(f"no output for recipe(s): {', '.join(missing)} (looked in {OUT / stem})")

    cropf = parse_crop(crop)
    font = font_path()
    scratch = OUT / stem / "_golden_cells"
    scratch.mkdir(parents=True, exist_ok=True)

    ncols, nrows = len(pairs), len(times)
    tiles: list[Path] = []
    try:
        for j, t in enumerate(times):                 # rows = moments
            for i, (name, video) in enumerate(pairs):  # cols = recipes/source
                cell = scratch / f"cell_{j}_{i}.png"
                if not extract_cell(video, t, cell, f"{name} @ {t:g}s",
                                    cropf, zoom, font):
                    sys.exit(f"failed to extract {name} @ {t}s from {video}")
                tiles.append(cell)

        # Assemble the ncols x nrows grid with a single xstack (row-major inputs).
        cmd = ["ffmpeg", "-y", "-v", "error"]
        for tp in tiles:
            cmd += ["-i", str(tp)]
        positions = [f"{(k % ncols) * TILE_W}_{(k // ncols) * TILE_H}"
                     for k in range(len(tiles))]
        inputs_lbl = "".join(f"[{k}:v]" for k in range(len(tiles)))
        filt = f"{inputs_lbl}xstack=inputs={len(tiles)}:layout={'|'.join(positions)}[o]"
        out = OUT / stem / ("_golden_" + "-".join(n for n, _ in pairs) + ".png")
        cmd += ["-filter_complex", filt, "-map", "[o]", str(out)]
        if subprocess.run(cmd, stderr=subprocess.STDOUT).returncode != 0:
            sys.exit("xstack grid build failed")
    finally:
        for tp in tiles:
            tp.unlink(missing_ok=True)
        try:
            scratch.rmdir()
        except OSError:
            pass
        if font and font.exists():
            font.unlink()

    print(f"golden sheet -> {out}  ({ncols} cols x {nrows} moments)")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Fixed golden-frames contact sheet across recipe outputs.")
    ap.add_argument("input", help="input stem, e.g. scan_zb4qFtgDwsM")
    ap.add_argument("recipes", nargs="*", help="recipe names (grid columns, in order)")
    ap.add_argument("--all", action="store_true", help="every recipe that has an output")
    ap.add_argument("--at", help="comma list of moments in seconds, e.g. 8.3,12,45.5 "
                                 "(default: 6 spread across the clip)")
    ap.add_argument("--source", nargs="?", const="", metavar="PATH",
                    help="add an original-source column (before/after); optional path")
    ap.add_argument("--crop", metavar="WxH+X+Y", help="crop a region for pixel-peeping")
    ap.add_argument("--zoom", type=float, default=1.0, help="scale the crop up NxN")
    args = ap.parse_args()

    recipes = discover_recipes(args.input) if args.all else args.recipes
    if not recipes:
        sys.exit("give recipe names, or --all")

    source = resolve_source(args.input, args.source or None) if args.source is not None else None
    if args.source is not None and source is None:
        print("warning: --source given but no source video found; skipping that column")

    if args.at:
        times = [float(x) for x in args.at.split(",") if x.strip()]
    else:
        probe_from = source or latest_output(args.input, recipes[0])
        dur = duration_s(probe_from) if probe_from else 0.0
        times = [round(dur * f, 2) for f in (0.10, 0.25, 0.40, 0.55, 0.70, 0.85)] \
            if dur > 0 else [1.0]

    build(args.input, recipes, times, source, args.crop, args.zoom)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

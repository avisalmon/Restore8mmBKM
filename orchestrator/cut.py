"""
cut.py — cut & stitch (frame-accurate trim + concat).

Keep one or more time ranges from a source video and stitch them, in order,
into a new clip. Everything outside the kept ranges is dropped. The source in
my_reels/scans/ is NEVER modified — outputs go to my_reels/restored/.

Two ways to specify the cut list:

  CLI:   python -m orchestrator.cut my_reel.mp4 --keep 0-10,0:43-0:47
  JSON:  python -m orchestrator.cut --edl my_reels/edits/my_reel.json

Time formats accepted anywhere: seconds (10, 10.5) or timecode (0:43, 1:23:45,
1:23.5). Ranges are start-end; the start is inclusive, the end exclusive.

Produces two outputs (both lossless-derived, so identical content):
  my_reels/restored/<name>.cut.mkv   lossless FFV1 (feeds the pipeline)
  my_reels/restored/<name>.cut.mp4   playable H.264 (quick preview)

Cutting is frame-accurate: the source is fully decoded and frames are selected
by timestamp (no keyframe snapping), so 'second 43' is exactly second 43.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from . import ffio

ROOT = Path(__file__).resolve().parent.parent
from orchestrator.paths import INPUTS as INPUT, OUT  # noqa: E402
FFMPEG = "ffmpeg"


# ---------------------------------------------------------------------------
# time / range parsing
# ---------------------------------------------------------------------------
def parse_time(value) -> float:
    """Parse seconds (float/int) or a timecode 'HH:MM:SS.ms' / 'MM:SS' -> seconds."""
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if ":" not in s:
        return float(s)
    parts = s.split(":")
    if len(parts) > 3:
        raise ValueError(f"bad timecode: {value!r}")
    sec = 0.0
    for p in parts:
        sec = sec * 60 + float(p)
    return sec


@dataclass
class Range:
    start: float
    end: float

    def __post_init__(self):
        if self.end <= self.start:
            raise ValueError(f"range end ({self.end}) must be > start ({self.start})")

    @property
    def dur(self) -> float:
        return self.end - self.start


def parse_keep_cli(spec: str) -> list[Range]:
    """'0-10,0:43-0:47' -> [Range(0,10), Range(43,47)]."""
    ranges = []
    for chunk in spec.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if "-" not in chunk:
            raise ValueError(f"range must be start-end, got {chunk!r}")
        a, b = chunk.split("-", 1)
        ranges.append(Range(parse_time(a), parse_time(b)))
    return ranges


def parse_keep_list(items: list) -> list[Range]:
    """[[0,10],['0:43','0:47']] -> [Range, Range]."""
    return [Range(parse_time(a), parse_time(b)) for a, b in items]


# ---------------------------------------------------------------------------
# ffmpeg cut/stitch
# ---------------------------------------------------------------------------
def has_audio(src: Path) -> bool:
    """True if the source has at least one audio stream."""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0",
         "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(src)],
        capture_output=True, text=True,
    ).stdout.strip()
    return bool(out)


def _select_expr(ranges: list[Range]) -> str:
    # keep frames/samples whose timestamp is in [start, end) for ANY range
    terms = [f"gte(t,{r.start})*lt(t,{r.end})" for r in ranges]
    return "+".join(terms)


def cut_to_ffv1(src: Path, ranges: list[Range], dst: Path, log_path: Path,
                keep_audio: bool) -> None:
    """
    Single decode pass: select kept frames (and audio samples), renumber both
    timestamps, write lossless FFV1 video + lossless FLAC audio. When the source
    is silent, write video only.
    """
    dst.parent.mkdir(parents=True, exist_ok=True)
    expr = _select_expr(ranges)

    if keep_audio:
        # Cut video and audio with the SAME range expression so they stay in
        # sync, then renumber both PTS chains to start at zero and be contiguous.
        filt = (
            f"[0:v]select='{expr}',setpts=N/FRAME_RATE/TB[v];"
            f"[0:a]aselect='{expr}',asetpts=N/SR/TB[a]"
        )
        cmd = [
            FFMPEG, "-y", "-v", "error", "-i", str(src),
            "-filter_complex", filt, "-map", "[v]", "-map", "[a]",
            "-c:v", "ffv1", "-level", "3", "-g", "1",
            "-c:a", "flac",  # lossless audio in the FFV1/MKV master
            str(dst),
        ]
    else:
        cmd = [
            FFMPEG, "-y", "-v", "error", "-i", str(src),
            "-vf", f"select='{expr}',setpts=N/FRAME_RATE/TB",
            "-an",
            "-c:v", "ffv1", "-level", "3", "-g", "1",
            str(dst),
        ]

    with open(log_path, "wb") as log:
        rc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=log).returncode
    if rc != 0:
        raise RuntimeError(f"cut failed (rc={rc}); see {log_path}")


def ffv1_to_preview(src: Path, dst: Path, log_path: Path, keep_audio: bool) -> None:
    """Derive a playable H.264 mp4 from the lossless cut (same content)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        FFMPEG, "-y", "-v", "error", "-i", str(src),
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p",
    ]
    cmd += (["-c:a", "aac", "-b:a", "192k"] if keep_audio else ["-an"])
    cmd += ["-movflags", "+faststart", str(dst)]
    with open(log_path, "wb") as log:
        rc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=log).returncode
    if rc != 0:
        raise RuntimeError(f"preview encode failed (rc={rc}); see {log_path}")


# ---------------------------------------------------------------------------
# orchestration
# ---------------------------------------------------------------------------
def resolve_source(name_or_path: str) -> Path:
    p = Path(name_or_path)
    if p.exists():
        return p
    cand = INPUT / name_or_path
    if cand.exists():
        return cand
    raise FileNotFoundError(f"source not found: {name_or_path} (looked in my_reels/scans/ too)")


def run(source: str, ranges: list[Range], out_name: str | None) -> int:
    src = resolve_source(source)
    info = ffio.probe(src)
    dur = info.nframes / info.fps if info.fps else 0.0

    # validate ranges against duration
    for r in ranges:
        if r.start < 0 or r.end > dur + 1e-3:
            print(f"WARNING: range {r.start}-{r.end}s exceeds source duration "
                  f"({dur:.2f}s); it will be clamped by the decoder.")

    stem = out_name or f"{src.stem}.cut"
    OUT.mkdir(parents=True, exist_ok=True)
    logs = OUT / "_logs"
    logs.mkdir(exist_ok=True)
    mkv = OUT / f"{stem}.mkv"
    mp4 = OUT / f"{stem}.mp4"

    audio = has_audio(src)
    kept = sum(r.dur for r in ranges)
    print(f"source : {src.name}  {info.size} @ {info.fps:.3f}fps  {dur:.2f}s "
          f"({info.nframes} frames)  audio: {'yes' if audio else 'none'}")
    print("keep   : " + ", ".join(f"{r.start:g}-{r.end:g}s" for r in ranges)
          + f"   (~{kept:g}s of {len(ranges)} segment(s))")

    print(f"cutting -> {mkv.name} (lossless FFV1{' + FLAC audio' if audio else ''})...")
    cut_to_ffv1(src, ranges, mkv, logs / f"{stem}_cut.log", keep_audio=audio)

    print(f"preview -> {mp4.name} (H.264{' + AAC' if audio else ''})...")
    ffv1_to_preview(mkv, mp4, logs / f"{stem}_preview.log", keep_audio=audio)

    out_info = ffio.probe(mkv)
    out_dur = out_info.nframes / out_info.fps if out_info.fps else 0.0
    print(f"DONE   : {out_info.nframes} frames, {out_dur:.2f}s")
    print(f"  lossless : {mkv}")
    print(f"  playable : {mp4}")
    return 0


def load_edl(path: str) -> tuple[str, list[Range]]:
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    src = data["source"]
    ranges = parse_keep_list(data["keep"])
    return src, ranges


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Cut & stitch: keep time ranges, concat them.")
    ap.add_argument("source", nargs="?", help="video name in my_reels/scans/ (or a path)")
    ap.add_argument("--keep", help="ranges to keep, e.g. 0-10,0:43-0:47")
    ap.add_argument("--edl", help="JSON edit-list file with {source, keep:[[s,e],...]}")
    ap.add_argument("--out-name", help="output basename (default <source>.cut)")
    args = ap.parse_args(argv)

    if args.edl:
        source, ranges = load_edl(args.edl)
        if args.source:  # CLI source overrides the EDL's source if given
            source = args.source
    else:
        if not args.source or not args.keep:
            ap.error("provide SOURCE and --keep, or --edl FILE")
        source, ranges = args.source, parse_keep_cli(args.keep)

    if not ranges:
        ap.error("no ranges to keep")
    return run(source, ranges, args.out_name)


if __name__ == "__main__":
    raise SystemExit(main())

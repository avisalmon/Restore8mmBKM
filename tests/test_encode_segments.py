"""The disk-safe stitch: per-shot mp4 segments join by stream copy into the reel, frame-exact."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from orchestrator.stages import encode  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")


def _segment(path: Path, frames: int, color: str) -> Path:
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={color}:s=64x48:r=10",
                    "-frames:v", str(frames), "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


def _frames(path: Path) -> int:
    out = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries", "stream=nb_read_frames",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout
    return int(out.strip())


def test_concat_segments_joins_every_frame_of_every_shot_without_reencoding(tmp_path):
    segs = [_segment(tmp_path / f"s{i}.mp4", n, c) for i, (n, c) in enumerate([(7, "red"), (3, "green"), (12, "blue")])]
    outputs = encode.concat_segments({"sharing": segs, "viewing": []}, tmp_path / "out", "reel", log_dir=tmp_path)
    assert set(outputs) == {"sharing"}, "a tier with no segments is not produced"
    assert _frames(Path(outputs["sharing"])) == 7 + 3 + 12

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


def _duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout
    return float(out.strip())


def test_concat_segments_keeps_the_running_time_when_segments_use_different_clocks(tmp_path):
    # Per-shot segments inherit a slightly different frame rate and time base each (ms-rounded
    # MKV timestamps); joined by plain stream copy, a real reel came out 57 s short of 988 s.
    segs = []
    for i, (n, c, scale) in enumerate([(30, "red", 10240), (20, "green", 12800), (50, "blue", 15360)]):
        p = tmp_path / f"s{i}.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={c}:s=64x48:r=10",
                        "-frames:v", str(n), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-video_track_timescale", str(scale), str(p)], check=True)
        segs.append(p)
    outputs = encode.concat_segments({"viewing": segs}, tmp_path / "out", "reel", log_dir=tmp_path)
    out = Path(outputs["viewing"])
    assert _frames(out) == 100
    assert abs(_duration(out) - 10.0) < 0.05, "100 frames at 10 fps must still play for 10 seconds"
    assert not (tmp_path / "_concat_viewing_remux").exists(), "the remuxed copies are cleaned up"


def test_every_mp4_tier_is_written_on_the_common_clock(tmp_path):
    src = tmp_path / "src.mkv"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=64x48:r=10",
                    "-frames:v", "12", "-c:v", "ffv1", str(src)], check=True)
    outputs = encode.encode_all(src, tmp_path / "out", "seg", params={"av1_preset": 12}, log_dir=tmp_path,
                                skip_archival=True)
    for tier in ("viewing", "sharing"):
        tb = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=time_base",
                             "-of", "csv=p=0", outputs[tier]], capture_output=True, text=True).stdout.strip()
        assert tb == f"1/{encode.TIMESCALE}", f"{tier} is on {tb}"

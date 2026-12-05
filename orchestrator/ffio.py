"""
ffio.py — FFmpeg I/O layer (A4).

The v1 hang was the classic Windows pipe deadlock: when you give ffmpeg a PIPE
for BOTH stdout and stderr and only drain one, the other fills its OS buffer and
everything blocks forever. The rules enforced here:

  * Writing frames  -> pipe stdin ONLY; stdout=DEVNULL, stderr=logfile.
  * Reading frames  -> pipe stdout ONLY (and we drain it continuously);
                       stderr=logfile.
  * Never PIPE both stdout and stderr of the same process.

Everything between pipeline stages is lossless FFV1-in-MKV (A5).
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

import numpy as np

FFMPEG = "ffmpeg"
FFPROBE = "ffprobe"

# Bytes per pixel for bgr24 (what OpenCV uses).
_CHANNELS = 3


@dataclass
class VideoInfo:
    width: int
    height: int
    fps: float          # average frame rate as a float
    fps_str: str        # exact "num/den" for lossless rate passthrough
    nframes: int

    @property
    def size(self) -> str:
        return f"{self.width}x{self.height}"


def probe(path: str | Path) -> VideoInfo:
    """Read stream geometry with ffprobe (JSON out, no pipe deadlock risk)."""
    path = str(path)
    cmd = [
        FFPROBE, "-v", "error", "-select_streams", "v:0",
        "-show_entries",
        "stream=width,height,avg_frame_rate,r_frame_rate,nb_frames,nb_read_frames",
        "-of", "json", path,
    ]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
    s = json.loads(out)["streams"][0]

    rate = s.get("avg_frame_rate") or s.get("r_frame_rate") or "0/1"
    num, _, den = rate.partition("/")
    fps = float(num) / float(den) if den and float(den) != 0 else 0.0

    nframes = int(s.get("nb_frames") or 0)
    if nframes == 0:
        nframes = _count_frames(path)

    return VideoInfo(
        width=int(s["width"]),
        height=int(s["height"]),
        fps=fps,
        fps_str=rate,
        nframes=nframes,
    )


def _count_frames(path: str) -> int:
    """Exact frame count when the container doesn't store nb_frames."""
    cmd = [
        FFPROBE, "-v", "error", "-select_streams", "v:0",
        "-count_frames", "-show_entries", "stream=nb_read_frames",
        "-of", "default=nokey=1:noprint_wrappers=1", path,
    ]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()
    return int(out) if out.isdigit() else 0


def read_frames(path: str | Path, log_path: str | Path | None = None) -> Iterator[np.ndarray]:
    """
    Yield frames as HxWx3 uint8 (BGR) numpy arrays.

    Pipes stdout ONLY and drains it exactly frame-by-frame; stderr -> logfile.
    """
    path = str(path)
    info = probe(path)
    frame_bytes = info.width * info.height * _CHANNELS
    log = open(log_path, "wb") if log_path else subprocess.DEVNULL

    cmd = [
        FFMPEG, "-v", "error", "-i", path,
        "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log)
    try:
        while True:
            buf = proc.stdout.read(frame_bytes)
            if not buf or len(buf) < frame_bytes:
                break
            yield np.frombuffer(buf, np.uint8).reshape(info.height, info.width, _CHANNELS)
    finally:
        if proc.stdout:
            proc.stdout.close()
        proc.wait()
        if log not in (subprocess.DEVNULL, None):
            log.close()


def write_frames(
    frames: Iterable[np.ndarray],
    out_path: str | Path,
    fps: float | str,
    log_path: str | Path | None = None,
) -> Path:
    """
    Write BGR frames to lossless FFV1/MKV.

    Pipes stdin ONLY; stdout=DEVNULL, stderr=logfile. Size is inferred from the
    first frame, so the iterable must yield at least one frame.
    """
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    log = open(log_path, "wb") if log_path else subprocess.DEVNULL

    it = iter(frames)
    try:
        first = next(it)
    except StopIteration:
        raise ValueError("write_frames received no frames")

    h, w = first.shape[:2]
    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{w}x{h}", "-r", str(fps),
        "-i", "pipe:0",
        "-c:v", "ffv1", "-level", "3", "-g", "1",
        str(out_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log)
    try:
        proc.stdin.write(np.ascontiguousarray(first).tobytes())
        for f in it:
            proc.stdin.write(np.ascontiguousarray(f).tobytes())
    finally:
        proc.stdin.close()
        rc = proc.wait()
        if log not in (subprocess.DEVNULL, None):
            log.close()
    if rc != 0:
        raise RuntimeError(f"ffmpeg write failed (rc={rc}); see log: {log_path}")
    return out_path


def transcode_to_ffv1(src: str | Path, dst: str | Path, log_path: str | Path | None = None) -> Path:
    """
    Ingest: re-wrap any source into lossless FFV1/MKV without a Python frame loop.
    Pure file->file ffmpeg call (no pipes), used for A1/B1 ingest.
    """
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    log = open(log_path, "wb") if log_path else subprocess.DEVNULL
    cmd = [
        FFMPEG, "-y", "-v", "error", "-i", str(src),
        "-c:v", "ffv1", "-level", "3", "-g", "1",
        "-an",  # drop audio for the working master; remuxed at final encode
        str(dst),
    ]
    rc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=log).returncode
    if log not in (subprocess.DEVNULL, None):
        log.close()
    if rc != 0:
        raise RuntimeError(f"ingest transcode failed (rc={rc}); see log: {log_path}")
    return dst


def copy_lossless(src: str | Path, dst: str | Path, log_path: str | Path | None = None) -> Path:
    """
    Stream-copy a video container -> container with no re-encode (bit-exact).
    Used by stub stages in Phase 0 so the manifest/resume machinery is exercised
    without altering pixels.
    """
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    log = open(log_path, "wb") if log_path else subprocess.DEVNULL
    cmd = [FFMPEG, "-y", "-v", "error", "-i", str(src), "-c", "copy", str(dst)]
    rc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=log).returncode
    if log not in (subprocess.DEVNULL, None):
        log.close()
    if rc != 0:
        raise RuntimeError(f"lossless copy failed (rc={rc}); see log: {log_path}")
    return dst

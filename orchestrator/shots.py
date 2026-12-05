"""
shots.py — shot detection + per-shot segmentation (B2).

B2 (Phase 1): `detect_shots` splits the reel into individual shots with
PySceneDetect 0.7 AdaptiveDetector. Everything photometric downstream runs
per-shot, so this is the keystone — it must run first.

The Shot dataclass and the segment-extraction / reassembly interface were kept
stable from the Phase 0 stub, so swapping the detector did not touch the
orchestrator's job-grid, manifest, or resume machinery.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import ffio

FFMPEG = "ffmpeg"

# B2 tuning. 8mm reels flicker and gate-weave, which can trip a detector into
# false cuts, so we use the adaptive (rolling-average) detector rather than a
# fixed content threshold, with a minimum shot length to merge flicker spikes.
# The library default threshold (3.0) proved too conservative on real 8mm — on a
# 3-segment ground-truth clip it missed a known hard cut. 2.0 catches the real
# cuts without over-segmenting on flicker (verified by a threshold sweep).
MIN_SCENE_LEN = 15          # frames; candidate shots shorter than this are merged
ADAPTIVE_THRESHOLD = 2.0    # lower = cut more aggressively; tuned for 8mm


@dataclass
class Shot:
    index: int
    start_frame: int
    end_frame: int          # exclusive

    @property
    def id(self) -> str:
        return f"shot_{self.index:03d}"

    @property
    def nframes(self) -> int:
        return self.end_frame - self.start_frame


def detect_shots(master: str | Path,
                 min_scene_len: int = MIN_SCENE_LEN,
                 adaptive_threshold: float = ADAPTIVE_THRESHOLD,
                 info: "ffio.VideoInfo | None" = None) -> list[Shot]:
    """
    B2: split the reel into shots with PySceneDetect 0.7 AdaptiveDetector.

    Returns Shots that tile the whole reel with no gaps (start of the first is 0,
    end of the last is the reel length). If the detector finds no cuts — or is
    unavailable — the whole reel is returned as a single shot, so the pipeline
    still runs.
    """
    info = info or ffio.probe(master)   # the caller usually probed already (minutes on FFV1)

    try:
        from scenedetect import AdaptiveDetector, detect
        scenes = detect(
            str(master),
            AdaptiveDetector(adaptive_threshold=adaptive_threshold,
                             min_scene_len=min_scene_len),
        )
    except Exception:
        scenes = []

    if not scenes:
        return [Shot(index=0, start_frame=0, end_frame=info.nframes)]

    shots = [
        Shot(index=i, start_frame=start.frame_num, end_frame=end.frame_num)
        for i, (start, end) in enumerate(scenes)
    ]
    # Safety: guarantee the shots cover the whole reel exactly.
    shots[0].start_frame = 0
    shots[-1].end_frame = info.nframes
    return shots


def extract_segment(master: str | Path, shot: Shot, dst: str | Path,
                    log_path: str | Path | None = None,
                    fps: float | None = None, total_frames: int | None = None) -> Path:
    """
    Cut a shot out of the master into its own lossless FFV1 file.

    `fps`/`total_frames` should be passed in (the caller already probed the
    master once). Probing here per shot is a trap: the FFV1/MKV master has no
    frame-count header, so ffio.probe() FULL-DECODES all ~18k frames to count
    them — minutes, every shot. Only fall back to probing if not supplied.
    """
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)

    if fps is None or total_frames is None:
        info = ffio.probe(master)
        fps = fps or info.fps
        total_frames = total_frames if total_frames is not None else info.nframes

    # Single-shot fast path: whole reel -> bit-exact stream copy.
    if shot.start_frame == 0 and shot.end_frame >= total_frames:
        return ffio.copy_lossless(master, dst, log_path)

    log = open(log_path, "wb") if log_path else subprocess.DEVNULL
    # Seek to the shot (INPUT -ss, before -i) instead of a select filter that
    # decodes the master from frame 0 every time. The master is FFV1 with -g 1
    # (every frame a keyframe), so input seeking is fast AND frame-accurate.
    fps = fps or 18.0
    start_t = shot.start_frame / fps
    nframes = shot.end_frame - shot.start_frame
    cmd = [FFMPEG, "-y", "-v", "error",
           "-ss", f"{start_t:.6f}", "-i", str(master),
           "-frames:v", str(nframes), "-fps_mode", "passthrough",
           "-c:v", "ffv1", "-level", "3", "-g", "1", str(dst)]
    rc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=log).returncode
    if log not in (subprocess.DEVNULL, None):
        log.close()
    if rc != 0:
        raise RuntimeError(f"segment extract failed (rc={rc}); see {log_path}")
    return dst


def reassemble(shot_files: list[str | Path], dst: str | Path,
               log_path: str | Path | None = None) -> Path:
    """Concatenate processed per-shot files back into one lossless master."""
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)

    if len(shot_files) == 1:
        return ffio.copy_lossless(shot_files[0], dst, log_path)

    # concat demuxer needs a list file
    listfile = dst.parent / "_concat.txt"
    listfile.write_text(
        "".join(f"file '{Path(f).as_posix()}'\n" for f in shot_files),
        encoding="utf-8",
    )
    log = open(log_path, "wb") if log_path else subprocess.DEVNULL
    cmd = [FFMPEG, "-y", "-v", "error", "-f", "concat", "-safe", "0",
           "-i", str(listfile), "-c:v", "ffv1", "-level", "3", "-g", "1", str(dst)]
    rc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=log).returncode
    if log not in (subprocess.DEVNULL, None):
        log.close()
    if rc != 0:
        raise RuntimeError(f"reassemble failed (rc={rc}); see {log_path}")
    return dst

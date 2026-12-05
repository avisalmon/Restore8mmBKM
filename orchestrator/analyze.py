"""
analyze.py — cheap per-shot facts, and the gates that read them.

A reel of 8mm is mostly wide shots: landscapes, streets, groups across a hall. Running
face restoration or upscaling on those wastes hours of GPU and is the main source of
waxy faces (small faces get hallucinated). So every shot gets a few numbers, on the
CPU, in about a second, and a recipe stage may say when it wants to run:

    { "stage": "faces", "params": {...}, "when": { "faces_min": 1, "faces_max": 3, "face_frac_min": 0.12 } }

Features per shot (stored in the run's manifest, visible to the user and to a judge):
    faces       median number of faces across sampled frames (YuNet, OpenCV zoo, MIT)
    face_frac   median over frames of the largest face's height / frame height
    motion      median mean-absolute luma difference between consecutive frames (0..255), at 6 fps, 240p
    motion_p90  the 90th percentile of the same
    luma        mean luma (0..255) of the sampled frames

A gate is a dict of "<feature>_min" / "<feature>_max" conditions; all must hold.
December 2026 technology review, tier 1 item 3.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import cv2
import numpy as np

VERSION = "v1"
FFMPEG = "ffmpeg"
ROOT = Path(__file__).resolve().parent.parent
YUNET = ROOT / "models" / "yunet" / "face_detection_yunet_2023mar.onnx"
FEATURES = ("faces", "face_frac", "motion", "motion_p90", "luma")

_FACE_W, _FACE_H = 640, 360     # detection size: YuNet is happy here and it keeps the CPU cost at ~20 ms
_MOTION_W, _MOTION_H = 320, 180


def sample_frames(path: Path, fps: float, width: int | None, height: int | None, max_frames: int,
            log=subprocess.DEVNULL) -> np.ndarray:
    """Up to max_frames BGR frames at `fps`, resized to width x height (None: native size)."""
    if width is None or height is None:
        probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                "stream=width,height", "-of", "csv=p=0", str(path)], capture_output=True, text=True)
        width, height = (int(x) for x in probe.stdout.strip().split(",")[:2])
    cmd = [FFMPEG, "-v", "error", "-i", str(path), "-vf", f"fps={fps},scale={width}:{height}",
           "-frames:v", str(max_frames), "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
    raw = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=log).stdout
    n = len(raw) // (width * height * 3)
    return np.frombuffer(raw[: n * width * height * 3], np.uint8).reshape(n, height, width, 3)


def _detector():
    if not YUNET.exists():
        raise FileNotFoundError(f"YuNet model missing: {YUNET} (it ships with the repo; re-pull)")
    return cv2.FaceDetectorYN.create(str(YUNET), "", (_FACE_W, _FACE_H), score_threshold=0.6)


def shot_features(segment: str | Path, log_path: str | Path | None = None,
                  max_face_frames: int = 8, motion_seconds: int = 20) -> dict[str, float]:
    segment = Path(segment)
    log = open(log_path, "ab") if log_path else subprocess.DEVNULL
    try:
        faces_frames = sample_frames(segment, 1.0, _FACE_W, _FACE_H, max_face_frames, log)
        if len(faces_frames) == 0:   # shorter than a second: take the first frame
            faces_frames = sample_frames(segment, 30.0, _FACE_W, _FACE_H, 1, log)
        motion_frames = sample_frames(segment, 6.0, _MOTION_W, _MOTION_H, 6 * motion_seconds, log)
    finally:
        if log not in (subprocess.DEVNULL, None):
            log.close()

    det = _detector()
    counts, fracs, lumas = [], [], []
    for f in faces_frames:
        _, found = det.detect(f)
        boxes = found if found is not None else np.zeros((0, 15), np.float32)
        counts.append(len(boxes))
        fracs.append(float(boxes[:, 3].max() / _FACE_H) if len(boxes) else 0.0)
        lumas.append(float(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).mean()))

    gray = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(np.float32) for f in motion_frames]
    diffs = [float(np.abs(a - b).mean()) for a, b in zip(gray, gray[1:])] or [0.0]

    return {
        "faces": float(np.median(counts)) if counts else 0.0,
        "face_frac": round(float(np.median(fracs)) if fracs else 0.0, 4),
        "motion": round(float(np.median(diffs)), 3),
        "motion_p90": round(float(np.percentile(diffs, 90)), 3),
        "luma": round(float(np.mean(lumas)) if lumas else 0.0, 2),
    }


def validate_gate(when: dict, where: str) -> None:
    for key, value in when.items():
        feat, _, op = key.rpartition("_")
        if feat not in FEATURES or op not in ("min", "max") or not isinstance(value, (int, float)):
            raise SystemExit(f"{where}: bad gate {key!r}: use <feature>_min or <feature>_max with a number; "
                             f"features: {', '.join(FEATURES)}")


def gate_ok(features: dict[str, float], when: dict | None) -> tuple[bool, str]:
    """(True, "") when every condition holds, else (False, the first failing condition in words)."""
    for key, value in (when or {}).items():
        feat, _, op = key.rpartition("_")
        have = features.get(feat, 0.0)
        if op == "min" and have < value:
            return False, f"{feat} {have} < {value}"
        if op == "max" and have > value:
            return False, f"{feat} {have} > {value}"
    return True, ""

"""
tracks.py — every face in the shot, one restoration per face track.

KEEP (and every other face restorer) works on one aligned 512 px face at a time, and its
own driver takes the largest face in the frame and stacks the whole shot on the GPU. For a
reel of home movies that means: at a table of six, one person gets restored; a long shot
runs out of memory; and the restorer reads and writes full frames (4K after the upscale)
for every face it touches, which is where most of the hours went.

This module does the colourist's version instead (December 2026 review, tier 1 item 4):

    detect  every face on a sampled frame with YuNet (OpenCV zoo, MIT; the same model the
            orchestrator's gates use), at a small size, on the CPU;
    track   match detections frame to frame by overlap into tracks, fill the frames in
            between, smooth the box over time (a face does not jitter);
    crop    a square window around each track at a fixed size per track, written as 512 px
            frames: the restorer sees one big centred face and a short clip;
    paste   the restored window back, blended with the original only where the restorer
            changed something, with a soft edge and at a chosen strength (70 to 80 percent
            is what people use to keep skin from turning to wax).

Pure numpy and OpenCV, no torch: it runs in the KEEP runner's env but is importable from
the orchestrator env too, so the tests run there without a GPU.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent.parent
YUNET = ROOT / "models" / "yunet" / "face_detection_yunet_2023mar.onnx"

DETECT_WIDTH = 640          # detection size; YuNet is happy here and it keeps a frame at ~20 ms on the CPU


# ----------------------------------------------------------------------------- detection

def detector(width: int, height: int, score: float = 0.6):
    if not YUNET.exists():
        raise FileNotFoundError(f"YuNet model missing: {YUNET} (it ships with the repo; re-pull)")
    return cv2.FaceDetectorYN.create(str(YUNET), "", (width, height), score_threshold=score)


def detect_frame(det, frame_bgr: np.ndarray, det_w: int, det_h: int) -> np.ndarray:
    """Face boxes (N, 4) as x, y, w, h in the frame's own pixels."""
    h, w = frame_bgr.shape[:2]
    small = cv2.resize(frame_bgr, (det_w, det_h), interpolation=cv2.INTER_AREA)
    _, found = det.detect(small)
    if found is None or len(found) == 0:
        return np.zeros((0, 4), np.float32)
    boxes = found[:, :4].astype(np.float32)
    boxes[:, [0, 2]] *= w / det_w
    boxes[:, [1, 3]] *= h / det_h
    return boxes


def detect_sequence(frames, every: int = 2) -> tuple[dict[int, np.ndarray], int, tuple[int, int]]:
    """Run the detector on every `every`-th frame of an iterable of BGR frames (a frame
    given as None is skipped, so a caller need not even decode the frames in between).
    Returns ({frame index: boxes}, number of frames, (width, height))."""
    det = None
    dets: dict[int, np.ndarray] = {}
    n = 0
    size = (0, 0)
    for i, frame in enumerate(frames):
        n = i + 1
        if frame is None or i % every:
            continue
        h, w = frame.shape[:2]
        size = (w, h)
        if det is None:
            det_h = max(32, int(round(DETECT_WIDTH * h / w)))
            det = detector(DETECT_WIDTH, det_h)
        dets[i] = detect_frame(det, frame, DETECT_WIDTH, det_h)
    return dets, n, size


# ----------------------------------------------------------------------------- tracking

@dataclass
class Track:
    start: int                      # first frame with the face (inclusive)
    boxes: np.ndarray               # (n, 4) x, y, w, h per frame from start, smoothed
    hits: int = 0                   # frames where the detector actually saw it
    id: int = 0
    notes: list[str] = field(default_factory=list)

    @property
    def end(self) -> int:           # exclusive
        return self.start + len(self.boxes)

    @property
    def height(self) -> float:      # the typical face height, px
        return float(np.median(self.boxes[:, 3]))


def iou(a: np.ndarray, b: np.ndarray) -> float:
    ax1, ay1 = a[0] + a[2], a[1] + a[3]
    bx1, by1 = b[0] + b[2], b[1] + b[3]
    iw = max(0.0, min(ax1, bx1) - max(a[0], b[0]))
    ih = max(0.0, min(ay1, by1) - max(a[1], b[1]))
    inter = iw * ih
    union = a[2] * a[3] + b[2] * b[3] - inter
    return float(inter / union) if union > 0 else 0.0


def _interpolate(known: dict[int, np.ndarray], start: int, end: int) -> np.ndarray:
    """Boxes for every frame in [start, end) by linear interpolation between the known ones."""
    idx = np.array(sorted(known))
    vals = np.stack([known[i] for i in idx])
    out = np.empty((end - start, 4), np.float32)
    for k in range(4):
        out[:, k] = np.interp(np.arange(start, end), idx, vals[:, k])
    return out


def smooth_boxes(boxes: np.ndarray, sigma: float = 4.0) -> np.ndarray:
    """Gaussian smoothing over time of the box centre and size: KEEP smooths its landmarks
    with sigma 5 for the same reason; a face box that jitters makes a crop that jitters."""
    if len(boxes) < 3 or sigma <= 0:
        return boxes.astype(np.float32)
    radius = int(3 * sigma)
    x = np.arange(-radius, radius + 1)
    k = np.exp(-0.5 * (x / sigma) ** 2)
    k /= k.sum()
    padded = np.pad(boxes, ((radius, radius), (0, 0)), mode="edge")
    out = np.stack([np.convolve(padded[:, c], k, mode="valid") for c in range(4)], axis=1)
    return out.astype(np.float32)


def build_tracks(dets: dict[int, np.ndarray], n_frames: int, iou_min: float = 0.3,
                 max_gap: int = 12, min_frames: int = 6, sigma: float = 4.0) -> list[Track]:
    """Greedy overlap tracking: each detection joins the live track whose last box overlaps
    it most (IoU over `iou_min`), else starts a new track. A track survives `max_gap` frames
    without a detection (a turned head, a blink of the detector), then closes. Tracks shorter
    than `min_frames` are dropped. Frames between detections are interpolated; the result is
    smoothed over time."""
    live: list[dict] = []        # {"known": {frame: box}, "last_frame": int}
    closed: list[dict] = []
    for f in range(n_frames):
        boxes = dets.get(f)
        if boxes is None:
            continue
        # close tracks that have gone quiet
        still = []
        for t in live:
            (closed if f - t["last_frame"] > max_gap else still).append(t)
        live = still
        taken = set()
        order = sorted(range(len(boxes)), key=lambda i: -boxes[i][2] * boxes[i][3])   # big faces first
        for i in order:
            best, best_iou = None, iou_min
            for ti, t in enumerate(live):
                if ti in taken:
                    continue
                score = iou(t["known"][t["last_frame"]], boxes[i])
                if score >= best_iou:
                    best, best_iou = ti, score
            if best is None:
                live.append({"known": {f: boxes[i]}, "last_frame": f})
                taken.add(len(live) - 1)
            else:
                live[best]["known"][f] = boxes[i]
                live[best]["last_frame"] = f
                taken.add(best)
    closed.extend(live)

    tracks = []
    for t in closed:
        frames = sorted(t["known"])
        start, end = frames[0], frames[-1] + 1
        if end - start < min_frames:
            continue
        boxes = smooth_boxes(_interpolate(t["known"], start, end), sigma)
        tracks.append(Track(start=start, boxes=boxes, hits=len(frames)))
    tracks.sort(key=lambda t: -t.height)
    for i, t in enumerate(tracks):
        t.id = i
    return tracks


def select_tracks(tracks: list[Track], frame_h: int, min_face_frac: float = 0.08,
                  max_tracks: int = 6, min_hit_frac: float = 0.3) -> tuple[list[Track], list[str]]:
    """The tracks worth restoring, biggest first, and a line per rejected one.
    Too small a face (fewer pixels than the restorer can read) is hallucinated, not restored,
    so it is left alone; a track the detector saw on too few of its frames is probably not a
    face; and at most `max_tracks` faces are restored AT THE SAME TIME (a shot that cuts from
    one person to a table of six is two groups, not one)."""
    kept, why = [], []
    n_frames = max((t.end for t in tracks), default=0)
    busy = np.zeros(n_frames, int)
    for t in tracks:
        frac = t.height / frame_h
        hit_frac = t.hits / len(t.boxes)
        if frac < min_face_frac:
            why.append(f"track {t.id}: face {frac * 100:.1f}% of frame height < {min_face_frac * 100:.0f}%, left alone")
        elif hit_frac < min_hit_frac:
            why.append(f"track {t.id}: seen on {hit_frac * 100:.0f}% of its frames, probably not a face")
        elif busy[t.start:t.end].max() >= max_tracks:
            why.append(f"track {t.id}: already {max_tracks} faces on screen, left alone")
        else:
            kept.append(t)
            busy[t.start:t.end] += 1
    return kept, why


# ----------------------------------------------------------------------------- crop and paste

def crop_windows(track: Track, frame_w: int, frame_h: int, scale: float = 2.2) -> np.ndarray:
    """One square window per frame of the track, (n, 3) as x0, y0, side. The side is fixed
    for the whole track (the restorer must see the face at a steady size); the centre follows
    the smoothed box and is clamped so the window stays inside the frame."""
    sides = scale * np.maximum(track.boxes[:, 2], track.boxes[:, 3])
    side = int(np.ceil(np.percentile(sides, 90)))
    side = min(side + side % 2, frame_w - frame_w % 2, frame_h - frame_h % 2)
    cx = track.boxes[:, 0] + track.boxes[:, 2] / 2
    cy = track.boxes[:, 1] + track.boxes[:, 3] / 2
    x0 = np.clip(np.round(cx - side / 2), 0, frame_w - side).astype(int)
    y0 = np.clip(np.round(cy - side / 2), 0, frame_h - side).astype(int)
    return np.stack([x0, y0, np.full_like(x0, side)], axis=1)


def cut(frame: np.ndarray, window: np.ndarray, size: int = 512) -> np.ndarray:
    x0, y0, s = (int(v) for v in window)
    patch = frame[y0:y0 + s, x0:x0 + s]
    interp = cv2.INTER_AREA if s > size else cv2.INTER_CUBIC
    return cv2.resize(patch, (size, size), interpolation=interp)


def change_mask(before: np.ndarray, after: np.ndarray, tau: float = 6.0, grow: int = 9,
                feather: int = 15) -> np.ndarray:
    """Where the restorer changed the window, 0..1, soft-edged. The window round-trips
    through 512 px, so outside the face `after` differs from `before` only by resampling;
    this mask keeps those pixels at exactly the original, and lets the face through."""
    diff = cv2.absdiff(before, after).max(axis=2).astype(np.float32)
    diff = cv2.GaussianBlur(diff, (0, 0), 2.0)
    m = np.clip(diff / tau, 0.0, 1.0)
    if grow > 0:
        m = cv2.dilate(m, np.ones((grow, grow), np.uint8))
    if feather > 0:
        m = cv2.GaussianBlur(m, (0, 0), feather / 3.0)
    return m


def paste(frame: np.ndarray, restored512: np.ndarray, window: np.ndarray, blend: float = 0.75,
          tau: float = 6.0) -> np.ndarray:
    """The frame with the restored window blended in: `blend` of the restored face where the
    restorer changed something, the untouched original everywhere else. In place, and returned."""
    x0, y0, s = (int(v) for v in window)
    region = frame[y0:y0 + s, x0:x0 + s]
    interp = cv2.INTER_LANCZOS4 if s > 512 else cv2.INTER_AREA
    back = cv2.resize(restored512, (s, s), interpolation=interp)
    before = cv2.resize(cut(frame, window), (s, s), interpolation=interp)   # the same round trip, no restoration
    w = (change_mask(before, back, tau) * float(blend))[..., None]
    out = region.astype(np.float32) * (1.0 - w) + back.astype(np.float32) * w
    frame[y0:y0 + s, x0:x0 + s] = np.clip(np.round(out), 0, 255).astype(np.uint8)
    return frame


def draw_tracks(frame: np.ndarray, tracks: list[Track], f: int) -> np.ndarray:
    """A copy of the frame with every track's box at frame f (for contact sheets and the log)."""
    out = frame.copy()
    for t in tracks:
        if t.start <= f < t.end:
            x, y, w, h = (int(v) for v in t.boxes[f - t.start])
            cv2.rectangle(out, (x, y), (x + w, y + h), (0, 255, 0), 2)
            cv2.putText(out, str(t.id), (x, max(0, y - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
    return out

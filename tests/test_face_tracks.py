"""Faces per track: detections become steady tracks, each gets a square window that stays inside
the frame, and the restored window goes back only where the restorer changed something."""

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "runners" / "keep"))
import tracks as T  # noqa: E402


def _dets(path, every=2, size=(40, 40)):
    """{frame: one box} for a face moving along `path` = [(frame, x, y), ...] linearly."""
    out = {}
    frames = [p[0] for p in path]
    xs = np.interp(range(frames[0], frames[-1] + 1), frames, [p[1] for p in path])
    ys = np.interp(range(frames[0], frames[-1] + 1), frames, [p[2] for p in path])
    for i, (x, y) in enumerate(zip(xs, ys), start=frames[0]):
        if (i - frames[0]) % every == 0:
            out[i] = np.array([[x, y, *size]], np.float32)
    return out


def test_one_moving_face_is_one_track_with_a_box_on_every_frame():
    dets = _dets([(0, 10, 10), (40, 90, 30)])
    (t,) = T.build_tracks(dets, 41, min_frames=6)
    assert (t.start, t.end) == (0, 41) and len(t.boxes) == 41
    assert t.hits == 21
    assert abs(t.boxes[20, 0] - 50) < 2, "the frame between detections is interpolated"


def test_a_gap_shorter_than_max_gap_keeps_the_track_whole():
    dets = _dets([(0, 10, 10), (20, 10, 10)])
    dets.update(_dets([(30, 12, 10), (50, 12, 10)]))      # the detector blinked for 10 frames
    assert len(T.build_tracks(dets, 51, max_gap=12)) == 1
    assert len(T.build_tracks(dets, 51, max_gap=4)) == 2


def test_two_faces_apart_are_two_tracks_biggest_first():
    dets = _dets([(0, 10, 10), (30, 10, 10)], size=(30, 30))
    small = dets
    big = _dets([(0, 300, 100), (30, 300, 100)], size=(60, 60))
    merged = {f: np.vstack([small.get(f, np.zeros((0, 4))), big.get(f, np.zeros((0, 4)))]).astype(np.float32)
              for f in range(31)}
    ts = T.build_tracks(merged, 31)
    assert [round(t.height) for t in ts] == [60, 30]
    assert [t.id for t in ts] == [0, 1]


def test_short_flickers_are_dropped():
    assert T.build_tracks(_dets([(0, 10, 10), (3, 10, 10)], every=1), 4, min_frames=6) == []


def test_smoothing_takes_the_jitter_out_but_follows_the_move():
    boxes = np.array([[10 + (i % 2) * 6, 10, 40, 40] for i in range(30)], np.float32)   # 6 px jitter
    s = T.smooth_boxes(boxes, sigma=4)
    assert np.ptp(s[5:25, 0]) < 1.0
    moving = np.array([[i * 2.0, 10, 40, 40] for i in range(30)], np.float32)
    s = T.smooth_boxes(moving, sigma=4)
    assert abs(s[15, 0] - 30) < 0.5, "a steady pan is followed exactly"


def test_select_keeps_big_sustained_faces_and_counts_faces_on_screen_not_per_shot():
    def tr(i, start, n, h, hits=None):
        return T.Track(start=start, boxes=np.tile([0, 0, h, h], (n, 1)).astype(np.float32),
                       hits=n if hits is None else hits, id=i)
    tracks = [tr(0, 0, 30, 150), tr(1, 0, 30, 140), tr(2, 0, 30, 130),      # three at once
              tr(3, 40, 30, 120),                                          # later: a fourth, alone
              tr(4, 0, 30, 50),                                            # too small
              tr(5, 0, 30, 140, hits=3)]                                   # barely seen
    kept, why = T.select_tracks(tracks, frame_h=1080, min_face_frac=0.08, max_tracks=2)
    assert [t.id for t in kept] == [0, 1, 3]
    assert any("already 2 faces" in w for w in why)
    assert any("4.6% of frame height" in w for w in why)
    assert any("track 5" in w and "probably not a face" in w for w in why)


def test_windows_are_square_fixed_size_and_inside_the_frame():
    boxes = np.array([[i * 10.0, 5, 100, 120] for i in range(100)], np.float32)   # walks off the right edge
    t = T.Track(start=0, boxes=boxes)
    win = T.crop_windows(t, 1920, 1080, scale=2.2)
    assert len(set(win[:, 2])) == 1, "one side for the whole track"
    side = int(win[0, 2])
    assert side % 2 == 0 and 250 <= side <= 280
    assert win[:, 0].min() >= 0 and (win[:, 0] + side).max() <= 1920
    assert win[:, 1].min() >= 0 and (win[:, 1] + side).max() <= 1080


def test_paste_leaves_untouched_pixels_exactly_and_blends_the_changed_ones():
    rng = np.random.default_rng(1)
    frame = rng.integers(0, 256, (400, 600, 3), np.uint8)
    frame = np.ascontiguousarray(frame)
    window = np.array([100, 50, 300])
    restored = T.cut(frame, window)                       # the restorer "did nothing" ...
    restored = restored.copy()
    restored[200:312, 200:312] = 255                      # ... except a bright patch in the middle
    before = frame.copy()
    out = T.paste(frame.copy(), restored, window, blend=0.8)
    changed = np.any(out != before, axis=2)
    assert not changed[:50].any() and not changed[:, :100].any(), "outside the window nothing moves"
    assert not changed[55:70, 105:120].any(), "inside the window but away from the change: untouched"
    centre = out[50 + 150, 100 + 150]
    assert (centre.astype(int) - before[200, 250].astype(int)).min() > 0, "the patch got brighter"
    assert centre.max() < 255, "but only by the blend, not all the way"


def test_yunet_model_ships_with_the_repo():
    assert T.YUNET.exists()

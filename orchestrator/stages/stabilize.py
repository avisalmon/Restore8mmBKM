"""
stabilize.py — B3 stabilization (gate-weave / jitter removal), per shot.

8mm frames wobble because the film never sits perfectly still in the projector
gate ("gate weave"), on top of ordinary handheld shake. FFmpeg's vid.stab fixes
both in two passes:

  pass 1 (vidstabdetect)    analyze inter-frame motion -> a transforms file.
  pass 2 (vidstabtransform) smooth that motion and warp each frame to match.

Smoothing is a +/- frame window. We keep it SMALL ("local" stabilization) so the
filter follows the camera's intended pan/tilt and only cancels the jitter on top
of it — a large window fights the pan and needs a big corrective crop (a zoom
effect). With small smoothing the corrections are tiny, so `optzoom=0` (no zoom,
true framing) is the default; bump it to 1 only if edge fills ever show.

Run as a file->file FFmpeg job (no Python frame loop), so it fits the in-proc
classical model. The transforms file is written with a RELATIVE name inside the
shot dir (via cwd) to dodge Windows drive-letter ':' escaping in filter graphs.
"""

from __future__ import annotations

import subprocess
from collections import deque
from pathlib import Path
from typing import Iterable, Iterator

import numpy as np

from .. import ffio

FFMPEG = "ffmpeg"
_TRF = "transforms.trf"   # relative to the shot dir (see module docstring)


# ---- border fill -----------------------------------------------------------
# With optzoom=0 the warp exposes a thin moving black strip along the edges on
# every jittery frame: the one thing a viewer sees every second (December 2026
# review, tier 1 item 1). The stabilized frames are aligned to each other, so the
# pixels under today's strip are the pixels the neighbouring frames showed there:
# fill each border pixel from the previous filled frame (forward hold), and the
# opening frames from the following ones (a short look-ahead). No model, no VRAM.

def border_masks(cwd: Path, width: int, height: int, fps: str, nframes: int,
                 transform: str, log) -> Iterator[np.ndarray]:
    """The exact border of each warped frame: the same vidstabtransform applied to a
    white frame; whatever is not white afterwards is border (True)."""
    cmd = [FFMPEG, "-v", "error", "-f", "lavfi", "-i", f"color=c=white:s={width}x{height}:r={fps}",
           "-frames:v", str(nframes), "-vf", transform, "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"]
    proc = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=log)
    n = width * height
    try:
        while True:
            buf = proc.stdout.read(n)
            if len(buf) < n:
                break
            yield np.frombuffer(buf, np.uint8).reshape(height, width) < 250
    finally:
        proc.stdout.close()
        proc.wait()


def picture_rect(path: Path, log=subprocess.DEVNULL, dark: int = 24) -> tuple[int, int, int, int]:
    """(x0, y0, x1, y1) of the picture inside the scan. 8mm is usually scanned as a 4:3
    picture inside a 16:9 frame: the columns and rows that stay near-black in every
    sampled frame are the pillars or letterbox, everything else is picture."""
    from .. import analyze
    frames = analyze.sample_frames(path, 0.5, None, None, 16, log)
    if len(frames) == 0:
        frames = analyze.sample_frames(path, 30.0, None, None, 1, log)
    bright = frames.max(axis=3).max(axis=0)          # H x W, brightest any frame got
    h, w = bright.shape
    cols = np.where(bright.max(axis=0) > dark)[0]
    rows = np.where(bright.max(axis=1) > dark)[0]
    if len(cols) == 0 or len(rows) == 0:
        return 0, 0, w, h
    return int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1


def edge_band(shape: tuple[int, int], rect: tuple[int, int, int, int], margin: int = 32) -> np.ndarray | None:
    """Where the picture's own edge can wobble against a pillar or letterbox: a band
    of `margin` px either side of each picture edge that is not the frame edge.
    None when the picture fills the frame (the warp mask alone is enough then)."""
    h, w = shape
    x0, y0, x1, y1 = rect
    band = np.zeros((h, w), bool)
    if x0 > 0:
        band[:, max(0, x0 - margin):x0 + margin] = True
    if x1 < w:
        band[:, x1 - margin:min(w, x1 + margin)] = True
    if y0 > 0:
        band[max(0, y0 - margin):y0 + margin, :] = True
    if y1 < h:
        band[y1 - margin:min(h, y1 + margin), :] = True
    return band if band.any() else None


def fill_borders(frames: Iterable[np.ndarray], masks: Iterable[np.ndarray],
                 lookahead: int = 24, band: np.ndarray | None = None,
                 dark: int = 12) -> Iterator[np.ndarray]:
    """Replace border pixels with what the neighbouring frames showed there.

    Forward: a border pixel takes the previous filled frame's value. The first
    frames, which have no past, are completed backwards from the next frames once
    `lookahead` frames are in hand. A pixel no neighbour ever covered stays black.
    `band`: also treat near-black pixels (below `dark`) inside this band as border,
    which is how the picture's edge wobbling against a scan pillar gets steadied."""
    buffer: deque[tuple[np.ndarray, np.ndarray]] = deque()   # (filled frame, still-unfilled mask)
    prev: np.ndarray | None = None
    prev_open: np.ndarray | None = None
    started = False
    for frame, mask in zip(frames, masks):
        if band is not None:
            mask = mask | (band & (frame.max(axis=2) < dark))
        filled = frame.copy()
        if prev is not None:
            filled[mask] = prev[mask]
            still_open = mask & prev_open
        else:
            still_open = mask.copy()
        prev, prev_open = filled, still_open
        if not started:
            buffer.append((filled, still_open))
            if len(buffer) >= lookahead:
                started = True
                yield from _flush_backwards(buffer)
            continue
        yield filled
    if not started:
        yield from _flush_backwards(buffer)


def _flush_backwards(buffer: deque) -> Iterator[np.ndarray]:
    items = list(buffer)
    buffer.clear()
    for i in range(len(items) - 2, -1, -1):
        frame, open_mask = items[i]
        nxt, nxt_open = items[i + 1]
        take = open_mask & ~nxt_open
        frame[take] = nxt[take]
        items[i] = (frame, open_mask & nxt_open)
    for frame, _ in items:
        yield frame


def run(src: str | Path, dst: str | Path, params: dict | None = None,
        log_path: str | Path | None = None) -> Path:
    params = params or {}
    # LOCAL stabilization: a small smoothing window makes vid.stab FOLLOW the
    # camera's real movement (pans/tilts) and only cancel the high-frequency
    # gate-weave/jitter riding on top of it. A large window tries to lock the
    # whole scene static, fights the pan, and needs a big corrective crop (the
    # "zoom" effect). So keep smoothing small.
    smoothing = int(params.get("smoothing", 5))     # frames each side; small = follow camera
    shakiness = int(params.get("shakiness", 5))     # 1..10, detect sensitivity
    accuracy = int(params.get("accuracy", 15))      # 1..15, detect accuracy
    # optzoom: 0 = no zoom (true framing; tiny edge fills possible on big jitter),
    #          1 = smallest static zoom that avoids any border.
    optzoom = int(params.get("optzoom", 0))
    # fill: "hold" (default) fills the exposed border strips from neighbouring
    #       frames; "none" leaves them black (the look before December 2026).
    fill = str(params.get("fill", "hold"))
    if fill not in ("hold", "none"):
        raise ValueError(f"stabilize: unknown fill {fill!r} (hold or none)")

    if smoothing <= 0:
        return ffio.copy_lossless(src, dst, log_path)

    src = Path(src).resolve()
    dst = Path(dst).resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    cwd = dst.parent  # transforms.trf lives here; keeps filter paths relative

    log = open(log_path, "wb") if log_path else subprocess.DEVNULL
    try:
        # pass 1 — detect (no output file; analysis only)
        detect = (f"vidstabdetect=shakiness={shakiness}:accuracy={accuracy}"
                  f":result={_TRF}")
        rc = subprocess.run(
            [FFMPEG, "-y", "-v", "error", "-i", str(src),
             "-vf", detect, "-f", "null", "-"],
            cwd=str(cwd), stdout=subprocess.DEVNULL, stderr=log,
        ).returncode
        if rc != 0:
            raise RuntimeError(f"vidstabdetect failed (rc={rc}); see {log_path}")

        # pass 2 — transform + smooth, write lossless FFV1
        transform = (f"vidstabtransform=input={_TRF}:smoothing={smoothing}"
                     f":optzoom={optzoom}:crop=black:interpol=linear")
        rc = subprocess.run(
            [FFMPEG, "-y", "-v", "error", "-i", str(src),
             "-vf", transform, "-c:v", "ffv1", "-level", "3", "-g", "1",
             str(dst)],
            cwd=str(cwd), stdout=subprocess.DEVNULL, stderr=log,
        ).returncode
        if rc != 0:
            raise RuntimeError(f"vidstabtransform failed (rc={rc}); see {log_path}")

        # pass 3 — fill the exposed borders from neighbouring frames
        if fill == "hold" and optzoom == 0:
            info = ffio.probe(dst)
            masks = border_masks(cwd, info.width, info.height, info.fps_str, info.nframes,
                                 transform, log)
            band = edge_band((info.height, info.width), picture_rect(dst, log))
            tmp = dst.with_name(dst.stem + ".filled.mkv")
            ffio.write_frames(fill_borders(ffio.read_frames(dst), masks, band=band), tmp,
                              fps=info.fps_str, log_path=None)
            tmp.replace(dst)
    finally:
        if log not in (subprocess.DEVNULL, None):
            log.close()

    return dst

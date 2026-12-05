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
true framing) is the default.

  pass 3 (edges="still")    the warp leaves the picture's edges wobbling: a thin
                            black strip that comes and goes at the frame edge,
                            or, on the usual 4:3-inside-16:9 scan, the picture's
                            own edge jittering against the black pillars. The
                            cure is the colourist's: crop each shot to the region
                            EVERY frame covers (a few pixels), then pad back to
                            the original size. No invented pixels, no seams.
                            (A neighbour-frame fill was tried first and left a
                            frozen strip whenever the correction held an offset
                            for a while: December 2026 review, tier 1 item 1.)

Run as file->file FFmpeg jobs (no Python frame loop except the cheap edge scan),
so it fits the in-proc classical model. The transforms file is written with a
RELATIVE name inside the shot dir (via cwd) to dodge Windows drive-letter ':'
escaping in filter graphs.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

from .. import ffio

FFMPEG = "ffmpeg"
_TRF = "transforms.trf"   # relative to the shot dir (see module docstring)


def picture_rect(frames: np.ndarray, dark: int = 24) -> tuple[int, int, int, int]:
    """(x0, y0, x1, y1) of the picture inside the scan, from a few source frames: the
    columns and rows that never get brighter than `dark` in any of them are pillars
    or letterbox (8mm is usually scanned as 4:3 inside 16:9); the rest is picture."""
    if len(frames) == 0:
        return 0, 0, 0, 0
    bright = frames.max(axis=3).max(axis=0)          # H x W, brightest any frame got
    h, w = bright.shape
    cols = np.where(bright.max(axis=0) > dark)[0]
    rows = np.where(bright.max(axis=1) > dark)[0]
    if len(cols) == 0 or len(rows) == 0:
        return 0, 0, w, h
    return int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1


def inscribed_borders(lit: np.ndarray) -> tuple[int, int, int, int]:
    """(left, top, right, bottom) border widths of the largest axis-aligned rectangle
    with no unlit pixel, grown inwards from the frame edge one line at a time, always
    shrinking the side whose edge line has the most unlit pixels. Handles the wedges
    a small rotation leaves in the corners, which a plain first-lit-pixel scan does not."""
    h, w = lit.shape
    x0, y0, x1, y1 = 0, 0, w, h
    for _ in range(h + w):
        counts = (int((~lit[y0:y1, x0]).sum()), int((~lit[y0, x0:x1]).sum()),
                  int((~lit[y0:y1, x1 - 1]).sum()), int((~lit[y1 - 1, x0:x1]).sum()))
        if max(counts) == 0 or x1 - x0 <= 2 or y1 - y0 <= 2:
            break
        side = counts.index(max(counts))
        if side == 0:
            x0 += 1
        elif side == 1:
            y0 += 1
        elif side == 2:
            x1 -= 1
        else:
            y1 -= 1
    return x0, y0, w - x1, h - y1


def warp_borders(cwd: Path, width: int, height: int, fps: str, nframes: int,
                 transform: str, log) -> np.ndarray:
    """Per frame, how many pixels the warp exposed on the (left, top, right, bottom):
    the same vidstabtransform applied to a white frame; the dark part is the border.
    This is exactly how far the picture moved, free of any guess about the content."""
    cmd = [FFMPEG, "-v", "error", "-f", "lavfi", "-i", f"color=c=white:s={width}x{height}:r={fps}",
           "-frames:v", str(nframes), "-vf", transform, "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"]
    proc = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=log)
    n = width * height
    out = []
    try:
        while True:
            buf = proc.stdout.read(n)
            if len(buf) < n:
                break
            lit = np.frombuffer(buf, np.uint8).reshape(height, width) >= 250
            out.append(inscribed_borders(lit))
    finally:
        proc.stdout.close()
        proc.wait()
    return np.array(out, dtype=int).reshape(-1, 4)


def stable_rect(picture: tuple[int, int, int, int], borders: np.ndarray, width: int, height: int,
                max_crop: float = 0.05, cover: float = 0.95) -> tuple[int, int, int, int]:
    """The region of the picture that stays covered on `cover` of the frames: the source
    picture rect pulled in by that percentile of the exposure on each side. The typical
    jitter is a few pixels and that is what the crop removes; a rare lurch of tens of
    pixels (vid.stab following a camera jerk) is left to show a sliver for a few
    frames rather than cost the whole shot its edges. Never more than `max_crop` of the
    width or height per side."""
    x0, y0, x1, y1 = picture
    if len(borders) == 0:
        return x0, y0, x1, y1
    l, t_, r, b = (int(np.ceil(v)) for v in np.percentile(borders, cover * 100, axis=0))
    dx, dy = int(width * max_crop), int(height * max_crop)
    x0, y0 = x0 + min(l, dx), y0 + min(t_, dy)
    x1, y1 = x1 - min(r, dx), y1 - min(b, dy)
    if x1 - x0 < 16 or y1 - y0 < 16:
        return picture
    return x0, y0, x1, y1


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
    # edges: "still" (default) crops each shot to what every frame covers and pads
    #        back, so the picture's edges stop wobbling; "wobble" leaves them.
    edges = str(params.get("edges", "still"))
    if edges not in ("still", "wobble"):
        raise ValueError(f"stabilize: unknown edges {edges!r} (still or wobble)")
    max_crop = float(params.get("max_crop", 0.05))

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

        # pass 3 — still edges: crop to what every frame covers, pad back
        if edges == "still":
            from .. import analyze
            info = ffio.probe(dst)
            picture = picture_rect(analyze.sample_frames(src, 0.5, None, None, 16, log))
            if picture == (0, 0, 0, 0):
                picture = (0, 0, info.width, info.height)
            borders = warp_borders(cwd, info.width, info.height, info.fps_str, info.nframes,
                                   transform, log)
            x0, y0, x1, y1 = stable_rect(picture, borders, info.width, info.height, max_crop,
                                         float(params.get("cover", 0.95)))
            w, h = (x1 - x0) & ~1, (y1 - y0) & ~1          # even sizes for 4:2:0 later
            if (x0, y0, w, h) != (0, 0, info.width, info.height):
                tmp = dst.with_name(dst.stem + ".still.mkv")
                vf = (f"crop={w}:{h}:{x0}:{y0},"
                      f"pad={info.width}:{info.height}:{(info.width - w) // 2}:{(info.height - h) // 2}:black")
                rc = subprocess.run(
                    [FFMPEG, "-y", "-v", "error", "-i", str(dst), "-vf", vf,
                     "-c:v", "ffv1", "-level", "3", "-g", "1", str(tmp)],
                    cwd=str(cwd), stdout=subprocess.DEVNULL, stderr=log,
                ).returncode
                if rc != 0:
                    raise RuntimeError(f"edge crop failed (rc={rc}); see {log_path}")
                tmp.replace(dst)
    finally:
        if log not in (subprocess.DEVNULL, None):
            log.close()

    return dst

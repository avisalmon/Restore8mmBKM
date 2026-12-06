"""
grain.py — film grain re-injection, per shot. Runs LAST (after interpolation).

Denoising removes the ugly original grain but can leave footage looking flat and
plastic. A little grain put back makes it read as film again. Two models:

  model "film" (default)  what real 8mm grain looks like at 1080p, built in numpy:
      * signal-dependent: strongest in the midtones, nearly absent in deep shadows
        and highlights (a bell over luma, like AV1's scaling function and the
        physics-based AbsoluteDegradation operator);
      * sized: real grain is blobs of 2-4 px at 1080p, not single pixels, so the
        noise field is low-passed (sigma scales with frame height);
      * mostly luma: chroma grain at a fraction of luma (default a third);
      * fresh every frame (never a static pattern), seeded per frame index so a
        resumed run reproduces the same grain;
      * frames are independent, so they are grained in parallel processes (param
        "workers": "auto" = cores minus two, at most 8; 1 = in-process). The
        output is identical whatever the worker count.
  model "noise"            the earlier flat model: FFmpeg `noise`, uniform over the
      whole tonal range, white in frequency. Kept for A/B and for old recipes.

Chosen by the December 2026 technology review (docs/background/tech_review_2026-12.md,
tier 1 item 2). The deciding A/B is on the TV, not on a still.
"""

from __future__ import annotations

import multiprocessing
import os
import subprocess
from collections import deque
from itertools import chain
from pathlib import Path

import cv2
import numpy as np

from .. import ffio

FFMPEG = "ffmpeg"
_REF_HEIGHT = 1080.0   # the blob size param is given at 1080p and scaled to the frame


def midtone_bell(luma: np.ndarray, low: float = 16.0, high: float = 235.0,
                 peak: float = 118.0) -> np.ndarray:
    """0..1 weight per pixel: 0 at and beyond the black/white points, 1 at `peak`.

    Two half-cosines (rising from `low` to `peak`, falling from `peak` to `high`),
    so the weight is smooth and never negative. luma is float32 0..255.
    """
    w = np.zeros_like(luma, dtype=np.float32)
    rise = (luma > low) & (luma <= peak)
    fall = (luma > peak) & (luma < high)
    w[rise] = 0.5 - 0.5 * np.cos(np.pi * (luma[rise] - low) / (peak - low))
    w[fall] = 0.5 + 0.5 * np.cos(np.pi * (luma[fall] - peak) / (high - peak))
    return w


def grain_field(shape: tuple[int, int], sigma_px: float, rng: np.random.Generator) -> np.ndarray:
    """Unit-variance grain with blob size `sigma_px`: white Gaussian noise, low-passed,
    renormalised so `strength` means the same thing whatever the blob size.

    Blobs of 1 px and more are made at half resolution and resized up (the resize is
    itself part of the low-pass), which costs a quarter of the full-resolution blur
    and looks the same at these sizes. Pixel-fine grain (sigma under 1) stays full-res."""
    h, w = shape
    if sigma_px >= 1.0 and h % 2 == 0 and w % 2 == 0:
        small = rng.standard_normal((h // 2, w // 2), dtype=np.float32)
        small = cv2.GaussianBlur(small, (0, 0), sigmaX=sigma_px / 2, sigmaY=sigma_px / 2)
        noise = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)
    else:
        noise = rng.standard_normal(shape, dtype=np.float32)
        if sigma_px > 0.3:
            noise = cv2.GaussianBlur(noise, (0, 0), sigmaX=sigma_px, sigmaY=sigma_px)
    std = float(noise.std())
    if std > 1e-6:
        noise /= std
    return noise


def add_film_grain(frame_bgr: np.ndarray, strength: float, size_px: float, chroma: float,
                   rng: np.random.Generator) -> np.ndarray:
    """One frame of film grain. strength is the luma std in 8-bit units at the midtone
    peak (7 means about +-7 levels where the grain is strongest)."""
    h, w = frame_bgr.shape[:2]
    sigma = size_px * (h / _REF_HEIGHT)
    ycc = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2YCrCb).astype(np.float32)
    weight = midtone_bell(ycc[..., 0]) * strength
    ycc[..., 0] += grain_field((h, w), sigma, rng) * weight
    if chroma > 0:
        # one shared chroma field, mirrored for the second plane: dye clouds are
        # correlated between layers anyway, and it saves a third of the work
        cf = grain_field((h, w), sigma, rng) * (weight * chroma)
        ycc[..., 1] += cf
        ycc[..., 2] -= cf[::-1, ::-1]
    return cv2.cvtColor(np.clip(ycc, 0, 255).astype(np.uint8), cv2.COLOR_YCrCb2BGR)


def _grain_task(args) -> np.ndarray:
    """One frame, in whichever process: seeded by its index, so the result does not depend
    on how many workers there are or on a resume."""
    i, frame, strength, size_px, chroma, seed = args
    rng = np.random.default_rng([seed, i])
    return add_film_grain(frame, strength, size_px, chroma, rng)


def workers_for(requested) -> int:
    """How many processes: "auto" leaves two cores to ffmpeg and caps at 8; an int is taken
    as is; 0 or 1 means in-process."""
    if requested in (None, "auto", ""):
        return max(1, min(8, (os.cpu_count() or 2) - 2))
    return max(1, int(requested))


# Frames travel to the workers through one shared-memory block of a few slots, not through
# pickles (a 1080p frame is 6 MB each way). Measured on a 20-thread laptop CPU, 261 frames of
# 1080p: 0.125 s per frame in-process, 0.053 with four workers, 0.046 with eight; one frame
# costs 0.11 s of numpy and OpenCV whatever the thread count, so eight workers in parallel are
# memory-bound, not pipe-bound. The pool starts per shot (about 1 s), which a 260-shot reel
# pays as a few minutes against hours saved.
_SLOTS: np.ndarray | None = None
_SEG = None


def _attach(name: str, shape: tuple[int, ...]) -> None:
    global _SLOTS, _SEG
    from multiprocessing import shared_memory
    cv2.setNumThreads(1)          # one core per worker; OpenCV's own threads would fight each other
    _SEG = shared_memory.SharedMemory(name=name)
    _SLOTS = np.ndarray(shape, dtype=np.uint8, buffer=_SEG.buf)


def _grain_slot(args) -> int:
    k, i, strength, size_px, chroma, seed = args
    rng = np.random.default_rng([seed, i])
    _SLOTS[k] = add_film_grain(_SLOTS[k], strength, size_px, chroma, rng)
    return k


def _run_film(src: Path, dst: Path, strength: float, size_px: float, chroma: float,
              seed: int, log_path, workers: int = 1) -> Path:
    info = ffio.probe(src)
    reader = ffio.read_frames(src)
    params = (strength, size_px, chroma, seed)

    if workers <= 1:
        frames = (_grain_task((i, f, *params)) for i, f in enumerate(reader))
        return ffio.write_frames(frames, dst, fps=info.fps_str, log_path=log_path)

    first = next(reader, None)
    if first is None:
        raise RuntimeError(f"grain: no frames in {src}")
    h, w = first.shape[:2]
    n_slots = workers * 2
    from multiprocessing import shared_memory
    seg = shared_memory.SharedMemory(create=True, size=n_slots * h * w * 3)
    slots = np.ndarray((n_slots, h, w, 3), dtype=np.uint8, buffer=seg.buf)
    ctx = multiprocessing.get_context("spawn")
    pool = ctx.Pool(workers, initializer=_attach, initargs=(seg.name, slots.shape))

    def grained():
        # at most n_slots frames in flight; a slot is reused only after its frame was written
        free, pending = deque(range(n_slots)), deque()
        for i, frame in enumerate(chain([first], reader)):
            if not free:
                k = pending.popleft().get()
                yield slots[k]
                free.append(k)
            k = free.popleft()
            slots[k] = frame
            pending.append(pool.apply_async(_grain_slot, ((k, i, *params),)))
        while pending:
            k = pending.popleft().get()
            yield slots[k]
            free.append(k)

    try:
        return ffio.write_frames(grained(), dst, fps=info.fps_str, log_path=log_path)
    finally:
        pool.close()
        pool.join()
        del slots
        seg.close()
        try:
            seg.unlink()
        except FileNotFoundError:
            pass


def _run_noise(src: Path, dst: Path, strength: int, log_path) -> Path:
    log = open(log_path, "wb") if log_path else subprocess.DEVNULL
    try:
        cmd = [FFMPEG, "-y", "-v", "error", "-i", str(src),
               "-vf", f"noise=c0s={strength}:c0f=t+u:c1s={strength//3}:c2s={strength//3}",
               "-c:v", "ffv1", "-level", "3", "-g", "1", str(dst)]
        rc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=log).returncode
        if rc != 0:
            raise RuntimeError(f"grain re-inject failed (rc={rc}); see {log_path}")
    finally:
        if log not in (subprocess.DEVNULL, None):
            log.close()
    return dst


def run(src: str | Path, dst: str | Path, params: dict | None = None,
        log_path: str | Path | None = None) -> Path:
    params = params or {}
    strength = float(params.get("strength", 0))
    model = str(params.get("model", "film"))
    if model not in ("film", "noise"):
        raise ValueError(f"grain: unknown model {model!r} (film or noise)")
    if strength <= 0:
        return ffio.copy_lossless(src, dst, log_path)
    src, dst = Path(src), Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)

    if model == "noise":
        return _run_noise(src, dst, max(1, min(100, int(strength))), log_path)
    return _run_film(src, dst,
                     strength=min(40.0, strength),
                     size_px=float(params.get("size", 1.2)),      # blob sigma in px at 1080p
                     chroma=max(0.0, float(params.get("chroma", 0.33))),
                     seed=int(params.get("seed", 8)),
                     log_path=log_path,
                     workers=workers_for(params.get("workers", "auto")))

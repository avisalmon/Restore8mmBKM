"""
metrics.py — validation harness skeleton (A8).

"Validate with metrics, not vibes." Run on a fixed corpus per build; a new build
must be within 10% of baseline or improved (regression gate).

PHASE 0 implements the dependency-light metrics (SNR, temporal/optical-flow
variance, exposure variance, bit-exact round-trip). The heavier ones
(ArcFace identity similarity, face-landmark jitter) are stubs to be filled in
Phase 2 alongside the face stage.

Usage:
  python tests/metrics.py <video.mkv>                 # single-clip metrics
  python tests/metrics.py --roundtrip <video.mkv>     # lossless A4/A5 check
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from orchestrator import ffio  # noqa: E402

TARGETS = {
    "flow_variance": ("<", 0.05),     # <5% temporal flow variance
    "landmark_jitter": ("<", 2.0),    # <2px (Phase 2)
    "identity_similarity": (">", 0.90),  # >0.90 ArcFace (Phase 2)
}


def temporal_variance(path: str | Path, max_frames: int = 300) -> float:
    """
    Mean absolute frame-to-frame luminance delta, normalized to [0,1].
    Cheap proxy for temporal stability (flicker/breathing) until optical flow
    is wired in. Lower = more stable.
    """
    prev = None
    deltas = []
    for i, f in enumerate(ffio.read_frames(path)):
        if i >= max_frames:
            break
        y = f.mean(axis=2)
        if prev is not None:
            deltas.append(np.abs(y - prev).mean() / 255.0)
        prev = y
    return float(np.mean(deltas)) if deltas else 0.0


def exposure_variance(path: str | Path, max_frames: int = 300) -> float:
    """Std-dev of per-frame mean luminance (normalized). Lower = steadier exposure."""
    means = []
    for i, f in enumerate(ffio.read_frames(path)):
        if i >= max_frames:
            break
        means.append(f.mean() / 255.0)
    return float(np.std(means)) if means else 0.0


def snr_proxy(path: str | Path, max_frames: int = 60) -> float:
    """Crude signal-to-noise proxy: mean / std of luminance across sampled frames."""
    vals = []
    for i, f in enumerate(ffio.read_frames(path)):
        if i >= max_frames:
            break
        y = f.mean(axis=2)
        vals.append(y.mean() / (y.std() + 1e-6))
    return float(np.mean(vals)) if vals else 0.0


def roundtrip_bitexact(path: str | Path) -> bool:
    """
    A4/A5 check: read frames -> write FFV1 -> read back -> compare bit-exact.
    Proves the lossless intermediate path doesn't alter pixels.
    """
    import tempfile, os
    frames = list(ffio.read_frames(path))
    if not frames:
        return False
    info = ffio.probe(path)
    tmp = Path(tempfile.gettempdir()) / "_rt_check.mkv"
    ffio.write_frames(iter(frames), tmp, fps=info.fps_str or info.fps)
    back = list(ffio.read_frames(tmp))
    os.unlink(tmp)
    if len(back) != len(frames):
        return False
    return all(np.array_equal(a, b) for a, b in zip(frames, back))


# --- Phase 2 stubs --------------------------------------------------------
def landmark_jitter(path):  # noqa: D103
    raise NotImplementedError("Phase 2: face landmark jitter")


def identity_similarity(path, reference):  # noqa: D103
    raise NotImplementedError("Phase 2: ArcFace identity similarity")


def report(path: str | Path) -> dict:
    return {
        "temporal_variance": round(temporal_variance(path), 5),
        "exposure_variance": round(exposure_variance(path), 5),
        "snr_proxy": round(snr_proxy(path), 3),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--roundtrip", action="store_true")
    args = ap.parse_args(argv)

    if args.roundtrip:
        ok = roundtrip_bitexact(args.video)
        print(f"lossless round-trip bit-exact: {'PASS' if ok else 'FAIL'}")
        return 0 if ok else 1

    r = report(args.video)
    print(f"Metrics for {args.video}:")
    for k, v in r.items():
        print(f"  {k:20s} {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

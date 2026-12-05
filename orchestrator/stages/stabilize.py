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
from pathlib import Path

from .. import ffio

FFMPEG = "ffmpeg"
_TRF = "transforms.trf"   # relative to the shot dir (see module docstring)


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
    finally:
        if log not in (subprocess.DEVNULL, None):
            log.close()

    return dst

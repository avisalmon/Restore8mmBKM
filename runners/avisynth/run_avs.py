"""
run_avs.py — B5 denoise + B6 dust/scratch removal via AviSynth+, as a subprocess.

Runner contract (file-based):
    --stage {denoise|scratch} --in PATH --out PATH [--log PATH]
    exit 0 on success.

This is the Film9 / AviSynth school of 8mm restoration, driven the lean way:
we generate a .avs script and let ffmpeg (built --enable-avisynth) read it, so
there's no Python frameserver and no VapourSynth. Plugins live in this folder
(loaded explicitly, so nothing has to be installed into Program Files):

  ffms2.dll      source any format (FFV1/MKV) into AviSynth
  mvtools2.dll   motion estimation/compensation (MAnalyse/MSuper/MDegrain)
  RgTools.dll    Clense (temporal median) etc.
  RemoveDirt.dll RestoreMotionBlocks (dust/dirt block restore)

Stages:
  scratch (B6) — Clense (temporal median kills single-frame dust) then
                 RestoreMotionBlocks copies the ORIGINAL back into motion blocks,
                 so motion stays sharp while static dust is removed. This is the
                 classic RemoveDirt approach. Dust removal runs BEFORE denoise
                 (RemoveDirt docs: "put other filters after RemoveDirt").
  denoise (B5) — MDegrain2 motion-compensated temporal denoise: the proven 8mm
                 grain remover, a quality upgrade over the FFmpeg hqdn3d stopgap.

Graceful fallback: on any error -> lossless-copy input->output, exit 0, so a bad
shot degrades to "unfiltered" instead of failing the reel.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGINS = HERE / "plugins"


def win(p: Path) -> str:
    """Absolute path with backslashes for an AviSynth string literal."""
    return str(p.resolve()).replace("/", "\\")


def avs_header(src: Path, idx: Path) -> str:
    return (
        f'LoadPlugin("{win(PLUGINS / "ffms2.dll")}")\n'
        f'LoadPlugin("{win(PLUGINS / "mvtools2.dll")}")\n'
        f'LoadPlugin("{win(PLUGINS / "RgTools.dll")}")\n'
        f'LoadPlugin("{win(PLUGINS / "RemoveDirt.dll")}")\n'
        f'LoadPlugin("{win(PLUGINS / "DeScratch.dll")}")\n'
        f'src = FFVideoSource("{win(src)}", cachefile="{win(idx)}")\n'
        f'src = src.ConvertToYV12()\n'
    )


def avs_scratch(params: dict | None = None) -> str:
    """Dust and dirt, then vertical scratches (DeScratch).

    method "spotless" (December 2026, in A/B): motion-compensated temporal
      median. The previous and next frames are warped onto the current one with
      mvtools (MCompensate), then Clense takes the per-pixel median of the three.
      A speck that exists on one frame only disappears; a moving object does not,
      because its neighbours were moved to where it is now. Where the vectors are
      bad (SAD above thsad: occlusions, cuts) MCompensate hands back the current
      frame, so the median changes nothing there. This is the Doom9 "SpotLess"
      idea, written out in its simplest form.
    method "removedirt" (default until the A/B decides): Clense + RestoreMotionBlocks
      (no motion compensation: static dust only, motion blocks copied back from the source).
    """
    p = params or {}
    method = str(p.get("method", "removedirt"))
    descratch = 'DeScratch(mindif=6, maxwidth=5, minlen=100, maxangle=3)\n'
    if method == "removedirt":
        return (
            'cln = src.Clense()\n'
            'dedust = RestoreMotionBlocks(cln, src, dist=1, dmode=2, gmthreshold=80, mthreshold=160)\n'
            'dedust.' + descratch
        )
    if method != "spotless":
        raise ValueError(f"scratch: unknown method {method!r} (spotless or removedirt)")
    thsad = int(p.get("thsad", 5000))      # vectors worse than this fall back to the current frame
    blksz = int(p.get("blksize", 16))
    return (
        'sup = src.MSuper(pel=2, sharp=2)\n'
        f'vec = sup.MAnalyse(multi=true, delta=1, blksize={blksz}, overlap={blksz // 2}, '
        'truemotion=true, search=5)\n'   # no dct=7: that needs an FFTW dll we do not ship
        f'comp = src.MCompensate(sup, vec, tr=1, thSAD={thsad}, thSAD2={thsad})\n'
        'dedust = comp.Clense().SelectEvery(3, 1)\n'
        'dedust.' + descratch
    )


# denoise strength -> MDegrain thSAD (luma). Higher removes more grain (and more
# detail). thSADC matches thSAD so CHROMA is denoised as hard as luma — critical
# when a downstream recipe boosts saturation, which otherwise amplifies the
# leftover colour grain into speckle.
THSAD = {"light": 400, "medium": 600, "aggressive": 1000, "max": 1400}


def avs_denoise(params: dict | None = None) -> str:
    # MDegrain3 motion-compensated temporal denoise (±3 frames) — stronger grain
    # removal than MDegrain2 while keeping detail via motion compensation.
    strength = str((params or {}).get("strength", "medium"))
    thsad = THSAD.get(strength, 600)
    return (
        'super = src.MSuper(pel=2, sharp=2)\n'
        'bv1 = super.MAnalyse(isb=true,  delta=1, blksize=8, overlap=4, truemotion=true)\n'
        'fv1 = super.MAnalyse(isb=false, delta=1, blksize=8, overlap=4, truemotion=true)\n'
        'bv2 = super.MAnalyse(isb=true,  delta=2, blksize=8, overlap=4, truemotion=true)\n'
        'fv2 = super.MAnalyse(isb=false, delta=2, blksize=8, overlap=4, truemotion=true)\n'
        'bv3 = super.MAnalyse(isb=true,  delta=3, blksize=8, overlap=4, truemotion=true)\n'
        'fv3 = super.MAnalyse(isb=false, delta=3, blksize=8, overlap=4, truemotion=true)\n'
        f'src.MDegrain3(super, bv1, fv1, bv2, fv2, bv3, fv3, '
        f'thSAD={thsad}, thSADC={thsad})\n'
    )


STAGE_BODY = {"scratch": avs_scratch, "denoise": avs_denoise}


def log_line(log, msg: str) -> None:
    line = f"[avs] {msg}\n"
    if log:
        log.write(line.encode()); log.flush()
    sys.stderr.write(line)


def copy_lossless(src: Path, dst: Path, log) -> int:
    rc = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-c", "copy", str(dst)],
        stdout=subprocess.DEVNULL, stderr=log or subprocess.DEVNULL,
    ).returncode
    if rc != 0:
        shutil.copyfile(src, dst)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True)
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", dest="dst", required=True)
    ap.add_argument("--log", default=None)
    args = ap.parse_args()

    src, dst = Path(args.src).resolve(), Path(args.dst).resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    log = open(args.log, "wb") if args.log else None

    if not src.exists():
        log_line(log, f"input not found: {src}")
        return 2
    body = STAGE_BODY.get(args.stage)
    if body is None:
        log_line(log, f"unknown stage '{args.stage}' -> passthrough")
        return copy_lossless(src, dst, log)

    # Recipe params arrive via the STAGE_PARAMS env var (JSON) — see dispatch_subproc.
    try:
        params = json.loads(os.environ.get("STAGE_PARAMS", "{}"))
    except (ValueError, TypeError):
        params = {}

    # A bad recipe parameter is a real error, not a passthrough: build the script first.
    try:
        script_body = body(params)
    except ValueError as e:
        log_line(log, f"bad params: {e}")
        return 2

    avs = dst.parent / f"_{args.stage}.avs"
    idx = dst.parent / f"_{args.stage}.ffindex"
    try:
        # A run killed mid-shot leaves the previous index behind; the source has since been
        # rebuilt, so FFMS2 refuses it ("index does not match") and the shot would pass through.
        if idx.exists():
            idx.unlink()
            log_line(log, "stale ffindex removed")
        avs.write_text(avs_header(src, idx) + script_body, encoding="ascii")
        log_line(log, f"{args.stage}: {src.name} -> avs -> ffv1")
        rc = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(avs),
             "-c:v", "ffv1", "-level", "3", "-g", "1", str(dst)],
            stdout=subprocess.DEVNULL, stderr=log or subprocess.DEVNULL,
        ).returncode
        if rc != 0:
            log_line(log, f"ffmpeg/avs rc={rc} -> passthrough")
            return copy_lossless(src, dst, log)
        log_line(log, f"{args.stage}: done -> {dst.name}")
        return 0
    except Exception as e:
        log_line(log, f"exception {e!r} -> passthrough")
        try:
            return copy_lossless(src, dst, log)
        except Exception:
            return 1
    finally:
        for f in (avs, idx):
            try:
                f.unlink()
            except Exception:
                pass
        if log:
            log.close()


if __name__ == "__main__":
    raise SystemExit(main())

"""
runners/_stub/run_stage.py — a stand-in for a real model runner (Phase 0).

This script EXISTS to prove the architecture: the orchestrator dispatches a
stage as a SEPARATE PROCESS that communicates only through files on disk, then
returns. In Phase 0 it just losslessly copies input -> output (pass-through),
so the manifest/resume machinery is exercised with zero model dependencies.

Real runners (runners/keep/run_keep.py, runners/vapoursynth/run_vs.py, ...)
will replace the copy with actual processing, and the orchestrator will invoke
them with THAT runner's own interpreter:

    runners/keep/env/Scripts/python.exe  runners/keep/run_keep.py  --in ... --out ...

Contract (stdin/stdout free, file-based):
    --stage NAME --in PATH --out PATH [--log PATH]
    exit 0 on success, non-zero on failure.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True)
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", dest="dst", required=True)
    ap.add_argument("--log", default=None)
    args = ap.parse_args()

    src, dst = Path(args.src), Path(args.dst)
    dst.parent.mkdir(parents=True, exist_ok=True)

    if not src.exists():
        sys.stderr.write(f"[stub:{args.stage}] input not found: {src}\n")
        return 2

    # Pass-through: bit-exact lossless copy via ffmpeg stream copy.
    log = open(args.log, "wb") if args.log else subprocess.DEVNULL
    rc = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-c", "copy", str(dst)],
        stdout=subprocess.DEVNULL, stderr=log,
    ).returncode
    if log not in (subprocess.DEVNULL, None):
        log.close()

    if rc != 0:
        sys.stderr.write(f"[stub:{args.stage}] copy failed rc={rc}\n")
        return rc
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

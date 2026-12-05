"""
doctor.py — environment preflight (A3/A4 checks).

System-level installs (NVIDIA driver, FFmpeg) are handled by the user. This
module just *verifies* they're present and capable, and reports clearly what's
missing instead of failing deep inside the pipeline.

Run standalone:   python orchestrator/doctor.py
"""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass, field

# Encoders the 3-tier encode stage hard-depends on.
REQUIRED_ENCODERS = ["ffv1", "libx264"]
# The viewing tier needs at least ONE of these (SVT-AV1 strongly preferred).
AV1_SOFTWARE = ["libsvtav1", "libaom-av1"]
# Nice-to-have (fast previews); reported but not fatal.
OPTIONAL_ENCODERS = ["av1_nvenc", "hevc_nvenc"]
MIN_DRIVER = 570  # NVENC API 13 / AV1 hw encode on Ada


@dataclass
class Report:
    ok: list[str] = field(default_factory=list)
    warn: list[str] = field(default_factory=list)
    fail: list[str] = field(default_factory=list)

    @property
    def healthy(self) -> bool:
        return not self.fail

    def render(self) -> str:
        lines = []
        for m in self.ok:
            lines.append(f"  [ OK ] {m}")
        for m in self.warn:
            lines.append(f"  [WARN] {m}")
        for m in self.fail:
            lines.append(f"  [FAIL] {m}")
        verdict = "HEALTHY" if self.healthy else "PROBLEMS FOUND"
        return "Environment check — {}\n{}".format(verdict, "\n".join(lines))


def _run(cmd: list[str]) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except FileNotFoundError:
        return 127, ""


def _list_encoders() -> str:
    rc, out = _run(["ffmpeg", "-hide_banner", "-encoders"])
    return out if rc == 0 else ""


def check(verbose: bool = True) -> Report:
    r = Report()

    # FFmpeg / ffprobe present
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool):
            r.ok.append(f"{tool} found on PATH")
        else:
            r.fail.append(f"{tool} NOT found on PATH — install FFmpeg (gyan.dev build)")

    # Encoder availability
    enc = _list_encoders()
    if enc:
        for e in REQUIRED_ENCODERS:
            (r.ok if e in enc else r.fail).append(
                f"encoder {e} {'available' if e in enc else 'MISSING (needed for 3-tier encode)'}"
            )
        # AV1 viewing tier: need one; warn if it's the non-preferred fallback.
        if "libsvtav1" in enc:
            r.ok.append("encoder libsvtav1 available (preferred AV1 viewing tier)")
        elif "libaom-av1" in enc:
            r.warn.append("libsvtav1 absent — using libaom-av1 fallback; install the "
                          "gyan.dev FULL build for SVT-AV1 + libvidstab")
        else:
            r.fail.append("no AV1 software encoder (need libsvtav1 or libaom-av1)")
        for e in OPTIONAL_ENCODERS:
            if e in enc:
                r.ok.append(f"encoder {e} available (hw previews)")
            else:
                r.warn.append(f"encoder {e} absent (fast NVENC previews disabled)")

    # NVIDIA driver version
    rc, out = _run(["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"])
    if rc != 0:
        r.warn.append("nvidia-smi not available — GPU stages/NVENC may be unusable")
    else:
        ver = out.strip().splitlines()[0].strip() if out.strip() else ""
        major = int(re.match(r"(\d+)", ver).group(1)) if re.match(r"(\d+)", ver) else 0
        if major >= MIN_DRIVER:
            r.ok.append(f"NVIDIA driver {ver} (>= {MIN_DRIVER}, AV1 hw encode unlocked)")
        else:
            r.warn.append(f"NVIDIA driver {ver} < {MIN_DRIVER} — update for NVENC AV1 (A3)")

    if verbose:
        print(r.render())
    return r


if __name__ == "__main__":
    import sys
    sys.exit(0 if check().healthy else 1)

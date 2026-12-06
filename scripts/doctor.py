#!/usr/bin/env python
"""Check that this computer (and the real thing) are ready, and say exactly what to fix. Read-only: changes nothing.

    python scripts/doctor.py           # the computer: GPU, Python, env, FFmpeg, AviSynth+, runners, disk, sleep
    python scripts/doctor.py --real    # + each GPU runner really sees the GPU, and the reels folder

Each line is OK, WARN or FAIL, and every FAIL says what to do. Exit code 0 = no FAIL.
The chat runs this at the start, after setup, and whenever something does not work. Anything diagnosed by hand
more than once belongs in here (improve-this-guide skill).
"""

import argparse
import re
import shutil
import subprocess
import importlib.metadata
import platform
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Every package the BKM needs, by its pip name. Keep in step with requirements.txt.
PACKAGES = ["numpy", "opencv-python", "scenedetect", "colour-science", "scipy", "py7zr"]
sys.path.insert(0, str(ROOT))
MIN_VRAM_GB = 8
MIN_DRIVER = 570
FREE_GB_PER_REEL = 50   # measured 2026-12-06: 24 GB of working files at the peak + 11 GB of mp4s for 16.5 minutes under --clean

results = []


def report(level, what, fix=""):
    results.append(level)
    line = f"{level:4}  {what}"
    if fix:
        line += f"\n      -> {fix}"
    print(line, flush=True)


def check_computer():
    system = platform.system()
    if system == "Windows":
        report("OK", f"Windows {platform.release()} ({platform.machine()})")
    else:
        report("WARN", f"{system}: this BKM is tested on Windows; the chat will adapt the steps")

    check_gpu()

    if sys.version_info[:2] == (3, 12):
        report("OK", f"Python {platform.python_version()}")
    else:
        report("FAIL", f"Python {platform.python_version()}: this BKM is tested on 3.12 only",
               "winget install --id Python.Python.3.12 -e, then recreate env with py -3.12 -m venv env")

    env = ROOT / "env"
    if Path(sys.prefix).resolve() == env.resolve():
        report("OK", "running inside the project's env")
    elif env.exists():
        report("WARN", "env exists but this run is outside it", r"run with .\env\Scripts\python.exe")
    else:
        report("FAIL", "no env folder yet", "python -m venv env, then env's pip install -r requirements.txt")

    for package in PACKAGES:
        try:
            report("OK", f"{package} {importlib.metadata.version(package)}")
        except importlib.metadata.PackageNotFoundError:
            report("FAIL", f"{package} is not installed in this Python", "pip install -r requirements.txt (inside env)")


def run(cmd):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return 127, ""


def check_gpu():
    rc, out = run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"])
    if rc != 0 or not out.strip():
        report("FAIL", "no NVIDIA GPU found (nvidia-smi does not answer)",
               "this BKM needs an NVIDIA card with 8 GB or more; if you have one, install its driver from nvidia.com")
        return
    name, mem, driver = [x.strip() for x in out.strip().splitlines()[0].split(",")]
    gb = int(mem) / 1024
    if gb >= MIN_VRAM_GB - 0.5:
        report("OK", f"GPU {name}, {gb:.0f} GB")
    else:
        report("FAIL", f"GPU {name} has {gb:.0f} GB; the runners need {MIN_VRAM_GB} GB",
               "this BKM is not tested on smaller cards (see docs/spec.md, Not in scope)")
    major = int(re.match(r"\d+", driver).group())
    if major >= MIN_DRIVER:
        report("OK", f"NVIDIA driver {driver}")
    else:
        report("FAIL", f"NVIDIA driver {driver} is older than {MIN_DRIVER}",
               "update it with the NVIDIA app (it may need a restart: your decision)")


def check_tools():
    from orchestrator import doctor as pre
    from orchestrator.paths import REELS
    from scripts import setup_runners as sr

    if shutil.which("git"):
        report("OK", "git")
    else:
        report("FAIL", "git not found", "winget install --id Git.Git -e")
    if not shutil.which("ffmpeg"):
        report("FAIL", "FFmpeg not found", "winget install --id Gyan.FFmpeg -e --version 9.0.2, then reopen VS Code")
    else:
        rc, conf = run(["ffmpeg", "-hide_banner", "-buildconf"])
        enc = pre._list_encoders()
        need = {"--enable-avisynth": "reads the dust/denoise scripts", "--enable-libvidstab": "stabilization"}
        bad = [f"{flag} ({why})" for flag, why in need.items() if flag not in conf]
        bad += [e for e in ("ffv1", "libx264", "libsvtav1") if e not in enc]
        if bad:
            report("FAIL", "FFmpeg lacks: " + ", ".join(bad),
                   "install the FULL build: winget install --id Gyan.FFmpeg -e --version 9.0.2")
        else:
            report("OK", "FFmpeg full build (AviSynth, vid.stab, FFV1, x264, SVT-AV1)")
    if sr.avisynth_installed():
        report("OK", "AviSynth+")
    else:
        report("FAIL", "AviSynth+ not installed", r".\env\Scripts\python.exe scripts\setup_runners.py avisynth")
    missing = sr.plugins_ok()
    if missing:
        report("FAIL", "AviSynth plugins missing: " + ", ".join(missing),
               r".\env\Scripts\python.exe scripts\setup_runners.py avisynth")
    else:
        report("OK", "AviSynth plugins (5, checksums match)")
    for name in ("upscale", "keep", "rife"):
        if not sr.runner_python(name).exists():
            level = "WARN" if name in ("upscale", "keep") else "FAIL"
            report(level, f"runner {name} not installed" + (" (only the Max recipe needs it)" if level == "WARN" else ""),
                   rf".\env\Scripts\python.exe scripts\setup_runners.py {name}")
            continue
        w = sr.weights_ok(name)
        if w:
            report("FAIL", f"runner {name}: model files missing or wrong: {', '.join(w)}",
                   rf".\env\Scripts\python.exe scripts\setup_runners.py {name}")
        else:
            report("OK", f"runner {name} (env and model files)")

    drive = REELS if REELS.exists() else REELS.anchor
    free = shutil.disk_usage(drive).free / 1e9
    if free >= FREE_GB_PER_REEL:
        report("OK", f"{free:.0f} GB free where the reels live ({REELS})")
    else:
        report("WARN", f"only {free:.0f} GB free where the reels live ({REELS}); a reel can need {FREE_GB_PER_REEL} GB",
               "free space, or move the reels to a bigger drive (my_reels/location.txt, restore-a-sample skill)")

    rc, out = run(["powercfg", "/query", "SCHEME_CURRENT", "SUB_SLEEP", "STANDBYIDLE"])
    m = re.search(r"Current AC Power Setting Index:\s*0x([0-9a-f]+)", out, re.I)
    if m is None:
        report("WARN", "could not read the sleep setting", "make sure the PC never sleeps while plugged in")
    elif int(m.group(1), 16) == 0:
        report("OK", "the PC never sleeps while plugged in")
    else:
        report("WARN", f"the PC sleeps after {int(m.group(1), 16) // 60} min when plugged in; a long run would stop",
               "powercfg /change standby-timeout-ac 0   (ask the user first; it is their PC)")


def check_real_thing():
    """The GPU runners really run on the GPU (a CPU-only torch would take days), and the reels folder is usable."""
    from orchestrator.paths import INPUTS, REELS
    from scripts import setup_runners as sr

    for name in ("upscale", "keep", "rife"):
        if not sr.runner_python(name).exists():
            continue
        why = sr.cuda_ok(name)
        if why is None:
            report("OK", f"runner {name} uses the GPU")
        else:
            report("FAIL", f"runner {name} cannot use the GPU: {why}",
                   rf"delete runners\{name}\env and run scripts\setup_runners.py {name} again")
    if not REELS.exists():
        report("FAIL", f"the reels folder {REELS} does not exist",
               "plug in the drive, or fix the path in my_reels/location.txt")
        return
    scans = [p for p in INPUTS.glob("*") if p.is_file()] if INPUTS.exists() else []
    report("OK" if scans else "WARN", f"{len(scans)} scan(s) in {INPUTS}",
           "" if scans else "copy a scanned reel there (restore-a-sample skill)")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--real", action="store_true", help="also check the real thing")
    args = parser.parse_args(argv)
    print("Doctor\n------")
    check_computer()
    check_tools()
    if args.real:
        check_real_thing()
    failed = results.count("FAIL")
    print(f"\n{failed} FAIL, {results.count('WARN')} WARN" if failed else "\nAll good.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

---
name: setup-my-computer
description: >
  Get the user's computer ready for this BKM: Python, the project's `env` virtualenv, the tools in requirements.txt,
  and anything else the domain needs. Fixes "command not found", PATH and pip trouble. Windows first; macOS/Linux
  adapted (say when a step is untested).
  TRIGGER: "set up my computer", "install", "python not found", "command not found", "pip error", or the guide's setup phase.
---

# Set up my computer

Goal: `.\env\Scripts\python.exe scripts\doctor.py` prints no FAIL. Do every step yourself; the user only approves
installers (Windows asks "Do you want to allow this app to make changes?": they click **Yes**). One sentence per step on why.

## 1. Python (3.12)

* Check: `python --version` and `py -3 --version`. **Beware** a `python` that opens the Microsoft Store or prints
  nothing: that is Windows' "App execution alias", not Python.
* Install if missing: `winget install --id Python.Python.3.12 -e --source winget --accept-package-agreements --accept-source-agreements`,
  then **open a new terminal** (PATH changes only reach new ones) or call it by full path
  (`$env:LOCALAPPDATA\Programs\Python\Python312\python.exe`).
* No winget? The user installs from python.org, ticking **"Add python.exe to PATH"** on the first screen.

## 2. The env and the tools

```powershell
python -m venv env
.\env\Scripts\python.exe -m pip install --upgrade pip
.\env\Scripts\python.exe -m pip install -r requirements.txt
```

Always `env`, never `.venv`/`venv` (CLAUDE.md rule 2).

## 3. The GPU (check first, before installing anything)

`nvidia-smi` must show an NVIDIA card with **8 GB or more** and driver **570 or newer**. The doctor checks it.
* No NVIDIA card, or under 8 GB: stop kindly. Say this BKM needs one and is not tested without it; nothing else to do.
* Old driver: the user updates it with the **NVIDIA app** (or nvidia.com). It may want a restart: that is their call.

## 4. Git and FFmpeg (the full build)

```powershell
winget install --id Git.Git -e --source winget --accept-package-agreements --accept-source-agreements
winget install --id Gyan.FFmpeg -e --version 9.0.2 --source winget --accept-package-agreements --accept-source-agreements
```

Then **close and reopen VS Code** so the new PATH reaches the terminal. FFmpeg must be the *full* build: the doctor
checks it can read AviSynth scripts, stabilize (vid.stab) and encode AV1. Another FFmpeg earlier on PATH (`where.exe
ffmpeg` shows them all) is the usual reason that check fails: see [gotchas](../../../docs/gotchas.md) #4.

## 5. AviSynth+ and the three GPU runners (one command, 20-40 minutes)

```powershell
.\env\Scripts\python.exe scripts\setup_runners.py
```

Say first: "This downloads about 10 GB: AviSynth+ (dust and grain removal) and three AI models, each in its own
folder so they never conflict. Windows will ask once to allow AviSynth+: click Yes." It is safe to run again; it skips
what is done and checks every download against a fixed checksum. Parts can run alone:
`setup_runners.py avisynth | rife | upscale | keep`. The `upscale` and `keep` runners are only for the **Max** recipe;
if time or disk is short, install `avisynth rife` now and the rest later.

When it fails, read its last line: it names the part and the reason. A checksum mismatch means an upstream file
changed: do not work around it; record it with `improve-this-guide`.

## 6. Keep the PC awake

A full reel runs for hours. `doctor.py` shows the sleep setting. If the PC sleeps when plugged in, ask the user, then
`powercfg /change standby-timeout-ac 0`.

## Check

`.\env\Scripts\python.exe scripts\doctor.py --real` -> no FAIL (each runner really uses the GPU). Record "computer ready" in `my_reels/PROGRESS.md`.

## macOS / Linux

Same steps with `python3 -m venv env` and `env/bin/python`. If the maintainer has not tested this platform, say so,
and record what you had to change with `improve-this-guide`.

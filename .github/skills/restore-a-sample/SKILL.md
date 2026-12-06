---
name: restore-a-sample
description: >
  Bring the user's scanned reel into the project and restore a short sample of it (about 30 seconds) with a recipe,
  then show it as a before/after video for them to judge. Covers copying the scan in, disk space, moving the reels to
  another drive, picking a good sample moment, and the recipe menu (Faithful, Family, Vivid, Max).
  TRIGGER: "my scan arrived", "here is my reel", "restore my film", "try it on my reel", "make a sample",
  "before and after", "show me what it does", "move to another drive", "not enough space", or phases 3-4 of the guide.
---

# Restore a sample

Never start with a whole reel: a 15-minute reel takes about 10 hours. A 30-second sample takes about 25 minutes and
shows the look. Tell them the time before starting, and that they can leave and come back. The user judges; you run everything.

## 1. Bring the scan in

* Ask where the file is (Downloads, a USB drive, a lab link). Copy it yourself into `my_reels\scans\` (create the folder the first
  time: `New-Item -ItemType Directory -Force my_reels\scans`) with a short name without spaces, e.g. `reel1.mp4`. **Copy, never move**: the scan is the original and stays untouched.
* Disk space: plan on about **50 GB free** for a 15-minute 1080p reel (measured on a 16.5-minute reel under
  `--clean`: the working folder peaked at 24 GB, the finished mp4s are 11 GB). Check with `scripts\doctor.py`. Not enough? Ask before deleting anything. To use another drive,
  write its folder in `my_reels\location.txt` (one line, e.g. `E:\8mm`), then move the `scans` folder there. Every tool
  reads the location from there (`orchestrator/paths.py`).
* Check the scan quickly with `get-a-good-scan` (resolution, frame rate, duplicates). Mention limits honestly.

## 2. Pick the sample

Ask the user for a moment they care about, or pick one yourself: **faces, movement and a bright scene** in 20-40
seconds. Find candidate times by grabbing a frame every minute and looking at them together:
`ffmpeg -i my_reels\scans\reel1.mp4 -vf "fps=1/60,scale=320:-2,tile=4x4" -frames:v 1 my_reels\overview.png`
Times are `m:ss-m:ss`.

## 3. Run it

```powershell
.\env\Scripts\python.exe -m orchestrator.pipeline reel1.mp4 --recipe family --cut 3:10-3:40
.\env\Scripts\python.exe tools\run_report.py reel1 family
.\env\Scripts\python.exe tools\before_after.py reel1.mp4 family --cut 3:10-3:40
Invoke-Item my_reels\restored\reel1\_before_after_family.mp4
```

**Family** is the default and the best known method. The menu, for when they ask for something else:

| Recipe | In plain words | Time per film minute (RTX 4060 8 GB) |
|---|---|---|
| `faithful` | gentle: how it looked when new, grain kept | a little less than Family (not measured) |
| `family` | the default: steady, clean, natural warm color, 2x smoother motion | about 40 min (measured on a full reel) |
| `vivid` | cleaner and punchier color and sharpness; less "film" | about the same as Family (not measured) |
| `max` | Family plus AI upscale and face restoration; can look waxy | about 6 hours (measured on 3 seconds): a full reel takes days; sample it on 5-10 seconds only |

Measured on an RTX 4060 Laptop (8 GB): a 30-second Family sample took 25 minutes (18 for the shots, 6 for the final
encodes), and a 16.5-minute reel of 261 shots 11 hours under `--clean` (about 40 minutes per film minute, with the
PC also doing light work part of the time); 3 seconds of Max took 18 minutes. Say the others are estimates. A faster GPU is faster.

## 4. Let them judge

Ask one question: "Watch the before/after. Is it better? Anything that bothers you: too smooth, too sharp, colors,
faces, flicker?" Their words go to `tune-a-recipe`. When they say it looks right, record the recipe in
`my_reels/PROGRESS.md` ("Phase 4: approved <recipe> on reel1 3:10-3:40") and go to `restore-full-reel`.

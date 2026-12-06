---
name: restore-full-reel
description: >
  Run the approved recipe on the whole reel (hours, usually overnight): check disk space and sleep settings first,
  start it so it survives, tell the user how long and what to leave alone, check afterwards that every stage worked,
  and hand over the final file to watch on the TV. Resumes after a crash or restart.
  TRIGGER: "restore the whole reel", "full reel", "run it all", "overnight", "start the full run", "is it done",
  "how long", "it stopped", "continue the run", or phases 5-6 of the guide.
---

# Restore the full reel

## Before starting (all checked by you)

* The recipe was approved on a sample (`restore-a-sample`). If not, do that first: hours on an unapproved look waste a
  night.
* `scripts\doctor.py` -> no FAIL. Free space about **50 GB** for a 15-minute reel (measured: 24 GB of working files at
  the peak plus 11 GB of finished mp4s for 16.5 minutes under `--clean`; the doctor warns below 50). Sleep while plugged in
  must be **never** (doctor checks it). If it is not, ask the user, then
  `powercfg /change standby-timeout-ac 0`. A laptop stays plugged in.
* Estimate time from the table in `restore-a-sample` (Family: about 40 min per film minute) and tell them, e.g. "about
  10 hours for 15 minutes of film; leave the PC on, plugged in, and do not run games or video editing on it meanwhile (the GPU is busy)".

## Start it so it survives

Long runs must not depend on this chat. Start it detached, with a log file:

```powershell
Start-Process -WindowStyle Minimized -FilePath .\env\Scripts\python.exe -ArgumentList "-m","orchestrator.pipeline","reel1.mp4","--recipe","family","--clean" -RedirectStandardOutput my_reels\run_reel1.log -RedirectStandardError my_reels\run_reel1.err
```

`--clean` deletes each shot's in-between files once the shot is done, so a long reel fits on the disk.
Check progress any time by reading the end of `my_reels\run_reel1.log` (each shot logs its stages).

## If it stopped (crash, restart, power cut)

Run **the same command** again. The run's saved record (`my_reels\work\<reel>__<recipe>\manifest.json`) remembers
every finished shot and stage, so it continues where it stopped. Never add `--reset` unless the user wants to start
over: it deletes the progress.

## When it finishes

1. `.\env\Scripts\python.exe tools\run_report.py reel1 family` -> no FAIL. A FAIL means some shots were not restored:
   `fix-a-failed-run`, then rerun the same command (only those shots redo).
2. The results are in `my_reels\restored\reel1\`:
   * `...viewing.mp4`: AV1, the best quality and smallest. Plays on modern TVs, Chrome/Edge, VLC.
   * `...sharing.mp4`: H.264, plays everywhere (an old TV, a phone). Use it if `viewing` will not play.
   * `...recipe.json`: the exact settings used.
   * `...archival.mkv`: lossless (FFV1), very large. Keep it only if they want a master copy for future
     re-encoding; otherwise offer to delete it (ask first).
3. **Graduation** (phase 6): ask them to watch it on the TV (USB stick, or cast from the PC) and tell you how it looks.
   That is the real test. Record it in `my_reels/PROGRESS.md`.
4. Offer to free the space once they are happy: `.\env\Scripts\python.exe tools\tidy.py` lists what the run left
   (the work folder of a finished reel, an archival mkv that has its mp4s beside it, experiment intermediates) with
   sizes and changes nothing; with `--yes` it deletes exactly that list. Ask first. The scan, the mp4s and the
   recipe.json always stay.

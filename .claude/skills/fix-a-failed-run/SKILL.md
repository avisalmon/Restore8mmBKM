---
name: fix-a-failed-run
description: >
  Diagnose and fix a restoration run that failed, stopped, or finished with stages that silently passed through
  (run_report FAIL): reads the per-shot logs, recognises the known failures (GPU out of memory, CPU-only torch, missing
  runner or plugin, full disk, sleep, bad scan file), fixes them, and resumes without losing finished work.
  TRIGGER: "it failed", "error", "crashed", "stopped", "out of memory", "CUDA", "run_report says FAIL", "passthrough",
  "nothing changed", "it looks the same", "disk full", "stuck".
---

# Fix a failed run

Calm first: the run's saved record keeps every finished shot. Fixing and rerunning the same command loses nothing.

## 1. Look before guessing

```powershell
.\env\Scripts\python.exe scripts\doctor.py --real
.\env\Scripts\python.exe tools\run_report.py <reel> <recipe>
Get-Content my_reels\run_<reel>.log -Tail 40
```

The per-shot logs are in `my_reels\work\<reel>__<recipe>\logs\` named `shot_NNN_<stage>.log`. The failing stage's log
says why in its last lines.

## 2. Known failures

| Symptom in the log | Cause | Fix |
|---|---|---|
| `CUDA out of memory` (upscale, faces) | another program uses the GPU, or a big frame | close games, browsers with video, video editors; rerun. Still failing: lower `TILE` in `runners/upscale/run_upscale.py` (512 -> 256) or `MAX_LENGTH` in `runners/keep/run_keep.py` |
| `CUDA not available -> passthrough` | the runner got a CPU-only torch | `doctor.py --real` confirms; delete `runners\<name>\env`, rerun `scripts\setup_runners.py <name>` (gotcha #2) |
| `ffmpeg/avs rc=` in scratch/denoise logs | AviSynth+ or a plugin missing, or FFmpeg without AviSynth | `scripts\setup_runners.py avisynth`; doctor checks FFmpeg has `--enable-avisynth` |
| `No space left on device`, or a run that died at the same place | disk full | free space (ask before deleting) or move the reels (`my_reels\location.txt`); rerun with `--clean` |
| log just stops, no error | the PC slept or restarted | sleep "never" on AC (doctor), rerun the same command |
| `needs runner(s) not installed yet` | the recipe uses a runner not installed | run the command it prints |
| ingest fails, `Invalid data` | the scan file is damaged or incomplete | `ffprobe` it; copy it again from the source |

## 3. Rerun and prove it

* **It crashed or stopped**: rerun **the same command** without `--reset`. Finished shots are kept; the rest continue.
* **It finished, but `run_report.py` shows passthrough**: those shots are recorded as done, so a plain rerun will
  not redo them. After the fix, rerun with `--reset`. On a sample that costs minutes; on a full reel it costs the
  whole night, so ask the user first.

Then `run_report.py` again -> no FAIL, and look at the result with the user. Tell them plainly what failed and what you
changed.

## 4. Something new?

Not in the table: once fixed, use `improve-this-guide` so the next user does not hit it.

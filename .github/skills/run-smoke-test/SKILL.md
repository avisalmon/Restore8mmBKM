---
name: run-smoke-test
description: >
  Prove the PC and every installed part work end to end on the tiny bundled test clip (3 seconds) before touching a
  real reel: runs the Family recipe, checks that no stage silently passed through, and shows the result. Takes about a
  minute.
  TRIGGER: "smoke test", "test the install", "does it work", "try it on the test clip", "is everything installed",
  "after setup", or phase 2 of the guide.
---

# Run the smoke test

Goal: the bundled `assets/test_clip.mp4` (320x240, 60 frames, 20 fps) goes through the **Family** recipe and comes out
restored, with every stage really working. It proves FFmpeg, AviSynth+ and the RIFE runner on this PC in minutes,
before a reel costs hours. It is a synthetic test pattern, not film: it proves the machine, not the look. It takes
under a minute on an RTX 4060.

1. Doctor first: `.\env\Scripts\python.exe scripts\doctor.py` -> no FAIL. If anything fails, go back to
   `setup-my-computer`.
2. Run (about a minute):
   ```powershell
   .\env\Scripts\python.exe -m orchestrator.pipeline assets\test_clip.mp4 --recipe family --reset
   ```
   The last lines are a manifest summary: every stage `done` for `shot_000` (the clip is one shot).
3. Check that nothing passed through silently (the runners copy a shot unchanged instead of crashing):
   ```powershell
   .\env\Scripts\python.exe tools\run_report.py test_clip family
   ```
   Must end with `OK every other stage did its work`. A FAIL line -> `fix-a-failed-run`.
4. Check the output:
   ```powershell
   ffprobe -v error -show_entries stream=codec_name,width,height,r_frame_rate,nb_frames -of compact my_reels\restored\test_clip\<newest>.viewing.mp4
   ```
   Expect **av1**, 320x240, **40/1** fps (the frame rate doubled by RIFE), about 120 frames. 20 fps in the output means
   interpolation did not run.
5. Make the before/after and open it for the user:
   ```powershell
   .\env\Scripts\python.exe tools\before_after.py assets\test_clip.mp4 family
   Invoke-Item my_reels\restored\test_clip\_before_after_family.mp4
   ```
   Ask: "Does a video open with 'Original scan' on the left and 'Restored' on the right?" The clip is tiny and the
   difference is small; this step proves the machine, not the look.
6. Record "Phase 2 done: smoke test passed <date>" in `my_reels/PROGRESS.md`.

Optional, only if they want the Max recipe later: run the same with `--recipe max`. KEEP finds no face in this clip,
so `run_report.py` says faces skipped shots: that is normal.

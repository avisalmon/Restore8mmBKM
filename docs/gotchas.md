# Gotchas: traps we actually hit, numbered

Skills point at these numbers: add new ones at the end, never renumber. Only traps that really happened go here.

1. **`python` opens the Microsoft Store, or prints nothing.** That is Windows' "App execution alias", not Python.
   Install real Python (setup-my-computer) and open a **new** terminal; or call it by full path.
2. **A GPU runner runs on the CPU, very slowly or passes everything through.** On Windows, a plain
   `pip install torch` installs the CPU-only build. `setup_runners.py` installs torch from the CUDA index; the doctor's
   `--real` check asks each runner's torch for the GPU. Fix: delete `runners/<name>/env`, run the setup again.
3. **A "restored" reel that is not.** The runners copy a shot through unchanged on any error, so a run can finish
   with stages missing. `tools/run_report.py` reads the logs and says which shots passed through (KEEP skipping
   shots with no face is normal).
4. **FFmpeg without AviSynth or vid.stab.** Many FFmpeg builds lack them; dust, denoise and stabilization then fail.
   Use the Gyan *full* build; the doctor checks `-buildconf`. With two FFmpegs installed, the first on PATH wins
   (`where.exe ffmpeg`).
5. **basicsr breaks with new torchvision** (`No module named 'torchvision.transforms.functional_tensor'`) in the
   upscale runner. `setup_runners.py upscale` patches the one import line.
6. **KEEP misses soft 8mm faces** with its default detection. The runner ships a patch
   (`runners/keep/patches/`) that makes detection confidence and minimum eye distance tunable; the setup applies it.
7. **Disk full halfway through a reel.** Measured 2026-12-05: a 16.5-minute 1080p reel under `--clean` kept one
   lossless final per shot (1 to 2 GB each, about 300 GB for 260 shots) until the final stitch, on a disk with 118 GB
   free; it would have died at about shot 110. Since that day `--clean` encodes each shot to its mp4 tiers the moment
   its chain finishes, deletes the shot's lossless files, and stitches the reel by stream copy, so the disk holds one
   shot's worth of lossless files plus the lossless master (about 5 GB per 15 minutes). A run started before the fix
   is folded on its next start. Measured on the full run (2026-12-06): the working folder peaked at 24 GB (36 GB for
   a moment at the start, while the previous run's leftovers were folded) and the finished mp4s took 11 GB, so the
   doctor now warns under 50 GB free.
8. **A runner script edited while a reel runs changes the reel.** The orchestrator starts each runner
   (`runners/*/run_*.py`) as a fresh process per shot, so it reads whatever is on disk at that moment; the
   in-process stages do not. One edit to the dust runner's default mid-run would have re-dusted 230 shots with an
   untested method. Rule: recipes name every mode explicitly, new code paths are never the implicit default until
   their A/B is done, and nobody edits `runners/` while a reel is running.
9. **Changing what goes into the recipe signature retires every old run's fast resume.** The `--clean` short-circuit
   compares a signature of the whole recipe; adding gates to it in December 2026 meant the 31 shots of a running
   reel were recomputed (about 80 minutes). Mode keys are now kept out of the hashes (`MODE_KEYS`), so spelling
   a default out in a recipe no longer invalidates anything; a signature formula change still does.
10. **A reel stitched from per-shot mp4s can come out short.** Each per-shot segment inherits its frame rate from an
    FFV1/MKV whose timestamps are rounded to milliseconds, so ffmpeg writes a slightly different rate and time base
    for every shot (27 different clocks over 261 shots). The concat demuxer with stream copy does not rescale
    between them: the first full reel from this repo had every frame (35555) but played in 930 s instead of 988 s,
    6 percent fast. Since 2026-12-06 every mp4 is written on one 90 kHz clock (`encode.TIMESCALE`) and the stitch
    remuxes any older segment onto it first; `run_report.py` compares the output's running time with the master's.
11. **A run killed mid-shot leaves a stale FFMS2 index.** The AviSynth runner writes `_<stage>.ffindex` next to the
    shot and deletes it when done; a killed run keeps it, the shot's input is rebuilt on the next run, FFMS2 says
    "The index does not match the source file", and the stage passes the shot through (one shot of 261 lost its
    denoise this way). The runner now deletes a leftover index before it starts.

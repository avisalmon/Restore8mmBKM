# Backlog

- [ ] Walk the newcomer's road end to end on a clean Windows computer (no Python, no Git): record every snag.
- [ ] Test the GitHub Copilot path (Agent mode) end to end, not only Claude Code.
- [ ] macOS: someone with a Mac runs the journey and reports.
- [ ] **Clean-PC install.** `setup_runners.py` was verified from scratch in a fresh clone on the maintainer's PC
      (RTX 4060 Laptop 8 GB, Windows 11), but that PC already had Python 3.12, Git, FFmpeg and AviSynth+. Untested:
      the `winget` installs of Python, Git, Gyan.FFmpeg 9.0.2 and AviSynth+ 3.7.5 on a PC that has none of them.
- [ ] **FFmpeg 9.0.2 (Gyan full)** is the pinned install, but the pipeline was validated with a June 2026 nightly
      full build. Run the smoke test and a sample with 9.0.2.
- [ ] **Disk space per reel** (the "about 100 GB for 15 minutes" figure) is an estimate. Measure the peak size of
      `my_reels/work/` during a full reel with and without `--clean`.
- [ ] **Time per film minute** for Faithful and Vivid is estimated. Measured: Family (a full reel, about 9 hours for
      16.5 minutes, and a 30-second sample, 25 minutes) and Max (3 seconds, 18 minutes: about 6 hours per film minute).
- [ ] **Other GPUs**: only an 8 GB RTX 4060 Laptop is tested. A 12-16 GB card should simply be faster; a 6 GB card
      is refused by the doctor and untested.
- [ ] **Full reel run from this repo** (not only from the workshop repo it came from), end to end, then watched.

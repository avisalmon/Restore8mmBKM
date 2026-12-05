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

## From the December 2026 technology review

Full reasoning, confidence and the deciding experiment per item: [background/tech_review_2026-12.md](background/tech_review_2026-12.md).

Tier 1 (visible, cheap, high confidence):
- [ ] Fill the black stabilization borders: neighbour-frame fill (mvtools DePan), then ProPainterX for the remainder.
- [ ] Film grain instead of flat noise: midtone-weighted, 2 to 4 px, chroma at a third.
- [ ] Per-shot gates (face count and size, motion, exposure) that decide which GPU stages run.
- [ ] Faces per track: crop per face, short KEEP window, feathered paste-back, 70 to 80% blend; profile the 6 h per minute.
- [ ] SpotLess instead of RemoveDirt for dust.

Tier 2 (one experiment each):
- [ ] Grade the reel to its best frame (classical transfer, then VideoColorGrading LUT).
- [ ] BasicVSR++ via vsbasicvsrpp for shimmer-free upscale.
- [ ] The automatic judge: local metrics plus a pairwise vision-model A/B on crops, calibrated on 20 human pairs.
- [ ] TensorRT for RIFE and Real-ESRGAN inside the runners.
- [ ] FFmpeg 9.1, SVT-AV1 4.3, NVENC AV1 viewing tier, torch 2.15.

Watch: TIGER, RGFVR, AlbumVSR, DVFace (faces); DART (monochrome reels); deflicker-fusion; FlashVSR tiny.
- [ ] Grain stage speed: the film model costs about 0.16 s per 1080p frame on one CPU core (about 2 h per 16-minute
      reel at 36 fps, GPU idle meanwhile). Parallelise frames across processes or move the field generation to the GPU.
- [x] Resume overhead (done 2026-12-05, cached in the manifest): on a restart the pipeline recounted the master's frames with ffprobe (7 min for 16 minutes of
      FFV1) and reruns shot detection (6.5 min) before the first shot. Cache both in the manifest under the ingest hash.

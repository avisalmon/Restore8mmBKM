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
- [x] Still edges (done 2026-12-05 as `stabilize` edges="still"): a per-shot crop to what 95 percent of frames cover,
      padded back; on a real shot the picture edge moved on 115 of 131 frames before and on 3 after, for an 11 px crop.
      A neighbour-frame fill was tried first and left a frozen strip. Recipes keep edges="wobble" until the TV A/B.
- [ ] Border fill for the rare lurch frames (ProPainterX), only if the 5 percent slivers bother anyone.
- [x] Film grain (done 2026-12-05 as `grain` model="film"); recipes keep model="noise" until the TV A/B picks.
- [x] Per-shot gates (done 2026-12-05, `orchestrator/analyze.py`, YuNet; Max recipe gated).
- [ ] Faces per track: crop per face, short KEEP window, feathered paste-back, 70 to 80% blend; profile the 6 h per minute.
- [ ] SpotLess instead of RemoveDirt for dust: built as `scratch` method "spotless" (motion-compensated median, mvtools
      MCompensate + Clense, no new DLLs). First A/B on a 131-frame hall shot with almost no dust: RemoveDirt changed
      2 moving px per frame, SpotLess (thsad 5000) changed 1191 moving px and 25 static px per frame. Needs a shot with
      visible dust and a look at the moving areas (try thsad 1200) before it can be the default.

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

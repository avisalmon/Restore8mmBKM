# Backlog

- [ ] Walk the newcomer's road end to end on a clean Windows computer (no Python, no Git): record every snag.
- [ ] Test the GitHub Copilot path (Agent mode) end to end, not only Claude Code.
- [ ] macOS: someone with a Mac runs the journey and reports.
- [ ] **Clean-PC install.** `setup_runners.py` was verified from scratch in a fresh clone on the maintainer's PC
      (RTX 4060 Laptop 8 GB, Windows 11), but that PC already had Python 3.12, Git, FFmpeg and AviSynth+. Untested:
      the `winget` installs of Python, Git, Gyan.FFmpeg 9.0.2 and AviSynth+ 3.7.5 on a PC that has none of them.
- [ ] **FFmpeg 9.0.2 (Gyan full)** is the pinned install, but the pipeline was validated with a June 2026 nightly
      full build. Run the smoke test and a sample with 9.0.2.
- [x] **Disk space per reel** under `--clean`, measured 2026-12-06 on a 16.5-minute 1080p reel (sampled every 5
      minutes): the working folder peaked at 24 GB (36 GB for a moment at the start while the previous run's leftovers
      were folded), the finished viewing and sharing mp4s took 11 GB. The docs and the doctor now say 50 GB.
      Still open: the peak **without** `--clean` (expected to be hundreds of GB; never run it on a long reel).
- [ ] **Time per film minute** for Faithful and Vivid is estimated. Measured: Family (a full reel of 261 shots, 11 hours
      for 16.5 minutes, about 40 minutes per film minute, with light other work on the PC part of the time; a 30-second
      sample, 25 minutes) and Max (3 seconds, 18 minutes: about 6 hours per film minute).
- [ ] **Other GPUs**: only an 8 GB RTX 4060 Laptop is tested. A 12-16 GB card should simply be faster; a 6 GB card
      is refused by the doctor and untested.
- [x] **Full reel run from this repo**, end to end (2026-12-06, run #4 of the family reel). It found two bugs the
      sample could not: the stitch of per-shot segments lost 57 seconds of running time (gotcha 10), and one shot's
      denoise passed through on a stale FFMS2 index from a killed run (gotcha 11). Both fixed; the reel is re-stitched
      and the shot redone. **Watched by the maintainer at the PC on 2026-12-18: good to go.** The A/B decisions are recorded per item below.

- [ ] **Share on YouTube** (built 2026-12-06, `tools/youtube_upload.py` + `share-on-youtube`): the user's own
      channel, private by default, resumable, one-time sign-in that works from a remote phone, a pointer file per
      upload. **Not yet run against YouTube**: it needs the maintainer's one-time OAuth client (console steps in the
      skill). Open: whether Google still forces uploads from an unverified API project to private (its docs say
      both, [reference](https://developers.google.com/youtube/v3/docs/videos/insert) against the
      [overview](https://developers.google.com/youtube/v3/docs/videos)); private is enough for a remote A/B.
- [x] **A tidy command** (2026-12-06, `tools/tidy.py`): lists what a finished run left (work folders whose reel has
      its outputs, archival mkvs with their mp4s beside them, experiment intermediates, empty logs) with sizes;
      deletes only with `--yes`; never touches scans, mp4s, recipes or a run still going. 44 GB were cleared by
      hand before it existed (15 GB of segments per finished reel, a 10 GB archival mkv per sample).

## From the December 2026 technology review

Full reasoning, confidence and the deciding experiment per item: [background/tech_review_2026-12.md](background/tech_review_2026-12.md).

Tier 1 (visible, cheap, high confidence):
- [x] Still edges (done 2026-12-05 as `stabilize` edges="still"): a per-shot crop to what 95 percent of frames cover,
      padded back; on a real shot the picture edge moved on 115 of 131 frames before and on 3 after, for an 11 px crop.
      A neighbour-frame fill was tried first and left a frozen strip. **Decided 2026-12-18: still.** Every recipe now has edges="still".
- [ ] Border fill for the rare lurch frames (ProPainterX), only if the 5 percent slivers bother anyone.
- [x] Film grain (done 2026-12-05 as `grain` model="film"). **Decided 2026-12-18:** on the six-way grid at 1:1 the
      maintainer picked A, the flat noise model at strength 7, so recipes keep model="noise"; the film model stays
      behind the switch for reels where the flat one reads as video noise.
      Variant F (film 5, blob 1.0, finer) added 2026-12-06 after the judge found B's grain coarse on an old face;
      the chat judge, blind, took F over B on wax, texture and overall (`my_reels/judge/grain_F_vs_B`).
- [x] Per-shot gates (done 2026-12-05, `orchestrator/analyze.py`, YuNet; Max recipe gated).
- [x] Faces per track: built 2026-12-05 as `faces` mode="tracks" (`runners/keep/tracks.py`: YuNet tracks, a steady
      512 px window per face, KEEP per track with a short window, paste-back blended only where KEEP changed pixels,
      `blend` 0.75). On the sample's table shot the tracker found 16 face tracks and keeps up to 6 at a time. The
      runner logs a time per phase (decode, detect, each track, paste, encode) so the 6 h per minute gets explained.
      **A/B on the GPU (2026-12-06, the 131-frame table shot, 16 tracks found, 12 restored):** the old mode restored
      one face per frame (the biggest) and left the other four untouched; the track mode restored all five, visibly
      (glasses, eyes, mouths), per-face crops in `my_reels/experiments/faces/compare_frame*.png` and a side-by-side
      clip. Cost: 658 s against 284 s for the shot (2.3x; KEEP costs about 1.3 s per face frame whatever the window,
      so the time is the number of face tracks, 12 here). Whole-picture numbers are unchanged (faces are small).
      The open question is the maintainer's on the TV: the restored faces are sharper and still look like the same
      people at 75 percent blend, but the risk of "a different person" is exactly what a person must judge.
      **Decided 2026-12-18: tracks** (the maintainer: the people stay themselves); `max.json` now has mode="tracks".
- [x] SpotLess instead of RemoveDirt for dust: built as `scratch` method "spotless" (motion-compensated median, mvtools
      MCompensate + Clense, no new DLLs). A dust census of every scan on this PC (specks that exist on one frame only,
      counted where nothing moves) found no dusty reel: the family reel has about 2 specks per frame at 480p, the two
      older scans are grainy, not dusty. So the A/B runs on **synthetic dust** (25 known specks per frame on the hall
      shot, `my_reels/experiments/dust3`): removed fraction and damage outside the specks, still vs moving areas.
      **Result (2026-12-06, 131 frames, 49 percent of the picture moving):** RemoveDirt removed 21 percent of the
      speck energy, SpotLess (thsad 5000) 96 percent and SpotLess (thsad 1200) 81 percent. Change to clean pixels,
      mean gray levels: still areas 0.73 for all three; moving areas 1.45 (RemoveDirt) against 1.85 and 1.82
      (SpotLess). Time: 3 s against 14 s for the shot. So SpotLess takes out four to five times more dust for about a
      quarter more change where things move, on synthetic round specks; real dust may behave differently, and this
      reel has almost none. Recommendation: `spotless` at thsad 5000 for a reel that is visibly dusty, `removedirt`
      stays the default for clean scans like this one. **Decided 2026-12-18: removedirt stays the default.**

Tier 2 (one experiment each):
- [ ] Grade the reel to its best frame. First step built 2026-12-05: `color` `"reference": "reel"`, a reel-level
      white-balance prior (the median of every shot's own gray-world gains, measured on the master once, cached in
      the manifest) that each shot's gains are pulled toward (`reference_strength` 0.6). Measured on the family reel:
      the per-shot gains already agree to about 1 percent (B/G/R std 0.012/0.009/0.013), so on THIS reel the prior
      changes little; the 17-unit red-green range between finished shots is mostly real scene content (a pink dress,
      a brown hall), which a prior must not flatten. Worth having for reels with lawns and dresses; not a default.
      Still open: a reference FRAME the user picks ("grade to this one"), and a learned LUT on top.
- [ ] BasicVSR++ via vsbasicvsrpp for shimmer-free upscale.
- [ ] The judge: built 2026-12-05 as `tools/judge.py` (`metrics`: flicker, sharpness, halo, grain, shimmer,
      consecutive-frame SSIM, saturation; `pair`: contact sheets with the sides shuffled plus six forced-choice
      questions; `answer`: the verdict, translated back to the named clips, with a reason each; `calibrate`:
      agreement with a person's answers). **The judge is the AI in the chat** (decided 2026-12-06): every user of
      this guide already has one beside them that can look at pictures, so there is no API key and no SDK; the first
      version called a vision model through a key and was replaced the same day. On the grain A/B the numbers
      separate the variants (sharpness 263 -> 312, shimmer 0.117 -> 0.075). **First two verdicts (2026-12-06, the chat
      as judge, sides blind):** grain, film 7 / 1.2 over no grain on wax, texture and overall (halo, shimmer, flicker:
      same; caution: at 2x the grain on an old face reads as noise, a touch finer may please more); faces, tracks over
      whole on wax and overall (every face restored, the people still themselves; the rest: same). **Calibration started 2026-12-18**
      (`my_reels/judge/calibration.json`, one pair so far): the maintainer took the finer film grain (F) over the
      coarser (B) on all six questions; the chat agreed on wax, texture and overall and had said "same" on halo,
      shimmer and flicker. A tie from the judge where a person has a preference counts as a miss. Still to do: about
      19 more pairs before any question is trusted or dropped, then the tuning loop over a grid.
- [ ] TensorRT for RIFE and Real-ESRGAN inside the runners.
- [ ] FFmpeg 9.1, SVT-AV1 4.3, NVENC AV1 viewing tier, torch 2.15.

Watch: TIGER, RGFVR, AlbumVSR, DVFace (faces); DART (monochrome reels); deflicker-fusion; FlashVSR tiny.
- [x] Grain stage speed (2026-12-06): frames are grained in parallel processes (`workers`: auto = cores minus two,
      at most 8; the output is identical whatever the count, a test checks). Measured on a 261-frame 1080p shot:
      0.125 s per frame in-process, 0.053 with four workers, 0.046 with eight (frames in shared memory, not
      pickles), about 2.7x. The writer (0.012) and the decoder (0.008) are not the limit: one frame costs 0.11 s of
      numpy and OpenCV whatever the thread count, and eight at once are memory-bound. A 16-minute reel: about
      27 minutes of grain instead of 74. Still open: the field on the GPU (the only way past this on a laptop).
- [x] Resume overhead (done 2026-12-05, cached in the manifest): on a restart the pipeline recounted the master's frames with ffprobe (7 min for 16 minutes of
      FFV1) and reruns shot detection (6.5 min) before the first shot. Cache both in the manifest under the ingest hash.

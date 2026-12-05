# Technology review, December 2026: from "really good" to "not less than amazing"

**Question asked:** the pipeline (built June-July 2026, [research.md](research.md)) works well. Half a year later, what has
appeared that would make the result dramatically better on the same hardware (RTX 4060 Laptop, 8 GB, Windows)?

**Method:** five parallel research passes on 2026-12-05, each verified against primary sources (GitHub, arXiv, release
notes, forums), each with its own report in [review_2026-12/](review_2026-12/): [video restoration and super-resolution](review_2026-12/sr.md),
[faces](review_2026-12/faces.md), [light, color and grain](review_2026-12/photometric.md), [dust, interpolation and
stabilization](review_2026-12/motion.md), [platform and an automatic judge](review_2026-12/platform.md). Everything
below is measured against one rule learned the hard way in July ([story.md](story.md), the `family_v3` lesson): a
clean still frame oversells AI; the test is the moving reel, with grain and AV1 on top, watched on a TV.

## The short answer

1. **No 2026 model replaces the pipeline.** Every faster or better video restoration model of 2026 (SeedVR2 updates,
   FlashVSR+, SwiftVR, FastVR, RelayVSR, OmniVR, the Wan-based face models) is a 1.3B to 22B diffusion model built for
   12 to 80 GB. The two that can be squeezed into 8 GB have peer-reviewed evidence of inter-frame jitter and user
   evidence of rewriting faces. The June verdict stands, now with more evidence: on this card, faithful beats generative.
2. **The visible gains are elsewhere**, and most are cheap: the black moving borders that stabilization leaves on
   every frame, grain that looks like film instead of noise, dust removal that stops eating moving objects, faces
   restored per person instead of "the biggest face only", and running the expensive stages only on the shots that
   need them. None of these needs a new model. Together they are the difference between "clean" and "looks shot
   yesterday".
3. **The one new capability worth building is a judge**: a vision model that compares two versions of a shot the way
   a person does (waxy skin, halos, shimmer, flicker) and lets the assistant tune a recipe overnight instead of asking
   the user after every change. The evidence says this works for pairwise choices on magnified crops and fails for
   absolute scores, so it is built that way, calibrated against 20 of the user's own judgments first.
4. **Faces are the one place where "amazing" is gated by hardware.** The 2026 face models (TIGER, RGFVR, AlbumVSR,
   DVFace) report large identity gains over KEEP, and two of them take a real photo of the person. None has been shown
   to run in 8 GB, two have no weights yet, and all were tested on talking heads, not 8mm. On this card the honest
   move is to fix the KEEP pipeline (per-face tracks, blend) and re-test when weights land. With a 16 to 24 GB card,
   or a rented cloud GPU for the face stage on chosen shots only, the picture changes.

## What to do, in order of return per hour

Each item names the stage, the change, the confidence that a viewer sees the difference on 1980s family film, and the
one experiment that decides it. "Confidence" is the researcher's honest estimate, not a measurement.

### Tier 1: visible, cheap, high confidence (do these)

| # | Stage | Change | Confidence | The deciding experiment |
|---|---|---|---|---|
| 1 | stabilize | **Fill the black borders.** First from motion-compensated neighbour frames (mvtools 2.7.48+ DePan marks and fills them; zero VRAM), then ProPainterX at 960x540 with native-resolution compositing for what neighbours never saw. | high that it is the most visible gain available; medium-high for neighbour fill, medium for the learned remainder | one 10 s shot: fraction of border pixels the neighbour fill covers, then ProPainterX time on the rest, seams checked at normal speed |
| 2 | grain | **Film grain instead of flat noise.** Intensity-dependent (peak in midtones, none in deep shadows and highlights), 2 to 4 px blobs at 1080p, chroma at a third of luma. Classical, CPU, one evening. AV1 film-grain synthesis stays off (wrong grain size, player-dependent, no size benefit here). | medium-high (about 70%) | one shot, four versions (noise 7, bell-scaled blurred noise, AbsoluteDegradation operator, SVT-AV1 FGS) on the TV and the phone |
| 3 | all GPU stages | **Per-shot gates.** YuNet face count and size, frame-difference motion, `signalstats` exposure, all CPU, a minute per reel, stored in the manifest. Faces only when 1 to 3 faces above about 12% of frame height; heavy interpolation only on real motion; no upscale on shots the scan left soft. | high; saves hours per reel and removes the main source of waxy faces (small faces hallucinated) | one reel: GPU hours before and after, and the wide shots compared |
| 4 | faces | **Per-face tracks.** Detect and track every face above a size floor, cut a 512 crop clip per track, run KEEP per track with a window of 8 to 16 frames, paste back feathered, blend at 70 to 80% with the denoised original. Profile one shot: the 6 h per film minute is probably detection, background upsampling and CPU paste-back, not the network. | high that it fixes multi-face and the out-of-memory on long shots; medium on wax | one table shot with five faces: all restored, no OOM, time per shot before and after |
| 5 | scratch | **SpotLess instead of RemoveDirt** (motion-compensated temporal median on mvtools 2.7.49; forum consensus 2021 to 2026 that it eats fewer moving objects and keeps grain), still before denoise, still followed by DeScratch. | medium-high on fast shots | three shots (fast pan, running child, static interior), difference-against-source videos, count missed specks and vanished objects by eye |

### Tier 2: one experiment each, medium confidence (try after tier 1)

| # | Stage | Change | Confidence | The deciding experiment |
|---|---|---|---|---|
| 6 | color | **Grade the reel to its best frame** instead of one fixed warm LUT at 22% for every shot. Classical first (Reinhard transfer per shot, ColorTransferLib, CPU), then VideoColorGrading (ICCV 2025, Apache-2.0) which fits a 16^3 LUT per shot from a reference frame; its output is a LUT, so the classical chain applies it and nothing structural is touched. 8 GB fit unverified. | medium (about 60%) across a reel; low-medium per shot | one reel, one reference frame, three versions side by side at three timestamps per shot, skin and sky first |
| 7 | upscale | **BasicVSR++ via `vsbasicvsrpp` 3.0** (the June paper choice; its mmcv blocker is gone, torch 2.6 untested). Flow-guided, no generative prior, so it cannot invent a face and should not shimmer like a per-frame GAN. Expect softer than Real-ESRGAN, which for faces may be the right trade. | medium (about 55%) that shimmer drops measurably; low that it is sharper | one 10 s shot with a moving face: frame-to-frame difference energy vs source, face still at 200%, seconds per frame |
| 8 | judge | **The automatic judge.** Local, free: DOVER-Mobile and FasterVQA plus our own flicker index, edge-energy ratio and consecutive-frame SSIM, to rank candidates. Then a frontier vision model on the top two only: a contact sheet per shot (same 3 to 4 frames, 2x crops of a face and an edge, an 8-frame temporal strip so flicker shows as banding), one forced-choice question per artifact, JSON out. Coordinate descent over a small grid per knob. Calibrate on 20 pairs judged by the user; drop any question under about 75% agreement. | medium that it reaches 75% agreement on spatial artifacts (wax, halos); lower on flicker | the 20-pair calibration itself |
| 9 | upscale, interpolate | **TensorRT inside the Python runners** for RIFE and Real-ESRGAN (plain pip on Windows now: `tensorrt-cu13`, `tensorrt-rtx`). Published: RIFE 1080p fp16 71 fps TRT vs 54 ORT and a third of the VRAM. Honest expectation 1.5x to 3x, and the VRAM cut matters more on 8 GB than the speed. | medium-high on speed; the VRAM cut is the real prize | engine build per resolution class, then seconds per frame before and after on one shot |
| 10 | platform | **FFmpeg 9.1, SVT-AV1 4.3, NVENC AV1 viewing tier, torch 2.15 + triton-windows.** SVT-AV1 4.x: 5 to 8% smaller files, 10% faster, strict flag validation (re-test the recipe). NVENC AV1 is roughly SVT-AV1 preset 9 to 10 quality per bit, fine for the viewing tier at a fraction of the time. FFmpeg 9 adds `fruc_vulkan` (NVIDIA optical-flow interpolation) as a near-free preview interpolator. | high that it works; low that a viewer notices | the smoke test and one sample on the new stack |

### Tier 3: watch, do not build yet

- **TIGER** (ECCV 2026, one-step Wan 1.3B, code public, weights gated, cc-by-nc): the largest identity gain over KEEP of
  anything downloadable (IDS 0.948 vs 0.768). No VRAM figure; the backbone needs 8.19 GB at 480p with offload in Wan's
  own repo. Experiment when there is time: three of our own crops (close face, soft distant face, 80 to 120 px table
  face), KEEP vs TIGER, judged by a blind family pick and ArcFace similarity to a real photo. If it does not fit at
  20-frame windows, stop.
- **RGFVR** (reference-guided video, one real photo of the person): the right idea for family film; weights not yet
  uploaded. **AlbumVSR** (a photo album of the person) and **DVFace**: no code.
- **DART** (ACCV 2026, MIT, 52 MB): dust, scratches and flicker in one recurrent pass, Windows supported, but
  monochrome only. A cheap pre-cleaner if a reel is black and white.
- **deflicker-fusion** (2026, noncommercial): per-pixel gain along optical flow, the right model for local flicker, but
  tuned for LED flicker; about 35% that it beats the 4x4 tiles on a corner-pulsing shot.
- **FlashVSR v1.1 tiny** at 540p input, 2x output, hero clips only, if BasicVSR++ disappoints.
- **InfVSR, InstaVSR, LSGQuant**: quantized one-step VSR for 2027.

### Not now, and why

- Neural deflicker: nothing with code appeared in 2026; the current tiled method is ahead of the field.
- "Undo dye fade" models for color film: none exist with code; the one October 2026 paper on modernizing legacy footage
  has a dead code link. AWB networks are trained on camera JPEGs and will not beat per-shot gray-world here.
- AI stabilizers (GaVS, StabiGS): need static scenes and far more VRAM, and do not address gate weave. Gate weave
  proper needs the sprocket hole in the scan (cineAlign, AfterScan, PerfPan); without overscan, vid.stab at low
  smoothing is the ceiling.
- RIFE: no version after 4.26 (September 2024) exists; 4.25 at 2x per shot is at the practical ceiling. One blind A/B of
  4.26 on the worst pan is the only cheap check.
- SeedVR2 over whole reels, SVFR (5 hours per 2 seconds on an 8 GB card), HDR and dehaze networks, FP8, 7B-class open
  quality-assessment models.
- Audio: most reels are silent. For Super 8 sound stripes the chain is classical and CPU (measured-frequency notch
  cascade for hum, `afftdn` or noisereduce for hiss, `loudnorm`); DeepFilterNet as an optional speech preset; wow and
  flutter has only a GUI tool (pyaudiorestoration).

## The hardware question, stated plainly

Everything in tiers 1 and 2 fits the 8 GB card and most of it is CPU. What does not fit is the 2026 generation of
face and video models, and that is where the largest remaining jump in "does grandma look like grandma" lives. Three
honest options, in order of cost:

1. Stay on 8 GB, do tiers 1 and 2, re-test TIGER and RGFVR when weights land. This is the BKM's default.
2. Rent a cloud GPU (24 GB class) for the face stage only, on the shots the gates select (typically 20 to 25% of a reel),
   keeping everything else local. The subprocess contract makes this a runner like any other.
3. A 16 to 24 GB desktop card. Then TIGER, SeedVR2-7B and SVFR become experiments instead of impossibilities.

## What this review did not do

It did not run anything. Every confidence figure above is an estimate from sources, and the July lesson says the only
proof is the moving reel on the TV. The experiments are written so that each one is a day or less and gives a yes or no.
Items marked unverified in the five reports stay unverified here.

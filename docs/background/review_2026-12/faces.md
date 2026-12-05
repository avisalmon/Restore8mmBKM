# Video face restoration for 8mm home movies: state of the art as of 2026-12-05

Scope: what is new since early 2026 for face restoration in video, whether a photo of the real person can steer the result, what handles many small faces, and what people honestly say about KEEP versus newer methods. Every fact below has a link. Where I could not open a source or the source does not say, it is marked "unverified" or "not stated".

Limits of this research: Reddit blocks the crawler I have (both search and fetch), and the one VideoHelp thread I found sits behind a human check. So "user reports" here come from GitHub issues, Hugging Face, Replicate and the papers' own comparisons, not from Reddit.

Baseline I am comparing against: KEEP (ECCV 2024, CodeFormer code base, Kalman feature propagation), patched for soft distant faces, running per shot on an RTX 4060 Laptop 8 GB, about 6 hours per film minute including upscale, largest centre face only, all crops of a shot stacked on the GPU.

## 1. Comparison table

Legend: VRAM = what the authors or users state, not my measurement. "Multi-face" = does the method itself handle more than one face per frame. All identity numbers are ArcFace cosine similarity (IDS) on synthetic VFHQ-Test unless said otherwise, and they come from the paper that proposes the method, so they favour that method.

| Method | Type | Date | Code / weights | License | Base model, size | VRAM | Speed | Multi-face | Temporal approach | Identity evidence | Windows path |
|---|---|---|---|---|---|---|---|---|---|---|---|
| [KEEP](https://github.com/jnjaby/KEEP) (baseline) | video, blind | ECCV 2024; training code May 2025; [no commits since 2025-05-14](https://github.com/jnjaby/KEEP/commits/main) | yes | NTU S-Lab 1.0 (non-commercial) | CodeFormer VQ transformer | not stated; runs on 8 GB | [issue #11](https://github.com/jnjaby/KEEP/issues/11): 3 h for 20 s of 1080p on an RTX 4060 8 GB, unanswered | no: `only_center_face=True` default and `only_keep_largest=True` hardcoded in [inference_keep.py](https://raw.githubusercontent.com/jnjaby/KEEP/main/inference_keep.py) | Kalman-style recurrent feature propagation in CodeFormer latent space, windows of `--max_length` 20 frames | lowest IDS among baselines in three 2026 papers (see section 4) | pip + cupy wheel trouble ([issue #9](https://github.com/jnjaby/KEEP/issues?q=is%3Aissue)); [ComfyUI-KEEP](https://github.com/wildminder/ComfyUI-KEEP) v2.0.0 2026-10-22 works, `max_clip_length` controls VRAM |
| [SVFR](https://github.com/wangzhiyaoo/SVFR) | video, blind + colour + inpaint | CVPR 2025, code Jan 2025 | yes | MIT code, weights non-commercial | Stable Video Diffusion | README: 16 GB or more. [Issue #5](https://github.com/wangzhiyaoo/SVFR/issues/5): 8 GB only by resizing input to 256, maintainer warns quality suffers | issue #5: 4060 Ti 8 GB about 5 hours for a 2 second clip; A40 13 min for 19 s at 512 | no; `--crop_face_region` crops one face, else whole frame resized to 512 | SVD video diffusion, multi-step | IDS 0.902 vs KEEP 0.790 ([paper](https://arxiv.org/html/2501.01235v2)) | user ran it on Windows via venv (issue #5); WinError issue open |
| [DicFace](https://github.com/fudan-generative-vision/DicFace) | video, blind | ICCV 2025 highlight, code and weights June 2025 | yes ([HF](https://huggingface.co/fudan-generative-ai/DicFace_model)) | NTU S-Lab 1.0 | CodeFormer-based, Dirichlet codebook | not stated; tested on A800 | not stated | no; `--has_aligned` or unaligned single face | variational codebook with temporal coherence, `--max_length 10` | ID 0.555 vs KEEP 0.524 in [AlbumVSR's table](https://arxiv.org/html/2610.39001) | same code family as KEEP, so same install story (unverified) |
| [DVFace](https://github.com/zhengchen1999/DVFace) | video, blind, one-step diffusion | arXiv 2026-04-16, repo 2026-04-17 | repo exists, but [every TODO unchecked](https://raw.githubusercontent.com/zhengchen1999/DVFace/main/README.md): no test code, no weights as of today | MIT | Wan2.1 T2V, 1.6 B params | not stated; paper: "long videos require chunk-wise processing because of GPU memory constraints" | 15.1 s for 81 frames at 512 on an A6000 ([paper](https://arxiv.org/html/2604.14560)) | no | spatio-temporal dual codebook priors injected into a one-step video DiT | IDS 0.9632 vs KEEP 0.8809; real-world RFV-LQ DOVER 0.72 vs 0.46 | none; nothing to install yet |
| [TIGER](https://github.com/PixCtrol/Tiger) | video, blind, one-step rectified flow | arXiv 2026-06-23, ECCV 2026 | code public (1 commit), weights on [HF zain001/Tiger](https://huggingface.co/zain001/Tiger), gated | weights cc-by-nc-4.0; no LICENSE file in repo | Wan2.1-Fun-1.3B + LoRA r384, VAE decoder tuned ([paper](https://arxiv.org/html/2606.24336)) | not stated. Wan2.1-1.3B itself claims [8.19 GB at 480p with offload](https://github.com/Wan-Video/Wan2.1); whether TIGER fits is unverified | not stated | no | identity prior (face embeddings into latent) + 3D geometry prior | IDS 0.9481 vs KEEP 0.7682; lowest VIRD | none stated; conda + CUDA |
| [RGFVR](https://github.com/batuhanntosun/RG-FVR) | video, reference-guided (1 photo) | arXiv 2026-06-15 | inference code yes; RGFVR weights ["will be uploaded to MediaTUM"](https://raw.githubusercontent.com/batuhanntosun/RG-FVR/main/README.md), MediaTUM page blocked my fetch, so unverified whether they are up | not stated | Wan2.1-T2V-1.3B + ConsisID face encoders + ArcFace + FaRL; needs the 11.4 GB umT5 text encoder | not stated | 50 steps + CFG, or 3-step DMD mode; authors call it inefficient ([paper](https://arxiv.org/html/2606.16401)) | no | video flow matching, whole clip | IDS 0.711 vs KEEP 0.545, InstantRestore 0.707; synthetic only, no old footage | none; `source venv/bin/activate` style |
| [AlbumVSR](https://arxiv.org/abs/2610.39001) | video, album-guided (3 to 21 photos) | arXiv 2026-10-28 | no code found | n/a | FlashVSR-tiny (DMD-distilled Wan2.1-1.3B), 23 M trainable | not stated | 0.07 s/frame on an RTX 4070 Ti, restoration only | no | one-step streaming DiT, UV texture atlas from the album | ID 0.670 vs KEEP 0.524, RGFVR 0.641 on VoxCeleb2 heavy degradation; authors say archival artifacts untested | n/a |
| [FADRA](https://arxiv.org/abs/2607.06389) | video, blind | arXiv 2026-07-07, v2 2026-10-15 | no code | n/a | frozen T2V diffusion + LoRA | not stated | not stated | no | LoRA on a T2V model, frequency-aware loss | not reported | n/a |
| [VividFace](https://arxiv.org/abs/2509.23584) (enhancement) | video, blind, one-step | arXiv 2025-09, v2 2025-11 | no; [project page](https://shulianz.github.io/VividFace-Page) still has placeholder links | n/a | WANX video model | not stated | claims 12x faster than SVFR | no | one-step flow matching, face-focused training | not reported | n/a |
| [TaoMate-FVSR](https://arxiv.org/abs/2611.03393) | video, audio-guided mouth | arXiv 2026-11 | not checked (talking-head use, not relevant to silent 8mm) | | video DiT | | | | | | |
| [OSDFace](https://github.com/jkwang28/OSDFace) | image, one-step diffusion | CVPR 2025; inference code and weights 2025-12-23; license added 2026-10-14 ([issue #16](https://github.com/jkwang28/OSDFace/issues/16), terms not quoted) | yes | added Oct 2026, text unverified | SD 2.1 base, one step | not stated | paper: about 0.1 s per 512 face | per-crop | none (per frame) | ArcFace identity loss in training; the [NTIRE 2026 winner](https://arxiv.org/html/2604.10532v2) builds on it | conda, bash `test.sh`; no Windows notes |
| [CodeFormer++](https://arxiv.org/abs/2510.04410) | image | arXiv 2025-10-06 | no code found | n/a | | | | | none | | n/a |
| [HonestFace](https://github.com/jkwang28/HonestFace) | image, multiple references, one-step | ACM MM 2026 | ["Release code and pretrained models" still TODO](https://github.com/jkwang28/HonestFace) | not stated | one-step diffusion | | | | none | | n/a |

Reference-guided image methods (per crop, not video), covered in section 2: InstantRestore, RestorerID, FaceMe, RefSTAR, MeInTime, TimeWeaver, IConFace.

## 2. Reference-guided and personalized restoration ("give it grandma's photos")

What exists with code:

- **InstantRestore** (Snap, SIGGRAPH 2025). [Code and four checkpoints on Hugging Face](https://github.com/snap-research/InstantRestore). Single-step image diffusion, about 4 reference images, shared-image attention. No license stated. Landmark-attention training is not reproducible because the landmark code is "not available". [Issue #3 "Cannot replicate results"](https://github.com/snap-research/InstantRestore/issues/3) (Oct 2025) has no maintainer answer. Image only. VRAM not stated.
- **RestorerID** (AAAI 2025). [Code, Apache 2.0, weights on HF](https://github.com/YingJiacheng/RestorerID). SD 1.5 + IP-Adapter FaceID Plus, one reference image, tuning-free. Image only. [Issue #5](https://github.com/YingJiacheng/RestorerID/issues/5) (May 2025, unanswered) reports the released checkpoint's ID-balance layers have zero weights, so the reference may not be doing anything at inference. Treat the released weights as suspect until tested.
- **FaceMe** (AAAI 2025, Samsung). [Code and ControlNet/Mix checkpoints on HF](https://github.com/modyu-liu/FaceMe), Pi-Lab License 1.0, base RealVisXL V3 (SDXL class, heavy for 8 GB, unverified). One or a few references. Image only.
- **RefSTAR** (AAAI 2026). [Code](https://github.com/yinzhicun/RefSTAR), reference selection + transfer. Image only. Not checked in depth.
- **MeInTime** (Mar 2026) and **TimeWeaver** (Mar 2026): cross-age references (your 1970s face versus a 2020s photo of the same person, which is exactly the family-film problem). [MeInTime has a repo](https://github.com/teer4/MeInTime) with `inference.py` and a Dockerfile but the README body is empty, no weights link visible. [TimeWeaver](https://arxiv.org/abs/2603.22701) has no code. Image only. Promising idea, nothing usable yet.
- **IConFace** (May 2026): up to 3 references, [no code](https://arxiv.org/abs/2605.02814).
- **HonestFace** (ACM MM 2026): multiple references, one-step, [code not released](https://github.com/jkwang28/HonestFace).

Video, reference-guided:

- **RGFVR** (June 2026) is the only video reference method with public inference code. One reference photo. Built on Wan2.1-T2V-1.3B. Weights pending (see table). Not a one-step model unless you use the DMD LoRA. Beats InstantRestore by a hair on IDS (0.711 vs 0.707). Tested only on synthetic degradation.
- **IP-FVR "Show and Polish"** (ACM MM 2025): per-identity LoRA fine-tune (100 steps on an A800), VEnhancer base. [Repo holds only README, LICENSE, assets](https://github.com/ip-fvr/ip-fvr-code); checkpoints and code still on the roadmap since 2025-06-19.
- **AlbumVSR** (Oct 2026): the closest to "a folder of grandma's photos" (3 to 21 photos, any album size), one-step, 0.07 s/frame on a 4070 Ti. No code.
- **TIGER**: has an identity prior but it is not driven by your photos; its real-world test did use "extra-scene reference photos" of the subjects, so whether a user can pass a photo is unverified.

VRAM: none of the reference methods state VRAM. The image ones on SD 1.5 / SD 2.1 (RestorerID, OSDFace) should fit 8 GB in fp16 per 512 crop by analogy with ordinary SD 1.5 inference (my inference, unverified). SDXL-class (FaceMe) and Wan-class (RGFVR) are doubtful on 8 GB without offload.

Bottom line for question 2: the "2 to 5 real photos, get grandma back" product does not exist as runnable video code today. The nearest runnable thing is a per-face-crop image method (InstantRestore with 4 photos, or RestorerID with 1) followed by your own temporal smoothing, and both have open unanswered issues about whether the public weights behave as the paper says.

## 3. Many small faces per frame on 8 GB

Research methods: none of KEEP, SVFR, DicFace, DVFace, TIGER, RGFVR, AlbumVSR address more than one face per frame. All of them assume an aligned 512x512 face clip. KEEP's own inference ([inference_keep.py](https://raw.githubusercontent.com/jnjaby/KEEP/main/inference_keep.py)) hardcodes `only_keep_largest=True`, interpolates NaN landmarks over frames where detection fails and smooths with a Gaussian of sigma 5, then stacks every aligned crop into one `(1, T, 3, 512, 512)` tensor on the device before windowing by `--max_length`. That stack is the OOM you see on long shots. The `eye_dist_threshold=5` is hardcoded too, which matches what your patch changes.

Size limits people quote: the [video benchmark paper](https://arxiv.org/html/2410.11828) drops faces under 100x100 px as untrackable; a vendor page says CodeFormer does poorly under about 64 px ([aimodels.fyi](https://www.aimodels.fyi/models/replicate/codeformer-sczhou), unverified claim). A hall full of faces at 1080p from 8mm will have many below 100 px.

What people do in practice is crop and restore per face track, then paste back:

- [ComfyUI-VideoFaceDetailer](https://github.com/ryukbk/ComfyUI-VideoFaceDetailer): tracks each face with SAM 3, one branch per face, size gate with hysteresis, smoothed crop window, feathered paste-back with colour match. The enhancer it uses is a generative video model (LTXV or MiniMax H3), not a face restorer, and the author calls it "not yet widely battle-tested". AGPL-3.0. Useful as a design to copy, not as a tool to adopt.
- [FaceFusion](https://docs.facefusion.io/usage/cli-arguments/processors/face-enhancer.md): `--face-selector-mode many` enhances every detected face per frame with gfpgan 1.2/1.3/1.4, codeformer, gpen_bfr 256 to 2048 or restoreformer_plus_plus, with `--face-enhancer-blend` (default 80) and `--face-enhancer-weight`. Per frame, no temporal model; the blend knob is how people avoid wax. Runs on 8 GB (community pages, unverified).
- [FaceRestoration-releases](https://github.com/aberthil/FaceRestoration-releases): Windows Setup.exe, CodeFormer/GFPGAN/GPEN/RestoreFormer++/VQFR/DiffBIR with "temporal stability" blending on paste-back. Closed source, no license, multi-face implied not confirmed.
- The [Analysis and Benchmarking paper](https://arxiv.org/html/2410.11828) (Oct 2024) is the clearest recipe for turning an image restorer into a video one: smooth alignment landmarks over k=3 neighbouring frames, add a temporal module at 256x256 inside the decoder, freeze the image model. It also explains the flicker and jitter you get from GAN-loss image models run per frame.

So for a crowd at a table the honest answer is: detect and track every face above a size floor, cut a 512 crop clip per track, run the restorer per track with a short window (KEEP `--max_length` 8 to 20, or ComfyUI-KEEP `max_clip_length`), paste back with feathering. Memory then scales with one track window, not the shot. No published method does this for you.

## 4. Honest reports: KEEP versus newer methods on real degraded video

What the papers say about KEEP (each in its own favour, but three independent groups agree on the direction):

- IP-FVR, Fig. 1: KEEP ["exhibits substantial identity drift across frames"](https://arxiv.org/html/2507.10293v1); CodeFormer "fails to retain key identity details, such as light blue irises". KEEP IDS 0.681 vs IP-FVR 0.821 on their heavy set.
- SVFR: KEEP and BasicVSR++ ["still suffer from severe temporal instability and low quality"](https://arxiv.org/html/2501.01235v2); KEEP FVD 399 vs 89.
- TIGER table: KEEP has the lowest IDS (0.768) and worst VIRD (0.743) of all video baselines ([paper](https://arxiv.org/html/2606.24336)).
- DVFace, on real RFV-LQ: "the competing methods either over-smooth details or introduce artifacts" ([paper](https://arxiv.org/html/2604.14560)). KEEP is better than DVFace on warping error on RFV-LQ (0.82 vs 0.89), so KEEP's temporal smoothness is real; its weakness is detail and identity.
- KEEP's own limitation section: inconsistent non-facial areas under heavy degradation (a hat logo changes shape), real-world test was 40 YouTube interviews, no old film ([paper](https://arxiv.org/html/2408.05205v1)).

"Wax face": I found no KEEP-specific report using that word. The waxy look is widely reported for GFPGAN and CodeFormer at full strength ("GFPGAN loves to smooth skin into wax", [ComfyUI node page](https://comfy.icu/node/Restore-Face-mtb)) and the universal fix in practice is a blend below 100 percent with the original. KEEP inherits CodeFormer's decoder, and the DVFace "over-smooth" remark covers it, so your observation matches the literature's direction, just without a quotable user thread.

Speed and memory on your exact card: [KEEP issue #11](https://github.com/jnjaby/KEEP/issues/11) (RTX 4060 8 GB, Windows): 3 hours for 20 seconds of 1080p 25 fps, open and unanswered since Sep 2024. That is about 20 s per frame, consistent with your 6 h per film minute, and far above what a CodeFormer-size network needs per 512 crop. The ComfyUI wrapper's [issue #9](https://github.com/wildminder/ComfyUI-KEEP/issues/9) asks whether "Pasting faces and finalizing frames" runs on the CPU because it is very slow. My reading (inference, unverified): most of your 6 hours is detection at 640 px, RealESRGAN background upsampling and CPU paste-back, not the KEEP network. Profiling one shot would settle it.

Newer methods on real home video: nobody has published results on 8mm, VHS or family footage. All the 2026 IDS gains are on VFHQ-Test with synthetic blur, 4x downsample, noise and HEVC. AlbumVSR's authors say explicitly that archival artifacts are untested. The only real-world sets used are RFV-LQ and VoxCeleb2 interviews (one big face, talking head). Your case (small, soft, grainy, motion-blurred faces of non-celebrities) is out of distribution for every one of them.

SVFR on 8 GB in practice: [issue #5](https://github.com/wangzhiyaoo/SVFR/issues/5) shows a 4060 Ti 8 GB taking about 5 hours for a 2 second clip at default settings, and the 256 px hack that makes it fit draws a quality warning from the maintainer. [Issue #20](https://github.com/wangzhiyaoo/SVFR/issues/20) "Video quality not improved" is unanswered. SVFR is not a candidate for this card.

## 5. Top 3 candidates, and would each beat patched KEEP on 8 GB for family film

### Candidate A: TIGER (one-step Wan2.1-Fun-1.3B, code public, weights gated)

For: biggest identity jump over KEEP of anything with downloadable weights (IDS 0.948 vs 0.768), one step so it should be far faster per frame than KEEP's pipeline, Wan 1.3B is the only video backbone with an official consumer-GPU memory figure (8.19 GB at 480p with `--offload_model --t5_cpu`, from the Wan repo, not from TIGER).
Against: one commit, no LICENSE file, cc-by-nc-4.0 weights behind a gate, no VRAM or speed stated, no Windows notes, requires Wan, DDFAV3 and InsightFace weights placed by hand, some DDFAV3 files withheld "for compliance". Trained and tested on talking heads. Identity prior is generic, not your grandma.
Would it beat patched KEEP? On a close, clear-ish face: probably yes on detail and identity stability, if it fits in 8 GB at all. On small soft crowd faces: unknown; it needs your crop-per-track wrapper exactly like KEEP does. Risk that it does not fit: real. Confidence it fits on 8 GB: low-medium. Confidence it looks less waxy than KEEP: medium (one-step diffusion on a video prior versus a VQ decoder; the NTIRE 2026 results show one-step diffusion dominating on realism).

### Candidate B: RGFVR (reference-guided video, 1 photo, Wan2.1-T2V-1.3B)

For: the only video method with code that takes a photo of the actual person; 3-step DMD mode; beats KEEP on IDS by a wide margin on heavy degradation.
Against: weights not confirmed uploaded; 11.4 GB text encoder (must run on CPU); not one-step; authors call it inefficient; synthetic-only evaluation; no license; one reference photo, not an album. Advantage shrinks on light degradation.
Would it beat patched KEEP? If the weights appear and it fits with offload, it is the most likely to fix identity on the faces you care about most (the people you have photos of). It will not help the crowd of strangers at the table. Confidence it is runnable on your card in the next quarter: low.

### Candidate C: keep KEEP's temporal engine, but change the pipeline, and A/B a one-step image restorer per crop

For: this is the only change that is certain to fix two of your three measured problems (largest-face-only, OOM on long shots) regardless of model. Per-face tracks with 512 crops and `--max_length` 8 to 16 bound memory to one window. For the restorer, OSDFace (code, weights, license since Oct 2026, about 0.1 s per face, SD 2.1 one-step, NTIRE 2026 winning base) or InstantRestore (4 photos of the person) per crop plus the landmark smoothing and short temporal window from the benchmarking paper.
Against: per-frame image restorers flicker and jitter unless you add a temporal module or blend; KEEP already gives you that for free. OSDFace and InstantRestore have no VRAM figures and no Windows notes. Open issues suggest the public InstantRestore and RestorerID weights may underperform the papers.
Would it beat patched KEEP? On multi-face and memory, yes by construction. On wax, blending the restored crop at 60 to 80 percent against the denoised original (FaceFusion's default is 80) is the practical fix people use and costs nothing. On identity for the main people, InstantRestore per crop might, but it is unproven on video.

Not candidates today: DVFace (no weights, 1.6 B, chunked), SVFR (16 GB, 5 h per 2 s on 8 GB), AlbumVSR and FADRA and VividFace and HonestFace and CodeFormer++ (no code), IP-FVR (no code or weights, per-identity training on an A800).

## 6. Recommendation

1. Do the pipeline change first (candidate C's structure): detect and track all faces above a size floor, crop 512 clips per track, run KEEP per track with `--max_length` 8 to 16, paste back feathered, and blend the restored face at about 70 to 80 percent with the denoised original. Profile one shot to see where the 6 hours go; I expect most of it is outside the network. This fixes multi-face, OOM and some wax without betting on a new model. Confidence this is worth doing: high.
2. Then run one experiment to decide whether to replace KEEP: install TIGER on the 4060 with Wan offload flags (`--offload_model`, `--t5_cpu` style, if TIGER's `infer.py` exposes them; if not, that is your first finding). Take three of your own shots: one close face, one soft distant face, one table crop with a face around 80 to 120 px. Run patched KEEP and TIGER on identical 512 crop tracks. Judge two ways: a blind pick by two family members per clip ("which one is really her, which one looks like a doll"), and ArcFace similarity of each output to a real photo of the person (the same metric the papers use, which you can compute with InsightFace). If TIGER does not fit in 8 GB even at 20-frame windows, stop, and keep KEEP. If it fits and wins the blind pick on two of three shots, switch the restorer and keep the track pipeline.
3. Watch two things for the identity problem: RGFVR weights landing on MediaTUM (then rerun the same three-shot test with one reference photo), and any code release for AlbumVSR or HonestFace, which are the only multi-photo designs.

Overall confidence that any 2026 method beats patched KEEP on your 8 GB card today, on real 8mm faces: low-medium. The identity numbers say the field has moved, but all of it is measured on talking heads with synthetic blur, none of it is tested on archival film, and the only Wan-based model with weights has not been shown to run on 8 GB. Confidence that the per-track restructure plus blend improves your output this month: high.

## Sources checked and not useful

- Reddit: blocked for this crawler (search and old.reddit fetch), so no Reddit threads are cited.
- [VideoHelp thread p=2806630](https://forum.videohelp.com/showthread.php?p=2806630): behind a human check, not read.
- [Replicate zsxkib/keep](https://replicate.com/zsxkib/keep): "not enough runs" for a run-time figure; runs on L40S.
- NTIRE 2026 real-world face restoration report ([arXiv 2604.10532](https://arxiv.org/html/2604.10532v2)): image only, but worth noting: top ranks are one-step distilled diffusion (OSDFace + Z-Image, Z-Image-Turbo, SDXL-Turbo, FLUX.2-klein-4B), identity gated by AdaFace similarity thresholds of 0.3 to 0.6, and one team notes direct GFPGAN outputs "tend to over-smooth textures".

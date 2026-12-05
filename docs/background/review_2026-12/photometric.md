# Photometric restoration of scanned 8mm: what changed by December 2026

Scope: deflicker, color (faded Kodachrome/Ektachrome), grain, and "old film look" tools, checked against the current pipeline (per-shot classical deflicker with a 4x4 tile grid, classical color with a warm LUT at 22 percent, MDegrain plus synthetic grain 7, SVT-AV1 CRF 22 10-bit) on an RTX 4060 Laptop 8 GB, Windows, Python 3.12.

Everything below was checked against a live page on 2026-12-05 unless marked **unverified**. Dates are the dates on the page, not from memory. "8 GB" means I found evidence it fits an 8 GB GPU; "probably" means the numbers suggest it but nobody states it.

Summary of the verdicts:

| Area | Best new candidate | Would it visibly beat the current stage? | Confidence |
|---|---|---|---|
| Deflicker | deflicker-fusion (per-pixel, motion-compensated) | Maybe, only for the local "corner pulsing" shots | Low-medium |
| Color | VideoColorGrading (reference frame to 3D LUT, ICCV 2025) | Probably yes for reel consistency, unclear per shot | Medium |
| Grain | Signal-dependent grain instead of flat noise 7; AV1 FGS still not the main path | Yes for the look, modestly; no for file size | Medium-high |
| Old film look | Nothing worth running on 8 GB | No | High |

---

## 1. Deflicker

### Candidates

| Name | Link | Date | License | Runs on 8 GB / CPU | Install path | Notes |
|---|---|---|---|---|---|---|
| deflicker-fusion (FlickerScope + Flicker Fusion) | https://github.com/verysilentco/deflicker-fusion | 2026 (4 commits, copyright 2026) | PolyForm Noncommercial 1.0.0 | Yes: author develops on an RTX 4070 8 GB; chunks of 200 frames with 24 overlap bound memory | `git clone`, `pip install -r requirements.txt` (CUDA torch first), clone All-In-One-Deflicker into `third_party` for RAFT + `raft-things.pth`, `python bench/deflicker_file.py clip.mov`; README says Git Bash / PowerShell on Windows work | Per-pixel gain measured along optical-flow trajectories, frame rebuilt from motion-aligned neighbours divided by their gain, SNR-weighted. No training. Built for LED/PWM/fluorescent flicker 100 Hz to 2 kHz and rolling-shutter banding; README says it is not built for time-lapse exposure flicker and only partly handles very slow swings (about 1 Hz). About 3 min per 200 frames at 720x1280 plus flow time. |
| ComfyUI built-in VideoDeflicker node | https://docs.comfy.org/built-in-nodes/VideoDeflicker | 2026 (built in to ComfyUI core; version not stated) | ComfyUI GPL-3.0 | Probably: RAFT-large at a downscaled flow resolution | Install ComfyUI, Load Optical Flow Model node, VideoDeflicker node (`strength` 0 to 100, `direction` bidirectional/forward, `threshold` 0 to 1) | Smooths each frame toward its motion-compensated neighbours; it is a temporal low-pass per pixel, not a gain estimator, so it also softens detail at higher strength. Meant for footage that pulses after frame-by-frame AI processing. |
| VDFP (Video Deflickering with Flicker-banding Priors) | https://arxiv.org/abs/2605.21079 and https://github.com/ZhiyiZZhou/VDFP | arXiv 20 May 2026, repo created 2026-05-13 | None shown | Unknown | README sections "Installation", "Pretrained Models", "Inference" all say TBD | Targets screen-capture banding from rolling shutter (DeViD dataset). Not 8mm flicker. No code as of today. |
| All-In-One-Deflicker (CVPR 2023) | https://github.com/ChenyangLEI/All-In-One-Deflicker | last news 2023-05-01; 55 commits; 18 open issues | Apache-2.0 | Yes: README says about 3000 MB GPU; default cap 200 frames, authors say split longer videos | conda, Python 3.10, PyTorch 1.12, CUDA 11; Linux instructions only | Unchanged since June 2026 review. Still the only trained blind deflicker with code. |
| BlazeBVD (ECCV 2024) | https://arxiv.org/abs/2403.06243 | 2024 | n/a | n/a | n/a | Still no code anywhere I could find (arXiv, HF papers page, ECCV page). |
| DART (ACCV 2026) and AbsoluteDegradation (NeurIPS 2026 D&B) | https://github.com/TytanMikJas/DART-Degradation-Aware-Recurrent-Transformer , https://github.com/TytanMikJas/AbsoluteDegradation , https://arxiv.org/abs/2607.21219 , https://arxiv.org/abs/2607.02131 | July 2026, revised Oct/Nov 2026 | MIT (code and 52 MB weights) | Yes: 6.6M params incl. frozen RAFT, 0.35 GB and 29.5 fps at 256x256 on an A100; runs on CPU slowly; `--chunk-size` windowing; Python 3.11-3.12 on Windows | `uv sync` or pip venv, `python scripts/download_weights.py` | Scratches, dust, noise, structured defects on **monochrome** footage. Flicker and photometric aging are named as problems in the intro but not corrected. Not a deflicker. |
| MgfrOFR / MambaOFR (CVPR 2025 line) | https://github.com/wscffaa/MgfrOFR , https://github.com/MaoAYD/MambaOFR | MgfrOFR initial release 2026-05-10 | Apache-2.0 / MIT | Unknown; mamba-ssm CUDA kernels, Unix-style instructions | conda + mamba-ssm | MgfrOFR lists flicker among its degradations but all weights are "To be released". MambaOFR README does not name flicker. Not usable today. |
| FFmpeg 9.0 `deflicker` | https://raw.githubusercontent.com/FFmpeg/FFmpeg/release/9.0/libavfilter/vf_deflicker.c | code copyright 2017, unchanged | LGPL | CPU | ships in ffmpeg | Options: `size` 2 to 129 (default 5), `mode` am/gm/hm/qm/cm/pm/median, `bypass`. Global mean luma of the luma plane only, one factor per frame, chroma untouched. No local mode. |
| AviSynth DeFlicker (Fizick 0.4 2004, pinterf 0.6 2019) | https://github.com/pinterf/Deflicker , http://avisynth.org.ru/deflicker/deflicker.html | 2019-05-23 | GPL-2.0 | CPU | AviSynth+ plugin | Docs say "applied to whole frame (without regions, globally)": one gain and offset per frame, `percent` 85, `lag` 25, `noise` 10, `scene` 40. Doom9 July 2026 thread "Stabilizing Level Fluctuations" shows practitioners still reach for this first and do drastic cases by hand ( https://forum.doom9.org/archive/index.php/t-187031.html ). |

What FFmpeg 9.0 "Lei" added that matters here: nothing photometric. The 9.0 Changelog ( https://raw.githubusercontent.com/FFmpeg/FFmpeg/release/9.0/Changelog ) lists v360_vulkan, transpose_cuda, vf_frc_amf, SMPTE 2094-50 passthrough, Dolby Vision splitting and an **ONNX Runtime DNN backend with GPU execution provider support**. The ONNX backend is the only relevant item: `dnn_processing` with `dnn_backend=onnx`, `execution_provider=cpu|cuda|dml` ( https://go.mail-archive.com/ffmpeg-devel@ffmpeg.org/msg187377.html ). It lets a small per-frame ONNX net run inside an ffmpeg filter chain, but it needs a build configured with libonnxruntime; **unverified** whether the common Windows builds (gyan, BtbN) ship it. 8.0 added only `colordetect`. No new deflicker, grain, tonemap or dehaze filters in 8.x or 9.0.

### Verdict

The current classical stage (temporal luminance normalization with an optional 4x4 tile grid, window 31) is already ahead of what every mainstream tool does: FFmpeg, AviSynth DeFlicker and the forum workflows are all one global gain per frame. There is still no trained deflicker with code that targets 8mm, no neural deflicker released in 2026 at all, and the 2026 academic film-restoration work (DART, MgfrOFR, AbsoluteDegradation) is about scratches and dust on monochrome.

The one thing that can plausibly beat the 4x4 tiles on "one corner pulsing" is deflicker-fusion: it measures gain per pixel along motion trajectories, which is exactly the local flicker model, and it has no 200-frame cap (chunked). Two risks: it was tuned for high-frequency electrical flicker, and its README says slow swings are only partly handled. 8mm shutter and lamp flicker at 18 fps is frame-to-frame random, so it is closer to the fast case than to 1 Hz drift, but nobody has tested it on film. Licence is noncommercial, which is fine for family film.

Confidence that it visibly beats the tile deflicker on the worst shots: low-medium (35 percent). Confidence that it beats it on ordinary shots: low; the tile method is cheaper and will not soften anything.

### The one experiment

Take the single worst 300-frame shot with corner pulsing. Run deflicker-fusion with defaults (RAFT from All-In-One-Deflicker, chunk 200/overlap 24) and the current tile deflicker on the same frames. Measure, per 4x4 tile, the standard deviation of mean luma over time after each method, and look at an A/B of the corner. If the fusion output does not reduce tile-std by at least a third more than the tile method, or softens detail, drop it. Cost: one evening, no code beyond a tile-std script.

---

## 2. Color: faded Kodachrome and Ektachrome

### Candidates

| Name | Link | Date | License | Runs on 8 GB / CPU | Install path | Notes |
|---|---|---|---|---|---|---|
| VideoColorGrading (Video Color Grading via Look-Up Table Generation, ICCV 2025) | https://github.com/seunghyuns98/VideoColorGrading (also jsshin98), paper https://arxiv.org/abs/2508.00548 ; ComfyUI port https://github.com/kijai/ComfyUI-VideoColorGrading ; weights https://huggingface.co/Kijai/VCG_comfy | paper Aug 2025; Kijai fp16 checkpoint uploaded about 8 months ago | Apache-2.0 (official); Kijai repo has no LICENSE file | Probably: combined fp16 checkpoint (CLIP ViT-B/32 + VAE + SD-initialised ReferenceNet + L-Diffuser) is about 4.1 GB; 25 DDIM steps; 12.1 s for a 480-frame video on an A100. VRAM never stated, **unverified** on 8 GB | Official: `source fast_env.sh` conda, weights from Google Drive to `pretrained/`, LUT bases too. Easier: ComfyUI, nodes Load VCG Model, Generate Color LUT (VCG), Apply 3D LUT (VCG) | Reference image + source frames to a 16x16x16 3D LUT. Exactly "match a reel to a good frame". Limitations stated by the authors: no spatially variant grading, one LUT per scene. The LUT is a delta on identity, so it can be exported and applied with ffmpeg `lut3d` or in the existing classical chain (export not documented in the Kijai nodes, **unverified**). |
| CanonCGT (CVPR 2026) | https://arxiv.org/abs/2606.01638 , https://github.com/Jinwon-Ko/CanonCGT | June 2026 | Apache-2.0 | Unknown; PyTorch 1.12.1 / CUDA 11.3 stack (old) | conda Python 3.9, torch 1.12.1 cu113, demo takes input and reference image paths | Image-only reference grading via a style-neutral "canonical pivot". Could grade one keyframe per shot, then fit a LUT classically. More work than VCG for the same goal. |
| From Legacy to Contemporary: Scalable Color Modernization for Long Videos | https://arxiv.org/abs/2610.26391 | 19 Oct 2026 | n/a | n/a | n/a | The one paper that is literally about making old legacy footage look modern (casts, muted chroma, weak contrast): a text-guided image editor modernises packed keyframes, then compact per-shot color transforms are fitted and applied. Code link on arXiv is broken; github.com/jiwoomood returns 404. **Code not available.** The idea is reproducible with VCG plus a modern-looking reference frame. |
| Experimental Film Restoration ML (fabiocolor) | https://github.com/fabiocolor/experimental-film-restoration-ml | status "as of 11 November 2026", 312 commits | Mixed, per asset; no single licence | Needs NukeX / Nuke Indie CopyCat; a ComfyUI single-frame graph also exists | Nuke templates + download kits | Reference-based faded colour recovery (Temporal CbCr) training a small CNN per shot. Explicitly "workflow demonstrations, not finished restorations". A method to copy, not a tool to run. |
| Pik-Fix (WACV 2023) | https://github.com/DerrickXuNu/Pik-Fix | 2023 | check repo | Unknown | PyTorch | Reference-based old photo restoration including color fading. Images only, older. Listed because no newer faded-color model with code appeared in 2025-26. |
| mixedillWB (Afifi, Brubaker, Brown) | https://github.com/mahmoudnafifi/mixedillWB | 2022, bug fix later | CC BY-NC-SA 4.0 | GPU (`--gpu` flag), size not stated | pretrained in `./models`, `test.py` | AWB for mixed illuminants; needs a set of pre-rendered WB versions (generated by Deep White Balance for JPEGs). Trained on camera JPEGs, not faded dyes. |
| DeNIM (ICCV-W 2023) | https://github.com/birdortyedi/DeNIM | 2023-08-08, 7 commits | GPL-3.0 | Unknown | weights.zip (Dropbox), configs for `style_wb` / `mixed_wb` backbones (9 or 15 channels, so multi-WB input) | "35x faster" AWB on top of the mixedillWB style backbones. Same training-domain problem. |
| Time-Aware AWB (Afifi et al. 2025) | https://arxiv.org/abs/2504.05623 | Apr 2025, rev Jun 2025 | n/a | 5K params, would run on CPU | No code found | Needs capture timestamp and geolocation metadata; irrelevant to film. |
| ColorTransferLib | https://pypi.org/project/ColorTransferLib/ , https://github.com/hpotechius/ColorTransferLab | 2024-25 | check repo | CPU | `pip install ColorTransferLib` | 11 classical color transfer methods (Reinhard et al. and successors), images and video. The cheap baseline for "match to a good frame". Also `colortrans` ( https://github.com/dstein64/colortrans , last push Mar 2024, numpy). |
| Film LUT sets | G'MIC Film LUTs https://github.com/YahiaAngelo/Film-Luts (MIT); Editor Hub https://editor-hub.com/assets/luts/film-emulation (own looks CC0, film stocks are the MIT Film-Luts); FreshLUTs PictureFX Ektachrome 1966 E4 https://freshluts.com/luts/2152 (CC0); monoproxy/m-mode-luts https://github.com/monoproxy/m-mode-luts (28 LUTs incl. Kodachrome 64 and Ektachrome E100, 33-point .cube sRGB, CC BY 4.0, some files CC BY-SA); peva3/EmulsionPresets https://github.com/peva3/EmulsionPresets (451 Lightroom presets, MIT, not LUTs); Mark-Rouleau/Film-Emulations (LUTs CC BY-NC 4.0) | various | as listed | CPU (`lut3d`) | download .cube | Snippet-level licence reading only; check each LICENSE and per-file table before use (**unverified at file level**). Note these emulate how the stock looked when fresh, which is the right target for a "restore to Kodachrome" grade. |

### Verdict

There is no learned "undo dye fade" model with code for colour film in 2025-26. What exists is (a) reference-based grading that fits a LUT from one good frame (VideoColorGrading, CanonCGT), (b) the Oct 2026 "color modernization" paper without code, and (c) AWB nets trained on camera JPEGs that solve a different problem. The AWB nets will not beat per-shot gray-world on faded film and need noncommercial or GPL licences; skip them.

Reference-based grading is the one idea that can visibly improve on the fixed warm LUT at 22 percent plus saturation 1.2: the current grade is the same for every shot, while a reel has shots that faded differently. Picking the best-exposed, least-faded frame in the reel and grading every shot toward it is what a colourist does, and VideoColorGrading does it in 12 seconds per 480 frames on an A100 with Apache-2.0 weights. Whether it fits 8 GB is not stated anywhere; 4.1 GB fp16 weights plus a Stable-Diffusion-size UNet at 25 steps on a 64x64 latent is small, so I expect yes, but it is unverified. Its output is a 16^3 LUT, which means the result can be inspected, clamped and applied by the existing classical chain, and nothing structural in the frame is touched. Its known limit (one LUT per scene, no spatial variation) matches per-shot processing exactly.

Confidence that reel-to-reference grading looks better across a reel than the fixed LUT: medium (60 percent). Confidence that it beats the hand-tuned classical stage on any single shot: low-medium; on some shots the LUT will pull skin toward the reference's cast.

### The one experiment

One reel, about 10 shots. Pick the one frame the user would call "right". Produce three versions of the whole reel: current classical; ColorTransferLib Reinhard transfer per shot toward that frame (CPU, minutes); VideoColorGrading LUT per shot toward that frame (ComfyUI, measure VRAM with `nvidia-smi`). Lay the three side by side at three timestamps per shot, and judge skin and sky first. If the classical transfer already wins or ties, the diffusion LUT is not needed.

---

## 3. Grain

### Candidates and facts

| Name | Link | Date | License | Runs on 8 GB / CPU | Install path | Notes |
|---|---|---|---|---|---|---|
| SVT-AV1 film grain, 3.x to 4.3.1 | https://raw.githubusercontent.com/AOMediaCodec/SVT-AV1/master/CHANGELOG.md , https://raw.githubusercontent.com/AOMediaCodec/SVT-AV1/master/Docs/Parameters.md , https://raw.githubusercontent.com/AOMediaCodec/SVT-AV1/master/Docs/Appendix-Film-Grain-Synthesis.md | 3.0.0 2025-02-18; 3.1.0 2025-07-24; 4.0.0 2026-01-13; 4.2.0 2026-07-14; 4.3.0 2026-11-01; 4.3.1 2026-11-18 (GitLab is archived read-only; GitHub is the home now) | BSD-3 + patent grant | CPU | ffmpeg `-c:v libsvtav1 -svtav1-params ...` | 3.0 ported SVT-AV1-PSY perceptual features into `tune 0`; 3.1 added variance boost ports and chroma QM flags; **4.0.0 added togglable adaptive film grain (from PSY), the IQ tune and `--ac-bias` ("helps with texture preservation and film grain retention")**; **4.3.0 added timed film grain tables `--fgs-table` and per-picture `FILM_GRAIN_EVENT` API**, plus a NaN/overflow fix in film grain noise estimation. Parameters.md: `--film-grain` 0 to 50 is the denoise-and-estimate level; `--film-grain-denoise` default 0 (grain data sent, source not denoised); `--adaptive-film-grain` sources grain from block sizes depending on resolution; `--fgs-table` is "only available through SvtAv1Enc interface" (the library; CLI and ffmpeg access **unverified**). Model: AR lag at most 3, 32x32 luma blocks from a 64x64 template, parameters estimated per frame independently in flat blocks after a 2D Wiener denoise, piecewise-linear scaling (14 luma points). |
| grav1synth + av1-grain crate (rust-av) | https://github.com/rust-av/grav1synth , https://docs.rs/crate/av1-grain/latest | last push 2025-02-14; av1-grain 0.5.0 | MIT | CPU | Rust toolchain + ffmpeg headers, build from source; no Windows binaries | `inspect`, `apply`, `remove`, `diff` (grain table from a source/denoised pair), `generate --iso` photon-noise tables for svt-av1/aomenc. Forum reports of crashes on some files ( https://forum.doom9.org/archive/index.php/t-177029-p-5.html ). |
| Netflix AV1 FGS rollout | https://ibc.org/content-management/news/netflix-rolls-out-av1-film-grain-synthesis-for-classic-movies/22018 | 9 July 2025 | n/a | n/a | n/a | 36 percent average bitrate reduction at 1080p and above over about 300 grainy titles; about 10 percent below 1080p. No public tool. AFGS1 standalone spec ( https://aomediacodec.github.io/afgs1-spec , Jan 2024, Norkin/Netflix editor). |
| Neural Film Grain Rendering (GrainNet, Lesné, Gousseau, Ladjal, Newson, CGF 2025) | https://github.com/Gwilherm-LESNE/Neural_Film_Grain_Rendering | 2025, 16 commits | "All rights reserved, academic research use only" | Light network; CUDA; `edit.py -i image -gs 0.01..0.8`; `video.py` exists but undocumented | conda Python 3.9, torch >= 1.12 | Realistic Boolean-model grain learned into a small net with a grain-size knob. Licence blocks anything but research. Newson's classical GPU renderer https://github.com/alasdairnewson/film_grain_rendering_gpu is the reference look (licence **unverified**). |
| PGNM (Parametric Gaussian Noise Mixer) | https://arxiv.org/abs/2610.39868 , https://github.com/miya9756/pgnm | 29-31 Oct 2026 | CC BY-NC-ND 4.0 | 10 ms per 1080p frame on GPU; numpy/numba, no neural net | `pip install -e .` | Fits a correlated-noise plus intensity-lookup model from clean/noisy pairs, then renders. Exactly the "measure my real grain, re-synthesise it" idea, but no documented fit-your-own or video API, and ND licence forbids sharing modified versions. |
| Style-FG / StyleBasedFilmGrain (InterDigital, ACM TOMM 2025) | https://github.com/InterDigitalInc/StyleBasedFilmGrain | 4 commits | none shown | n/a | n/a | README: "currently under construction", no weights, no instructions. |
| FGA-NN (InterDigital, June 2025) | https://arxiv.org/abs/2506.14350 | 17 June 2025 | n/a | n/a | n/a | Estimates FGC-SEI grain parameters from grainy video with a net. No code found. |
| AbsoluteDegradation grain operator | https://github.com/TytanMikJas/AbsoluteDegradation | 2026 | MIT | CPU only, no torch | `uv sync` or pip, download 40 MB blue-noise basis | Its "film grain (signal-dependent, blue-noise)" operator is a free, physically-motivated grain synthesiser that takes intensity into account. Built to degrade clean video for training; usable as a grain generator. |
| FFmpeg 9 | changelog above | 2026 | LGPL | CPU | ships | Nothing new for grain: still `noise` (uniform/temporal flags), `grainextract`/`grainmerge` are not in the 9.0 filter list; `libplacebo` filter docs show tone mapping and color adjustment but no film grain section. |

### Why "AV1 film grain synthesis gave no size benefit" and whether 3.x/4.x changes that

The size benefit of FGS comes from denoising the source before encoding. The pipeline already removes grain with MDegrain and adds back a small synthetic layer, so the encoder was never fighting real grain; FGS could only save the bits of the synthetic noise 7, which is small. Nothing in 3.x or 4.x changes that arithmetic. What 4.x adds is control (timed tables, per-picture events, adaptive block size, `--ac-bias` for grain retention), not a better grain model: the AR model is still lag 3 and 32x32 blocks, which reproduces fine, high-frequency camera-sensor-like grain. 8mm grain scanned at 1080p has blobs several pixels wide; a lag-3 process cannot make that, and forum experience says chunky source grain "comes out looking fine" ( https://dev.to/masonwritescode/turn-on-av1-film-grain-synthesis-and-measure-what-it-saves-on-your-own-footage-37bb , Doom9 2022 https://forum.doom9.org/archive/index.php/t-184502.html ). Grain also depends on the player applying it; dav1d exposes `apply_grain` as a choice and hardware paths add it in a separate post-processor ( https://code.videolan.org/videolan/dav1d/-/merge_requests/1292 , https://lore.kernel.org/20230412115652.403949-12-benjamin.gaignard@collabora.com/ ), so some devices will show a waxy denoised image. Baked-in grain shows the same on every screen.

### Verdict

Nothing beats "denoise + add noise" as an architecture, and AV1 FGS is still not the main path for 8mm (no size benefit for this pipeline, wrong grain size, playback dependent). What is weak is the noise itself: a flat strength-7 noise is uniform in intensity and white in frequency, while real 8mm grain is strongest in midtones, nearly absent in deep shadows and highlights, and has a spatial size. Three things make it look authentic, all cheap and classical: an intensity-dependent scaling curve (what AV1's scaling function and AbsoluteDegradation's operator both do), a blob size of 2 to 4 px at 1080p (low-pass the noise field or use Newson's Boolean model), and a touch of chroma grain lower than luma. The neural grain work of 2025-26 (GrainNet, Style-FG, FGA-NN, PGNM) confirms this model of grain but ships nothing with a usable licence and video API.

Confidence that signal-dependent, sized grain looks visibly more like film than noise 7: medium-high (70 percent). Confidence that any AV1 FGS setting beats baked-in grain for this material: low.

### The one experiment

One 10-second shot after MDegrain. Make four outputs: (A) current noise 7; (B) noise field Gaussian-blurred with sigma about 1.0 px, then scaled by a midtone bell (zero at Y below 16 and above 235, peak around Y 100 to 140), luma strength matched to A, chroma at a third; (C) AbsoluteDegradation's blue-noise grain operator at a matched strength; (D) SVT-AV1 4.3 with `film-grain=8`, `film-grain-denoise=0`, `adaptive-film-grain=1` on version A's clean input, played through dav1d with grain on. Compare A/B/C on the TV and the phone from normal distance, and check D on the actual TV to see if grain appears at all. Keep whichever of B or C wins; measure the AV1 file size of each to confirm grain cost at CRF 22.

---

## 4. Old film look modernization: HDR, dehaze, veil

| Name | Link | Date | License | Runs on 8 GB / CPU | Install path | Notes |
|---|---|---|---|---|---|---|
| HDRTVNet++ (SDR to HDR10) | https://github.com/xiaom233/HDRTVNet-plus | 2023-26 | MIT | Unknown VRAM | PyTorch, pretrained in `pretrained_models` | 16-bit outputs to HDR10 PQ. Trained on broadcast SDR/HDR pairs, not faded film. Family viewing is on SDR phones; an HDR master adds a tone-mapping step the viewer's device controls. Also HDRMovieformer (AAAI, https://github.com/XianWeiLee/HDRMovieformer ), LumaFlux (Apr 2026, diffusion transformer, too heavy for 8 GB, **unverified**). |
| MicroDehazeNet | https://huggingface.co/Vive-k-kumar/micro-dehaze-net | undated card | MIT | Yes: about 1M params, 6.55 GMACs at 512x512, ONNX export | PyTorch `model.py` + `pytorch_model.pth`, or ONNX | Trained on Haze4K synthetic haze. No quality metrics or sample images published; latency figures are estimates. |
| ED-Former | https://huggingface.co/chenjinrong/ED-Former | 2025 | check | 0.87M params, CUDA required by test script | PyTorch | Single-image dehazing transformer. |
| Hazedefy | https://arxiv.org/abs/2512.16609 | 18 Dec 2025 | n/a | CPU real-time (dark channel prior) | No code found | A tuned DCP pipeline with optional color balance. Nothing you cannot do with OpenCV. |
| LiBrA-Net (NeurIPS 2026) | https://arxiv.org/abs/2605.11508 | May 2026 | n/a | 6.12M params, 4K at 25 fps on one GPU | Anonymous review code only ( anonymous.4open.science ) | Real-time 4K video dehazing; no public release yet. |
| From Legacy to Contemporary | see section 2 | Oct 2026 | n/a | n/a | code missing | The one paper that frames "old footage to contemporary look" as a task. |

### Verdict

No. Dehazing nets and DCP variants model atmospheric scattering (transmission falls with depth); a faded film's veil is a flat base-fog plus lifted blacks that is the same at every depth, which is what the current "light" stage (black-point lift plus contrast) already removes. Nothing in this group claims skin-tone preservation, none is trained on film, and HDR output is a mismatch for the audience. The only classical refinement worth a line: estimate the veil per shot as the dark-channel floor (the 0.5th percentile of min(R,G,B) over flat regions) and use it as the black-point target instead of a fixed lift, which also removes a colour cast in the blacks (the blue-shadow fix is doing this partly already).

Confidence that any model here beats the current light stage on 1980s family film: high that it does not (80 percent).

### The one experiment (only if the veil estimate is attractive)

On five shots with visible fog, compare the fixed black-point lift with the per-shot dark-channel floor. Judge blacks and faces. If equal, leave the stage alone.

---

## Recommendations in order

1. **Grain (do first, cheapest, most likely to show):** replace flat noise 7 with signal-dependent, 2 to 4 px grain (section 3 experiment, versions B and C). Keep baking it in. Leave AV1 FGS off; revisit only if the target TV is known to apply grain and the source grain is retained end to end.
2. **Color (second):** try reel-to-reference grading, classical Reinhard first, VideoColorGrading second if the classical one is not enough. Keep the warm LUT as a fallback for reels without a good reference frame. Switch LUT sets only to a verified permissive one (G'MIC Film-Luts MIT or the CC0 PictureFX Ektachrome) if the current LUT's licence is unclear.
3. **Deflicker (third, one evening):** test deflicker-fusion on the single worst local-flicker shot. Keep the 4x4 tile deflicker as the default regardless; it is already better than the field.
4. **Old film look / HDR / dehaze:** nothing to adopt.

## Things I could not verify

- VideoColorGrading peak VRAM on an 8 GB card, and whether the Kijai nodes export the 16^3 LUT to a .cube file.
- Whether `--fgs-table` is reachable from the SvtAv1EncApp CLI or ffmpeg's libsvtav1 wrapper (Parameters.md says library interface only).
- Whether common Windows ffmpeg 9 builds include the ONNX Runtime DNN backend.
- File-level licences inside the LUT collections (read from repo descriptions and listing snippets only).
- Any 2025-26 Doom9/VideoHelp consensus specific to 8mm and AV1 FGS; the relevant threads found are from 2022 and July 2026 (the latter about AviSynth DeFlicker and manual level fixing).
- Code for "From Legacy to Contemporary" (arXiv 2610.26391): link broken, GitHub user 404.

## Sources (all checked 2026-12-05)

- https://github.com/verysilentco/deflicker-fusion
- https://docs.comfy.org/built-in-nodes/VideoDeflicker
- https://arxiv.org/abs/2605.21079 and https://github.com/ZhiyiZZhou/VDFP
- https://github.com/ChenyangLEI/All-In-One-Deflicker
- https://arxiv.org/abs/2403.06243 (BlazeBVD, no code)
- https://arxiv.org/abs/2607.21219 , https://arxiv.org/html/2607.21219 , https://github.com/TytanMikJas/DART-Degradation-Aware-Recurrent-Transformer
- https://arxiv.org/abs/2607.02131 , https://github.com/TytanMikJas/AbsoluteDegradation
- https://github.com/wscffaa/MgfrOFR , https://github.com/MaoAYD/MambaOFR
- https://raw.githubusercontent.com/FFmpeg/FFmpeg/release/9.0/Changelog
- https://raw.githubusercontent.com/FFmpeg/FFmpeg/release/9.0/libavfilter/vf_deflicker.c
- https://go.mail-archive.com/ffmpeg-devel@ffmpeg.org/msg187377.html (ONNX backend options)
- https://github.com/pinterf/Deflicker , http://avisynth.org.ru/deflicker/deflicker.html
- https://forum.doom9.org/archive/index.php/t-187031.html (July 2026)
- https://github.com/seunghyuns98/VideoColorGrading , https://arxiv.org/html/2508.00548v1 , https://github.com/kijai/ComfyUI-VideoColorGrading , https://huggingface.co/Kijai/VCG_comfy/tree/main
- https://arxiv.org/abs/2606.01638 , https://github.com/Jinwon-Ko/CanonCGT
- https://arxiv.org/abs/2610.26391
- https://github.com/fabiocolor/experimental-film-restoration-ml
- https://github.com/mahmoudnafifi/mixedillWB (LICENSE.md: CC BY-NC-SA 4.0), https://github.com/birdortyedi/DeNIM , https://arxiv.org/abs/2504.05623
- https://pypi.org/project/ColorTransferLib/ , https://github.com/dstein64/colortrans
- https://github.com/YahiaAngelo/Film-Luts , https://editor-hub.com/assets/luts/film-emulation , https://freshluts.com/luts/2152 , https://github.com/monoproxy/m-mode-luts , https://github.com/peva3/EmulsionPresets , https://github.com/Mark-Rouleau/Film-Emulations
- https://raw.githubusercontent.com/AOMediaCodec/SVT-AV1/master/CHANGELOG.md , .../Docs/Parameters.md , .../Docs/Appendix-Film-Grain-Synthesis.md
- https://github.com/rust-av/grav1synth , https://docs.rs/crate/av1-grain/latest
- https://ibc.org/content-management/news/netflix-rolls-out-av1-film-grain-synthesis-for-classic-movies/22018 , https://aomediacodec.github.io/afgs1-spec
- https://github.com/Gwilherm-LESNE/Neural_Film_Grain_Rendering , https://arxiv.org/abs/2610.39868 , https://github.com/miya9756/pgnm , https://github.com/InterDigitalInc/StyleBasedFilmGrain , https://arxiv.org/abs/2506.14350
- https://forum.doom9.org/archive/index.php/t-184502.html , https://dev.to/masonwritescode/turn-on-av1-film-grain-synthesis-and-measure-what-it-saves-on-your-own-footage-37bb , https://code.videolan.org/videolan/dav1d/-/merge_requests/1292
- https://github.com/xiaom233/HDRTVNet-plus , https://huggingface.co/Vive-k-kumar/micro-dehaze-net , https://huggingface.co/chenjinrong/ED-Former , https://arxiv.org/abs/2512.16609 , https://arxiv.org/abs/2605.11508

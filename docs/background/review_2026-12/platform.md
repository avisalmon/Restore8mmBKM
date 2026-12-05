# Platform and workflow upgrades for the 8mm restoration pipeline (research, 2026-12-05)

Scope: Windows 11, RTX 4060 Laptop 8 GB, Python 3.12, torch 2.6 cu124, FFmpeg (Gyan), AviSynth+ 3.7.5, SVT-AV1, per-shot processing through file-based subprocess runners.

Everything below was checked on the web today. Where a page did not give a date, year or number, it says so. "Unverified" means I found the claim but could not confirm it on a primary page.

Verdict scale: **worth doing** / **maybe** / **not now**.

---

## 1. Platform

### 1.1 PyTorch, CUDA, driver

| Item | Status found | Source |
|---|---|---|
| Current stable PyTorch | 2.15.0, released 2026-10-28. Needs Python >= 3.11 (3.12 wheel exists: `torch-2.15.0-cp312-cp312-win_amd64.whl`). | [PyPI torch](https://pypi.org/project/torch/), [GitHub releases](https://github.com/pytorch/pytorch/releases) |
| CUDA in the wheels | 2.15 default wheel is CUDA 13.2, with CUDA 13.4 as the alternate. CUDA 13.0 became the PyPI default at 2.11 (post dated 2026-03-11). **2.14 is the last release with any CUDA 12.x wheel**; from 2.15 CUDA 12.6 is build-from-source only. | [Transition to CUDA 13.0 (2.11)](https://dev-discuss.pytorch.org/t/transitioning-pypi-cuda-wheels-to-cuda-13-0-as-the-stable-release-2-11/3325), [CUDA 12.6 dropped at 2.15](https://dev-discuss.pytorch.org/t/notice-cuda-12-6-wheels-will-no-longer-be-published-from-pytorch-2-15-drops-maxwell-pascal-volta/3432), [CUDA 13.2 introduced at 2.12](https://dev-discuss.pytorch.org/t/introducing-cuda-13-2-and-deprecating-cuda-12-8-release-2-12/3337) |
| Driver needed for CUDA 13.x | 580 branch or newer. NVIDIA lists Linux 580.65.06 and marks Windows "N/A", so there is no exact Windows number in the notes. Since CUDA 13.0 the Windows driver is no longer bundled with the toolkit. | [CUDA 13.0 release notes](https://docs.nvidia.com/cuda/archive/13.0.0/cuda-toolkit-release-notes/), [minor version compatibility](https://docs.nvidia.com/deploy/cuda-compatibility/620/minor-version-compatibility.html) |
| Current GeForce driver | 621.24 WHQL, 2026-11-12 (third-party coverage; the nvidia.com notes page did not come up in search). Game Ready and Studio packages require Windows 11 from November 2026 (this PC is Windows 11, so no problem). | [Guru3D download](https://www.guru3d.com/download/copy-of-nvidia-geforce-62124-whql-driver-download/), [Guru3D on Windows 10 end](https://guru3d.com/story/nvidia-ends-windows-10-game-ready-driver-support-in-october-2026/) |
| torch.compile on Windows with an NVIDIA GPU | Works through the community Triton fork, now the official `triton-lang/triton-windows`. Latest `v3.9.0-windows.post30` (28 Oct, year not shown on page; pairs with torch 2.15). The old `woct0rdho/triton-windows` repo is archived (2026-02-18) but documents the pairings (torch 2.6 = Triton 3.2, 2.10 = 3.6) and the known Windows problems: 260-char path limit (enable long paths and reboot), fp8 only on sm_89 and newer (the 4060 is sm_89). | [triton-windows releases](https://github.com/triton-lang/triton-windows/releases), [old repo README](https://github.com/woct0rdho/triton-windows) |
| Real speed gain 2.6 -> 2.15 for RIFE / Real-ESRGAN / face models | **No benchmark found** comparing 2.6 and 2.15 on Ada for convolution inference. The 2.15 notes talk about Blackwell NVFP4 and Apple Silicon, nothing Ada-specific. One known 2.9 regression: conv3d bf16 memory, fixed by cuDNN 9.15+. FP8 helps matmul-heavy models, not the conv-heavy models in this pipeline. Expect single-digit percent from the framework alone. **Unverified either way; measure on one shot before and after.** | [PyTorch 2.15 notes](https://github.com/pytorch/pytorch/releases), [conv3d thread](https://discuss.pytorch.org/t/conv3d-runs-very-slow-in-fp16-and-bf16/223940) |

**Verdict: maybe (do it as housekeeping, not for speed).** Reasons: staying on 2.6 cu124 is fine for a while, but the whole ecosystem (TensorRT, ONNX Runtime, vs-mlrt) has moved to CUDA 13 and Python 3.11+. Upgrading torch to 2.15 cu13x is low effort (one pip line, driver 580+ already satisfied by 621.24) and keeps the door open to TensorRT-RTX and torch.compile. Do not expect speed from the upgrade alone. `torch.compile` with triton-windows is a real option now for the Real-ESRGAN / face models (mode="reduce-overhead" removes launch overhead on small tiles), but it adds a compile step per model and shape, and the gain on conv nets is usually 1.1x to 1.5x, not 2x (unverified for this GPU).

### 1.2 TensorRT / ONNX Runtime for RIFE and Real-ESRGAN

| Item | Status found | Source |
|---|---|---|
| TensorRT on Windows via pip | Yes. `pip install tensorrt-cu12` or `tensorrt-cu13`, Windows x64 wheels, Python 3.8 to 3.13 for 10.14. TensorRT 10.15.1 is the latest 10.x; 11.x docs exist (11.4). | [Install by pip](https://docs.nvidia.com/deeplearning/tensorrt/10.x.x/installing-tensorrt/install-pip.html), [10.x download](https://developer.nvidia.com/tensorrt/download/10x) |
| TensorRT for RTX (TensorRT-RTX) | New GeForce-oriented library: JIT engine build on the target GPU, small runtime, Windows WDDM supported. 1.4 is on PyPI (`pip install tensorrt-rtx`); 1.6 is the latest in the docs (adds CUDA 13.4; release date not shown). Default builds target Ampere and later, so Ada is in. | [1.4 notes](https://docs.nvidia.com/deeplearning/tensorrt-rtx/1.4/getting-started/release-notes-1/1.4.html), [1.6 notes](https://docs.nvidia.com/deeplearning/tensorrt-rtx/latest/getting-started/release-notes-1/1.6.html), [NVIDIA blog](https://developer.nvidia.com/blog/nvidia-tensorrt-for-rtx-introduces-an-optimized-inference-ai-library-on-windows/) |
| ONNX Runtime GPU on Windows | onnxruntime-gpu 1.27 to 1.30: CUDA 13.0 + cuDNN 9 (default) or CUDA 12.8 + cuDNN 9. `pip install onnxruntime-gpu[cuda,cudnn]` pulls the DLLs; call `preload_dlls()` or import torch first. | [CUDA EP docs](https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html) |
| vs-mlrt (VapourSynth, the reference packaged runtime) | v15.16 (26 Mar 2026): TensorRT 10.16, TensorRT-RTX 1.4, CUDA 13.2, Windows bundle `vsmlrt-windows-x64-cuda.v15.16.7z`. Pre-releases v16.x track TensorRT 11.x. Models: RIFE (v4.0 to v4.10 in the wiki package, newer in later packs), RealESRGANv2/v3, Real-CUGAN, DPIR, SCUNet, waifu2x, ArtCNN. RIFE runs on TRT and ORT-CUDA, not on ncnn-Vulkan (gridsample). Wiki benchmark, RTX 3090, 1920x1088, RIFE v4.4 fp16: ORT-CUDA 53.6 fps, TRT 71.3 fps (1.3x, and 1/3 the VRAM). | [vs-mlrt releases](https://github.com/AmusementClub/vs-mlrt/releases), [RIFE wiki](https://github.com/AmusementClub/vs-mlrt/wiki/RIFE), [README](https://github.com/AmusementClub/vs-mlrt) |
| avs-mlrt (AviSynth+ port) | Exists (Asd-g/avs-mlrt) but only `mlrt_ort`, `mlrt_ov`, `mlrt_ncnn` backends, **no TensorRT**, built against ncnn 2023-10-27, and a Doom9 reply says RIFE is "not currently" available in it (date of reply not shown). | [avs-mlrt releases](https://github.com/Asd-g/avs-mlrt/releases/), [Doom9 thread](https://forum.doom9.org/archive/index.php/t-184768.html) |
| HolyWu/vs-rife (PyTorch + Torch-TensorRT, VapourSynth) | v5.7.0 (09 Feb, year not shown; torch 2.10). Windows build officially supported since v5.2.0. RIFE 4.25 default, 4.26 heavy available, TRT dynamic shapes. | [vs-rife releases](https://github.com/HolyWu/vs-rife/releases) |
| rife-ncnn-vulkan | Upstream nihui: last release 2022-10-29. styler00dollar's VapourSynth fork carries RIFE 4.25 heavy. TNTwise's REAL Video Enhancer was archived 2026-07-13. | [nihui releases](https://github.com/nihui/rife-ncnn-vulkan/releases), [styler00dollar fork](https://github.com/styler00dollar/VapourSynth-RIFE-ncnn-Vulkan/releases), [REAL Video Enhancer](https://github.com/TNTwise/REAL-Video-Enhancer) |
| Real-ESRGAN TensorRT benchmark on a 4060 | Not found. vs-mlrt publishes 3090/4090 FPS tables only. ComfyUI-Upscaler-Tensorrt confirms the Windows path (ESRGAN architecture only, ONNX export is RAM-hungry). | [ComfyUI-Upscaler-Tensorrt](https://github.com/yuvraj108c/ComfyUI-Upscaler-Tensorrt) |

**Verdict: worth doing for RIFE and Real-ESRGAN, as an ONNX -> TensorRT path inside the existing Python runners (not through AviSynth+).** Reasons: the Windows tooling is now plain pip (tensorrt-cu13 or tensorrt-rtx, onnxruntime-gpu). The one published apples-to-apples number is 1.3x over ORT-CUDA for RIFE at 1080p, so the honest expectation against PyTorch eager fp16 is 1.5x to 3x, not 5x (the 5x stories are against fp32 eager or ncnn). The bigger practical win on an 8 GB laptop is VRAM: TRT RIFE used 626 MB vs 1771 MB for ORT-CUDA, which lets two streams run. The AviSynth+ route is a dead end for RIFE (avs-mlrt has no TRT and no RIFE); the pipeline already drives models from Python subprocess runners, so export each model to ONNX once, build an engine per resolution class (8mm scans are a handful of sizes), cache the engine, and keep the PyTorch path as fallback. Face restoration models (GFPGAN / CodeFormer style) are harder to export cleanly; leave them in PyTorch.

### 1.3 FFmpeg 8.x / 9.x

| Item | Status found | Source |
|---|---|---|
| Releases | 8.0 "Huffman" 2025-08-22; 9.0 "Lei" 2026-08-04; 9.1 "Gauss" 2026-11-20 (branch cut from master 2026-06-26). Gyan offers 9.1 release-full and a 2026-12-03 git build. | [ffmpeg.org download](https://ffmpeg.org/download.html), [Gyan builds](https://www.gyan.dev/ffmpeg/builds/), [Phoronix 9.0](https://phoronix.com/news/FFmpeg-9.0-Released) |
| 8.0 items relevant to restoration | Vulkan AV1 encoder, Vulkan FFv1 encode/decode (good lossless intermediate), `colordetect`, `pad_cuda`, `scale_d3d11`, Whisper filter. | [LWN](https://lwn.net/Articles/1034813), [linuxiac](https://linuxiac.com/ffmpeg-8-0-arrives-with-whisper-filter-vulkan-encoders) |
| 9.0 items | ONNX Runtime backend for `dnn_processing` (GPU execution provider), `transpose_cuda`, `v360_vulkan`, animated WebP, removal of pre-11.1 NVENC SDK and deprecated NVENC options (check your `av1_nvenc` flags). | [Changelog release/9.1](https://github.com/FFmpeg/FFmpeg/blob/release/9.1/Changelog) |
| 9.1 items | **`vf_fruc_vulkan`: NVIDIA optical-flow frame interpolation** through `VK_NV_optical_flow` (Ampere and newer, so the 4060 qualifies; Windows 10+ supported, not WSL). Also D3D12 DirectML zero-copy for the ORT DNN backend, `gainmap`, `latticepal`, NVDEC CUARRAY hwaccels, AMF filters (AMD only). | [Phoronix 9.1](https://phoronix.com/news/FFmpeg-9.1-Released), [TechPowerUp](https://www.techpowerup.com/352206/nvidia-gpu-frame-interpolation-support-lands-in-ffmpeg), [Guru3D](https://www.guru3d.com/story/ffmpeg-adds-nvidia-gpu-frame-interpolation-through-vulkan-for-rtx-30-rtx-40-and-rtx-50/) |
| Does the Gyan build enable `libonnxruntime`? | **Unverified.** The Gyan page lists vulkan, libplacebo, whisper, libsvtav1, but does not mention onnxruntime. Check with `ffmpeg -hide_banner -buildconf | findstr onnxruntime`. | [Gyan builds](https://www.gyan.dev/ffmpeg/builds/) |

**Verdict: worth doing (upgrade to 9.1), with `fruc_vulkan` as a cheap experiment.** Reasons: the upgrade is a download. `fruc_vulkan` is hardware optical-flow interpolation, lower quality than RIFE on hard motion but near free in GPU time; it could serve as the "preview" or "viewing tier" frame-rate conversion for 16 or 18 fps 8mm to 48 or 50 fps, keeping RIFE for the archival tier. Test on a shot with pans and a shot with a running child; mark the result in the recipe. Check the NVENC option removal before the first encode with 9.x.

### 1.4 SVT-AV1 3.x and 4.x

| Version | Date | What changed that matters here | Source |
|---|---|---|---|
| 3.0.0 | 2025-02-18 | API refresh (breaking), presets capped at M10, fast-decode 1/2 cheaper, SVT-AV1-PSY perceptual features folded into tune 0, avif mode. | [CHANGELOG](https://gitlab.com/AOMediaCodec/SVT-AV1/-/raw/master/CHANGELOG.md) |
| 3.1.0 | 2025-07-24 | Variance boost ported from PSY (helps dark, grainy 8mm), `--chroma-qm-min/max`, RA speedups at equal quality. | same |
| 4.0.0 | 2026-01-13 | API breaking again (tune is an enum), adaptive film grain toggle, IQ tune, AC bias, quarter-step CRF, `--scm 3`. GStreamer plugin removed. | same, [Phoronix 4.0](https://phoronix.com/news/SVT-AV1-4.0) |
| 4.2 | 2026-07-14 | TUNE-VMAF (about 15% VMAF BD-rate, tiny PSNR loss), `--cqp`, single-thread mode. | same |
| 4.3 | 2026-11-01 | About 5-8% better cycle efficiency and 10-11% lower multi-thread run time, timed film-grain tables (`--fgs-table`) and per-picture grain parameters via a FILM_GRAIN_EVENT API, stricter config validation (old flags may now error). | same, [Arch package 4.3.0](https://archlinux.org/packages/extra-testing/x86_64/svt-av1) |

Which SVT-AV1 version Gyan's FFmpeg 9.1 release-full links is **unverified** (the page does not say; check `ffmpeg -h encoder=libsvtav1` or the banner). The PSY fork (psy-ex/svt-av1-psy) was archived 2026-02-12 because its features went upstream.

**Verdict: worth doing (move to 4.x), small effort, re-test flags.** Reasons: 4.x gives you upstream variance boost, adaptive film grain and IQ tune, which is exactly the toolbox for scanned film with real grain; 4.3's stricter validation and the enum tune mean the current command line may fail or change meaning, so re-run the recipe tests. Film grain synthesis (`--film-grain` plus the new tables) is the one feature that can cut archival bitrate a lot on 8mm; try it on one reel and compare by eye, since grain synthesis can look synthetic.

### 1.5 NVENC AV1 for a viewing tier

| Item | Status found | Source |
|---|---|---|
| Independent test (2023, RTX 4090 NVENC vs SVT-AV1, SSIMULACRA2) | SVT-AV1 preset 8 beat NVENC AV1 clearly, preset 6 more so; the author estimates preset 9 or 10 is roughly equal to hardware. NVENC AV1 beat Intel QSV AV1 by a small margin and beat x265 medium. | [Rosato](https://giannirosato.com/blog/post/nvenc-v-qsv/) |
| Academic (paper submitted 2025-11-24, work from ICCCN 2024) | Modern GPU encoders match software encoders "in real-time encoding scenarios"; RD performance barely changes between hardware generations, so the Ada NVENC in the 4060 is what you get. | [arXiv 2511.18686](https://arxiv.org/abs/2511.18686) |
| Practical settings seen in the field | `-c:v av1_nvenc -preset p7 -tune hq -rc-lookahead 48 -cq 20..35`, some add `-multipass fullres`. Uncontrolled forum comparisons only. | [Topaz community](https://community.topazlabs.com/t/nvenc-av1-output-quality/47683) |

**Verdict: worth doing for the viewing tier only.** Reasons: the viewing tier does not need the last 15% of bitrate efficiency, it needs to exist quickly. NVENC AV1 p7 at a generous CQ on a 4060 encodes 1080p at well over real time while the GPU is otherwise idle between model steps, and the quality at viewing bitrates is above x265 medium. Keep SVT-AV1 preset 4 to 6 with film grain for the archival tier. Note that NVENC has no film-grain synthesis, so give the viewing tier a slightly higher bitrate rather than denoising harder. No matched-settings NVENC-vs-SVT test on 8mm content exists; do one 2-minute A/B on your own footage.

---

## 2. Automatic video quality judge

### 2.1 No-reference metrics with code

| Tool | What it is | Fit for 8 GB / this task | Source |
|---|---|---|---|
| DOVER / DOVER-Mobile (ICCV 2023) | Technical + aesthetic branches, score 0 to 1. Mobile: 9.86M params, under 1.9 GB GPU, about 1.4 s per video on CPU. PLCC KoNViD-1k 0.883 (full) / 0.853 (mobile). ONNX export included. Last update Nov 2023. | Good: light, runs alongside the models. Trained on user-generated video, not restored film, so use it for ranking variants of the same shot, not as an absolute. | [GitHub](https://github.com/vqassessment/DOVER) |
| FasterVQA (TPAMI 2023) | 69 GMACs, 4x faster than FAST-VQA, PLCC KoNViD-1k 0.864, score 0 to 1. Code is torch 1.10 era (needs a compatibility pass). | Good as a second opinion; cheap. | [GitHub](https://github.com/VQAssessment/FAST-VQA-and-FasterVQA) |
| Q-Align / OneAlign (ICML 2024) | LMM (mPLUG-Owl2 base) that rates image and video quality with text levels; video scoring supported. Base model is about 8B parameters (**size unverified on the model card**), so fp16 does not fit 8 GB; needs 4-bit or CPU offload. | Maybe, only quantized. | [GitHub](https://github.com/Q-Future/Q-Align), [HF](https://huggingface.co/q-future/one-align) |
| Compare2Score (NeurIPS 2024) | Pairwise-trained LMM IQA, inference against anchors; wrapped in pyiqa with 4-bit and 8-bit modes. Images only. | Maybe, frame-level pairwise. | [GitHub](https://github.com/Q-Future/Compare2Score), [pyiqa](https://iqa-pytorch.readthedocs.io/en/latest/autoapi/pyiqa/archs/compare2score_arch/index.html) |
| VQAScore (t2v_metrics) | Measures text-to-visual alignment, **not perceptual quality**. Needs 40 GB GPUs for most variants. | Not relevant. | [GitHub](https://github.com/linzhiqiu/t2v_metrics) |
| VQAThinker (AAAI 2026), PreResQ-R1 (2025-11), W2S-VQA (CVPR 2026), LMM-PVQA, Q-CLIP, FGSVQA (2026-05), VersusQ (2026-05, pairwise) | Reasoning or VLM-based VQA models; code links exist for VQAThinker and PreResQ-R1, W2S-VQA says "coming". Weights sizes not confirmed; most are 7B-class VLMs. | Not now: too new, too big for 8 GB without quantization, and all trained on UGC/AIGC, not restored film. | [VQAThinker](https://github.com/clh124/VQAThinker), [PreResQ-R1 code](https://github.com/DanceSkyCode/General-Visual-Quality-RL), [W2S-VQA paper](https://openaccess.thecvf.com/content/CVPR2026/papers/Cao_Generalizable_Video_Quality_Assessment_via_Weak-to-Strong_Learning_CVPR_2026_paper.pdf), [VersusQ](https://arxiv.org/html/2605.21130) |

### 2.2 Can a VLM compare two versions of a clip and name artifacts?

| Evidence | What it says | Source |
|---|---|---|
| Q-Bench-Video (CVPR 2025) | 17 LMMs tested, including proprietary ones, on technical, aesthetic, temporal distortions and on video-pair comparison. Result: "foundational understanding" but "incomplete and imprecise", a notable gap to humans, worst on open-ended questions. | [arXiv 2409.20063](https://arxiv.org/abs/2409.20063), [GitHub](https://github.com/Q-Future/Q-Bench-Video) |
| CP-LLM (2025) | MLLMs are insensitive to small distortions; Gemini and GPT tend to read artifacts as intended style and rate them high. Proposes a pixel-level encoder next to the context encoder. Code not found. | [arXiv 2505.16025](https://arxiv.org/abs/2505.16025) |
| FVScore (2026-11) | On 150 pairs (text-to-video evaluation, 3-way win/tie/loss) Gemini 3.1 Pro agreed with the human majority 79.0% vs 80.0% leave-one-out human agreement. Small sample, not restoration. | [arXiv 2611.22673](https://arxiv.org/pdf/2611.22673) |
| WebMedia 2026 paper on zero-shot VLM judges for compressed video (**details unverified, seen only in a search snippet**) | Frontier VLMs (Claude Opus 4.8, GPT-5.5, Gemini 3.5 Flash) judging matched frame crops beat PSNR/SSIM/LPIPS. | [SBC WebMedia](https://sol.sbc.org.br/index.php/webmedia/article/download/46086/45845/) |
| CVBench / VComp (2025, updated 2026-03) | 600K pairwise comparisons, 1.7M human judgments on generated video; an LMM-based pairwise metric. | [Cardiff repository](https://orca.cardiff.ac.uk/id/eprint/185727) |

Reading of the evidence: frontier VLMs are reliable at **pairwise** judgments on **matched, magnified crops** of the same frame, and unreliable at absolute scores or at subtle full-frame artifacts. Temporal artifacts (flicker, shimmer) are the weak spot because the model sees a handful of frames; nobody has published a flicker-specific benchmark. Waxy faces and halos are spatial and are the kind of thing a crop-level pairwise prompt catches well.

### 2.3 "LLM in the loop" tuning of restoration

| Work | What it does | Code | Source |
|---|---|---|---|
| MoA-VR (2025-10) | Video restoration agents: VLM degradation identifier, GPT-4 router, VQA module (InternLM-8B fine-tuned on Res-VQ, 2,000 restored videos with MOS) reaching SRCC 0.9165 on restored video. Closed loop: reroutes when a step fails. Chooses tools, does not tune parameters. | Not found | [arXiv 2510.08508](https://arxiv.org/html/2510.08508) |
| VQ-Jarvis (2026-03) | Retrieval-augmented video restoration agent; judge trained on VSR-Compare, 20K pairs, 7 degradations, 11 operators; greedy step-by-step search for hard videos. | Not found | [arXiv 2603.22998](https://arxiv.org/abs/2603.22998) |
| AgenticIR (ICLR 2025) | Image agent: perceive, schedule, execute, reflect, reschedule, with a VLM looking at results. | Yes | [GitHub](https://github.com/Kaiwen-Zhu/AgenticIR), [paper](https://arxiv.org/abs/2410.17809) |
| Restore-R1 (2025-12, rev 2026-04) | Lightweight image agent trained with an MLLM as the reward, no labels. | Not found | [arXiv 2512.18599](https://arxiv.org/abs/2512.18599) |
| OPERA (2026-05) | Image agent that jointly optimizes planning and tool execution, the closest to "tune the parameters". | Not checked | [arXiv 2605.22104](https://arxiv.org/pdf/2605.22104) |
| 4KAgent (2025-07), Hybrid Agents (CVPR 2026) | Image upscaling / restoration agents with VLM perception. | 4KAgent yes (not checked in detail) | [4KAgent](https://arxiv.org/html/2507.07105v1) |

Nothing published does "VLM tunes the knobs of a video restoration recipe and has code you can run tonight". The pieces do exist.

**Verdict: worth doing, as a bounded first version.** Reasons and shape:
1. Objective layer, free and local: DOVER-Mobile plus FasterVQA on each candidate render, plus your own cheap temporal statistics (per-frame mean luminance and flicker index, edge-energy ratio for over-sharpening, SSIM between consecutive denoised frames for shimmer). These rank candidates and gate the expensive step.
2. VLM layer, pairwise only: for the top two candidates, build a contact sheet per shot: the same 3 to 4 frames, side by side, with 2x crops of faces and of one high-contrast edge, plus a short temporal strip (same 8 consecutive frames stacked) so flicker shows as banding. Ask one question per artifact (waxy skin, halos, shimmer, flicker, lost grain texture) with a forced choice A / B / same and a one-line reason, as JSON. Pairwise forced choice is what the evidence says VLMs do well; absolute scores are what they do badly.
3. Tuning loop: coordinate descent over a small discrete grid per knob (denoise strength, sharpening, face restore on/off and blend weight, RIFE on/off), 3 to 5 candidates per shot class, judged by (1) then (2). Record the decision and the VLM's reason next to the recipe so a human can overrule.
4. Calibration: before trusting it, run 20 pairs that you judge yourself and measure agreement. If it is under about 75% on a class of artifact, drop that question. This is the step the papers keep showing is needed.

Cost: with images rather than video, a pair costs a few cents at any frontier model; a reel of 60 shots with 2 pairs each stays under a few dollars (estimate, unverified for current prices).

---

## 3. Scene and content understanding for per-shot decisions

| Need | Tool | Cost / fit | Source |
|---|---|---|---|
| Shot boundaries | PySceneDetect v0.7.3 (08 Nov, year not shown; Python 3.10+; `detect-adaptive` handles 8mm flicker better than plain content). TransNetV2 if you want a learned detector (2020, weights included). | CPU, real time or faster at 240p. | [PySceneDetect releases](https://github.com/Breakthrough/PySceneDetect/releases), [TransNetV2 paper](https://arxiv.org/pdf/2008.04838) |
| Face count and face size per shot | YuNet (OpenCV model zoo, anchor-free, millisecond CPU inference). SCRFD if YuNet misses small or blurred faces (about 10x slower, more accurate). Sample 1 frame per second per shot, take the median face count and the largest face box relative to frame height. | CPU, seconds per reel. | [YuNet on HF](https://huggingface.co/opencv/face_detection_yunet/blob/main/README.md), [uniface model table](https://yakhyo.github.io/uniface/models/) |
| Shot scale (close-up / medium / wide) | CineScale CNN (9 classes, notebook and weights; one blog reports poor results on historical film, so verify), VideoMAE fine-tuned on MovieShots (5 classes, HF, heavier), LWSRNet (lightweight, code on GitHub). In practice "largest face box / frame height" from YuNet already gives you close-up vs not, which is the only split that matters for the face-restore decision. | GPU small or CPU slow for VideoMAE; rules on face boxes are free. | [CineScale](https://cinescale.github.io/shotscale), [VideoMAE MovieShots](https://huggingface.co/gullalc/videomae-base-finetuned-kinetics-movieshots-scale), [LWSRNet paper](https://www.nature.com/articles/s41598-023-43281-w.pdf) |
| Motion magnitude | No packaged tool found; build it: downscale to 240p, Farneback optical flow or mean absolute frame difference per shot, report median and 90th percentile. Use it to pick the RIFE model (lite for calm shots, heavy for pans) and to skip temporal denoise on very fast shots. (**Approach is standard practice, not sourced.**) | CPU, fast. | (none) |
| Exposure / damage flags | FFmpeg `signalstats` (YAVG, YDIF) and 8.0's `colordetect`; a per-shot flag for dark or faded shots to pick the color recipe. | Free in the existing FFmpeg pass. | [FFmpeg 8.0 notes](https://lwn.net/Articles/1034813) |

**Verdict: worth doing, highest return per hour of anything here.** Reasons: a reel of 8mm is mostly wide shots of landscapes, streets and groups; face restoration on those is wasted GPU time and the main source of waxy faces (small faces get hallucinated). Rule set for v1: run face restoration only when median face count is 1 to 3 and the largest face is over about 12% of frame height; run the heavy RIFE only when motion is above a threshold; skip upscaling beyond 2x on shots whose sharpness metric says the scan is soft anyway. All of this runs on CPU in a minute per reel and can save hours on the GPU. Store the per-shot features in the shot manifest so the judge in section 2 can read them too.

---

## 4. Audio (Super 8 magnetic stripe)

| Problem | Best open tools found | Fit for 8 GB / CPU | Source |
|---|---|---|---|
| Wow and flutter | **pyaudiorestoration** (GPL-2, Python 3.11 recommended, Windows-oriented install, GUI tools, optional CUDA): wow/flutter removal, speed matching to hum frequency, dropout healing, spectral expander. 129 stars, 21 open issues; last update date not shown. It is the only open tool found. No neural wow/flutter corrector with open code exists (only tape emulation work from 2023). Commercial references: Celemony Capstan, iZotope RX Wow & Flutter module (not batchable). | CPU fine. GUI-driven, so not a pipeline step; run per reel by hand. | [pyaudiorestoration](https://github.com/HENDRIX-ZT2/pyaudiorestoration), [Capstan](https://Services.Celemony.com/en/capstan), [RX docs](https://s3.amazonaws.com/izotopedownloads/docs/rx9/en/wow-and-flutter/index.html) |
| Hum (50 Hz and harmonics) | No maintained open "dehum" CLI found. Do it in SciPy: `iirnotch` cascade at 50, 100, 150 ... Hz with Q 2 to 10 (Audacity's own guidance), or FFmpeg `bandreject`. Measure the actual hum frequency first (projectors ran off-speed, so it may be 48 or 52 Hz); pyaudiorestoration's speed-to-hum matching does this in reverse. ZapLine (mne-denoise) exists but targets EEG. | CPU, trivial. | [Audacity notch](https://manual.audacityteam.org/man/notch_filter.html), [ZapLine](https://mne.tools/mne-denoise/_sources/auto_examples/zapline/plot_01_basic_usage.rst.txt) |
| Hiss (broadband, non-speech) | **noisereduce v3** (MIT, spectral gating, stationary and non-stationary modes, torch backend optional). FFmpeg `afftdn` and `anlmdn` as the zero-dependency option. These preserve ambience and music, which the speech models do not. | CPU, real time. | [noisereduce](https://github.com/timsainb/noisereduce) |
| Speech on the stripe | **DeepFilterNet** (DF3; MIT or Apache-2.0; Windows supported; real-time on CPU; `pip install deepfilternet`, 48 kHz full band). Resemble Enhance (MIT, 44.1 kHz speech denoise + bandwidth extension; heavier). VoiceFixer (older). Risk: all are trained on clean modern speech and will remove room tone and music; use on a speech-only stem or blend. | DeepFilterNet CPU; Resemble Enhance wants a GPU, 8 GB is fine. | [DeepFilterNet](https://github.com/Rikorose/DeepFilterNet), [Resemble Enhance](https://github.com/resemble-ai/resemble-enhance) |
| Singing / vocals | Smule Renaissance Small (2025-10, 10.4M params, MIT, 10.5x real time on a phone CPU; weights and code on HF). | CPU. | [HF model](https://huggingface.co/smulelabs/Smule-Renaissance-Small), [paper](https://arxiv.org/abs/2510.21659) |
| Music, general mastering | SonicMaster (ICML 2026, Apache-2.0, text-controlled restoration and mastering: dereverb, declip, tonal balance, stereo). Apollo (music, MP3-damage restoration, CC BY-SA, chunked inference for memory). Neither lists hum or hiss as a training degradation. | GPU, sizes not stated; Apollo has a chunk mode for small VRAM. | [SonicMaster GitHub](https://github.com/AMAAI-Lab/SonicMaster), [weights](https://huggingface.co/amaai-lab/SonicMaster), [Apollo](https://github.com/JusperLee/Apollo) |

**Verdict: maybe (small, classical chain now; neural tools only for speech stems).** Reasons: most reels are silent, so this is a side path. The chain that fits a pipeline is all classical and CPU: measure hum frequency, notch cascade, noisereduce or `afftdn` for hiss, a gentle high-shelf, loudness normalize (`loudnorm`). Wow and flutter is the one thing that needs a dedicated tool and the only open one (pyaudiorestoration) is a GUI; budget a manual pass per sound reel or accept the wobble. DeepFilterNet is worth wiring in as an optional "speech" preset because it is one pip install and runs on CPU.

---

## Top 5 by impact per effort

1. **Per-shot content gates (section 3).** CPU-only, a day of work, saves hours of GPU per reel and removes the biggest source of waxy faces by not running face restoration on wide shots. Tools: PySceneDetect 0.7.3, YuNet, frame-difference motion, `signalstats`.
2. **FFmpeg 9.1 + SVT-AV1 4.x + NVENC AV1 viewing tier (sections 1.3 to 1.5).** Downloads and flag changes. Gains: 4.3's 5-8% efficiency and 10% faster encodes, film grain tables and variance boost for the archival tier, a near-free viewing tier on NVENC, and `fruc_vulkan` as a cheap interpolation for previews. Re-test the recipe because 4.x validates flags strictly and 9.0 removed old NVENC options.
3. **Pairwise VLM judge with an objective pre-filter (section 2).** Two to three days. DOVER-Mobile and FasterVQA rank candidates locally; a frontier VLM does forced-choice A/B on crops and temporal strips, JSON out; calibrate on 20 human-judged pairs first. This is what turns "tune by hand" into "tune while I sleep".
4. **TensorRT (or TensorRT-RTX) for RIFE and Real-ESRGAN inside the Python runners (section 1.2).** Two to four days including ONNX export and engine caching per resolution class. Honest expectation 1.5x to 3x over PyTorch eager fp16 and a large VRAM cut (published: TRT 626 MB vs ORT 1771 MB for RIFE 1080p), which matters more on 8 GB than the raw speed. Not through AviSynth+ (avs-mlrt has no TRT and no RIFE).
5. **torch 2.15 cu13x + triton-windows 3.9 (section 1.1).** Half a day. Mostly housekeeping that the rest of the ecosystem now assumes (CUDA 13, Python 3.11+, cuDNN 9, driver 580+ which 621.24 satisfies). `torch.compile` becomes available for the face models; expect modest gains and measure.

Not now: FP8 for the conv models (no benefit for conv nets, unverified for Ada anyway), 7B-class open VQA models on 8 GB (quantization headaches, trained on UGC not film), neural wow/flutter (nothing open exists), rife-ncnn-vulkan (upstream frozen since 2022, no RIFE 4.2x there, slower than TRT).

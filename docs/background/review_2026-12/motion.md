# Motion-related advances for 8mm restoration, as of 2026-12-05

Scope: (a) dust, dirt and scratch removal, (b) frame interpolation, (c) stabilization, gate weave and border recovery, (d) anything that replaces several stages at once. Target machine: RTX 4060 Laptop 8 GB, Windows 11, Python 3.12, torch 2.6 cu124 (upgradable). Source: 1080p 18 fps scans of 1970s-80s colour family film, processed per shot.

Everything below was checked against a live page on 2026-12-05 unless marked **unverified**. Speeds on the 4060 Laptop are my estimates from the published numbers and are marked as such. Nothing here was run.

Current pipeline, for reference: AviSynth RemoveDirt (Clense + RestoreMotionBlocks, no motion compensation) plus DeScratch, before denoise; Practical-RIFE 4.25 at 2x (18 to 36), per shot, about 14 s per 80 frames at 1728x1296; FFmpeg vid.stab smoothing 5, optzoom 0, moving black borders left in place; ProPainter border fill planned, not built.

---

## A. Dust, dirt and scratch removal

### A.1 Learned film-artifact removal with code (2025-2026)

| Name | Link | Date | License | 8 GB feasibility | Speed | Install path |
|---|---|---|---|---|---|---|
| DART (Degradation-Aware Recurrent Transformer), ACCV 2026 | https://github.com/TytanMikJas/DART-Degradation-Aware-Recurrent-Transformer , paper https://arxiv.org/abs/2607.21219 , weights https://huggingface.co/TytanMikJas/DART-Degradation-Aware-Recurrent-Transformer | Paper Jul 2026; code and weights v1.0.0 pushed 2026-10-25 (2 commits, 4 stars) | MIT (code and weights); RAFT BSD-3; SwinIR blocks Apache-2.0 | Likely yes with care. Paper measured 0.35 GB fp32 for a 7-frame 256x256 window on an A100. Our 1728x1296 frame has about 34x the pixels, so roughly 12 GB fp32 if memory scales linearly; fp16 or `--chunk-size 5` or tiling would be needed. **Estimate, unverified.** | 29.5 FPS at 256x256 fp32 on A100, so about 0.9 FPS at our size on an A100 and plausibly 3 to 8 s per frame on the 4060 Laptop. **Estimate, unverified.** | `uv run python scripts/inference.py --input clip.mp4 --output out --save-masks --save-video`. Python 3.11-3.12 on Windows (3.13 blocked by a pyiqa/tokenizers pin). Windows is documented. |
| AbsoluteDegradation (synthetic film damage pipeline + real archival benchmark), NeurIPS 2026 Datasets and Benchmarks | https://github.com/TytanMikJas/AbsoluteDegradation , paper https://arxiv.org/abs/2607.02131 | Jul 2026 (v2 Nov 2026), 1 commit | MIT (code); REDS CC BY 4.0; Bringing-Old-Films textures not redistributed | CPU only, no GPU needed | n/a (data generator) | `uv` or pip, Python 3.11-3.13. Training lives in the DART repo. |
| MambaOFR, CVPR 2025 | https://github.com/MaoAYD/MambaOFR | 2025 | MIT | Doubtful. `pretrained_models/` holds only `raft-sintel.pth`; I did not find a MambaOFR checkpoint (**unverified whether one exists elsewhere**). Mamba SSM kernels are hard to build on Windows. | not stated | Not practical here. |
| HaineiFRDM (diffusion film restoration) | https://arxiv.org/abs/2512.24946 | Dec 2025, v3 Jun 2026 | not stated | No. Paper says restoration needs "a single 24GB-VRAM" GPU. Code link is an anonymous repo that returned an empty page. **Unreleased as far as I can see.** | not stated | none |
| OmniVR (joint audio-video archival restoration) | https://huggingface.co/xin1u/OmniVR | 2026 | not stated | No. 22B backbone plus Gemma text encoder. | not stated | none |
| LTX-2.3 "dearchive" LoRA (ComfyUI workflow "Restore archival footage") | https://huggingface.co/oumoumad/ltx-2.3-dearchive-lora | 2026 | ltx-video-license | No. Base model LTX-2.3 is 22B. It is a generative rewrite trained on 53 clips, not a dirt remover. | not stated | none |

What DART actually is: a 6.6M-parameter recurrent network (1.3M trained, the rest is a frozen RAFT) that first predicts a soft defect mask per frame, then uses it to steer temporal fusion. Trained on REDS 720p with online synthetic damage from AbsoluteDegradation. Compared against BasicVSR, BasicVSR++, ShiftNet, DeepRemaster, RTN and MambaOFR retrained on the same data; the paper says it "suppresses structured defects, scratches, and dust while preserving genuine scene texture more faithfully". The AbsoluteDegradation paper's blinded study (93 raters, 1,395 trials) preferred models trained with its pipeline in 64.7% of comparisons.

Caveats that matter for us, from the model card itself:
- "It targets monochrome footage; colour film is not supported." Our film is colour. A luma-only pass with chroma put back is the obvious workaround, untested.
- "It has no internal shot-boundary handling", so it must run per shot, which we already do.
- "relies heavily on optical flow accuracy, making extreme occlusions or highly persistent defects challenging." Fast motion is exactly where flow is weakest.
- The real benchmark is 1896-1918 archival footage. No 8mm, 16mm or home-movie evidence anywhere in the paper or repo.
- Table 3 efficiency is for 256x256; no full-resolution timing exists.

Other learned dust tools found (photo scans, not video, so not useful here): Spotless-Film (U-Net + LaMa, read-only repo), retouch4me-dust, old-photo-restoration-studio.

### A.2 Classic plugin updates (AviSynth / VapourSynth)

| Name | Link | Date | License | 8 GB feasibility | Speed | Install path |
|---|---|---|---|---|---|---|
| mvtools 2.7.49 (pinterf) | https://github.com/pinterf/mvtools/releases | 2.7.47 2026-04-24, 2.7.48 2026-10-29 (marked "probably the last update"), 2.7.49 2026-11-14 | GPL | CPU | CPU, as today | Drop DLL into AviSynth+ plugins |
| RemoveDirt 1.1 (pinterf) | https://github.com/pinterf/RemoveDirt/releases | 1.0 and 1.1 both 2025-01-08 | GPL | CPU | CPU | Dual AviSynth/VapourSynth (API 4) DLL from 1.0; YUY2 dropped |
| DeScratch, VapourSynth + AviSynth+ port | https://github.com/vapoursynth/descratch | no releases; "Modernization and VapourSynth support by Fredrik Mellbin" | GPL-2.0 | CPU | CPU | Build from source or find a binary; **no release binary found** |
| SpotLess (VapourSynth port, in Selur's Hybrid scripts) | https://github.com/Selur/VapoursynthScriptsInHybrid/blob/master/SpotLess.py | script header: original AviSynth by chmars 2021-06-17; port date not shown | not stated in file | CPU | CPU | Needs VapourSynth mvtools (core.mv) and zsmooth or similar; `SpotLess(clip, radT=1, thsad=10000, pel=2, ...)` |
| SpotLess (AviSynth, StainlessS) | Doom9 threads linked from the file above | v1.07-era, 2021-2022 | | CPU | CPU | .avsi plus mvtools |
| RemoveDirtMC / RemoveDirtMC_SE (AviSynth scripts) | Doom9 videoFred threads; no canonical GitHub found | 2010s | | CPU | CPU | .avsi plus mvtools; the _SE variant also needs NLMeansCL (OpenCL). **No GitHub home found; unverified current version.** |

mvtools changes relevant to dirt removal: 2.7.48 added AVX2 speedups and the MAnalyse parameters `search_coarse` and `trymanyall`; 2.7.49 fixed `temporal=true` in MAnalyse, which "did not work: on the finest level the temporal predictor was a zero vector". If any of our scripts set `temporal=true`, results will change. DePan 2.16 and DePanEstimate 2.13 are only recompiled in 2.7.49 (see Area C for the 2.7.48 DePan changes).

Forum evidence (Doom9 "[film transfer] Remove dirt but keep grain?", 2021 posts; johnmeyer again in 2025): SpotLess compares previous, current and next motion-compensated frames; chmars could not decide between SpotLess and RemoveDirtMC because each caught dirt the other missed, and found RemoveDirtMC_SE "eating more grain than Spotless"; johnmeyer warned that "even at low settings, RemoveDirt will make the football disappear during a pass or kick" and keeps a dirty copy to swap in where objects vanish; in 2025 he wrote SpotLess "is better than RemoveDirtMC". Working settings quoted for HD: BlkSz 16 or more, OLap 6, Pel 2, ThSAD 5000, RadT 1 for single-frame spots. The avyscan blog (2026-07-30) says the same from the practitioner side: use motion-compensated temporal tools (RemoveDirtMC, MVTools2), lowest strength that works, "a small amount of surviving dust is usually preferable to lost photographic information".

### A.3 Verdict: would it visibly beat the current dust stage on 1980s family film?

- Moving from plain RemoveDirt (no motion compensation) to a motion-compensated remover (SpotLess, or RemoveDirtMC) is the one change with consistent practitioner evidence behind it: fewer eaten moving objects at the same dirt sensitivity, more grain kept. It costs nothing in VRAM. Likely visible on the shots we care about (children running, pans). Confidence: medium-high.
- DART is the first learned film-damage model that is small (52 MB), MIT, released with weights, Windows-documented, and trained on physically modelled damage rather than pasted textures. It is also monochrome-only, untested on colour or 8mm, flow-dependent on fast motion, and three weeks old with 4 stars. It might beat temporal medians on structured scratches and on dirt that lasts two frames; it might also smear fast motion. Confidence that it visibly beats SpotLess on our film: low-medium. Its predicted defect mask alone could be worth having, as a detector feeding a classic motion-compensated fill.
- Nothing else found (MambaOFR, HaineiFRDM, OmniVR, LTX LoRA) is runnable on 8 GB or released.

---

## B. Frame interpolation

### B.1 RIFE family

| Name | Link | Date | License | 8 GB feasibility | Speed | Install path |
|---|---|---|---|---|---|---|
| Practical-RIFE models | https://github.com/hzwer/Practical-RIFE | Latest models: 4.26 (2024-09-21), 4.25.lite (2024-10-20). README still says "it is recommended to choose 4.25 by default for most scenes." | MIT (code and model files) | Yes (current) | Current: about 14 s per 80 frames at 1728x1296 | Current install. Use the model .py files that ship with each version, not just flownet.pkl. |
| 4.26 heavy / 4.25 heavy | via vs-rife and the mirror https://huggingface.co/Bash2X/RIFE-Models | heavy variants added to vs-rife v5.5.0 on 2024-12-28 | MIT | Yes | Slower than standard, no published factor | vs-rife (VapourSynth, TensorRT optional) |
| vs-rife (HolyWu) | https://github.com/HolyWu/vs-rife/releases | v5.7.0 2026-02-09 (TensorRT housekeeping); v5.6.0 2025-02-06 set default to 4.25; no model newer than 4.26 | MIT | Yes | TensorRT path is the fastest RIFE on this GPU | pip in a VapourSynth Python |

Findings:
- There is no RIFE 4.27, 4.3x, or any Practical-RIFE model after 4.26. The model list on the README ends at 4.26 and 4.25.lite. Downstream tools (vs-rife, the HF mirror) also stop at 4.26. The Oct 20, 2026 maintainer activity was an administrative close of inactive issues ("not confirmation of a fix").
- 4.26 vs 4.25 is unsettled. In issue #112: "v4.26 introduces extra artefacts or at least makes worse some of the existing ones" (Oct 2024, quoting SVP users), "v4.26 heavy is broken, standard v4.26 works very well, better than v4.25 in my testing" (Feb 2025), "With 4.26 models, I've experienced some pretty bad artifacts" (SVP forum). No one tested on film grain.
- No source, forum or paper, tested 18 to 36 against 18 to 54 or 24 fps on 8mm. What exists is anecdote: a Super 8 digitiser log doubled 18 to 36 with RIFE and found pans "smoother but less natural" with added artefacts, blaming noisy input; a Rife-App thread did 18 to 24 by 4x then decimate; a telecine shop preferred frame blending to interpolation for 8mm because of occasional badly damaged segments. **No controlled evidence either way.**

### B.2 Alternatives with code

| Name | Link | Date | License | 8 GB feasibility | Speed | Install path |
|---|---|---|---|---|---|---|
| GIMM-VFI (NeurIPS 2024) | https://github.com/GSeanCDAT/GIMM-VFI , ComfyUI port https://github.com/kijai/ComfyUI-GIMM-VFI | code Nov 2024; arXiv revised Feb 2025 | LICENSE file present, type not shown (**unverified**) | Borderline. 2K at `DS_SCALE 0.5` used 7.9 GB on a V100; 1080p at flow scale 0.5 should fit. | Several times slower than RIFE: community timing on one clip 25 to 53 s vs 9 s for RIFE (**unverified community number**) | torch 1.13 + CuPy (cupy-cuda12==13.3.0 for the ComfyUI node). Old stack. |
| EDEN (CVPR 2025, latent diffusion, 2 denoising steps) | https://github.com/bbldCVer/EDEN , weights https://huggingface.co/zhZ524/EDEN | 2025 | Apache-2.0 | Unknown; no VRAM figure published. Diffusion transformer at 1080p on 8 GB is doubtful. **Unverified.** | 0.25 s per frame at 544x1280 on a V100 (2 steps); 1080p is 3x the pixels, so about 1 s per frame on V100 and slower on the 4060 Laptop. **Estimate.** | conda Python 3.10.13, `inference.py --frame_0_path ... --frame_1_path ...` (two frames at a time; no video driver) |
| VFIMamba (NeurIPS 2024) | https://github.com/MCG-NJU/VFIMamba | Sep 2024 | Apache-2.0 | Probably not on Windows: needs `mamba_ssm 1.0.1` and `causal_conv1d`, CUDA 11.7, torch 1.13.1 | 0.38 s per frame at 544x1280 on V100 | Linux-style build |
| LDF-VFI (CVPR 2026, autoregressive diffusion transformer) | https://github.com/xypeng9903/LDF-VFI | Jan 2026 | Apache-2.0 | No: "requires ~20GB GPU memory" for the 8x demo | not stated | none for us |
| MASS (ECCV 2026), MGMVFI (Aug 2026) | https://arxiv.org/abs/2606.27718 , https://arxiv.org/html/2608.22861v1 | 2026 | | No code found for either (**unverified**) | | none |
| FILM (Google) | widely cited | 2022 | Apache-2.0 | Yes | 2 to 10x slower than RIFE per third-party guides (**unverified numbers**) | TensorFlow |

The AceVFI survey (2025) names no single best method for large motion; on its hard example GIMM-VFI "substantially reduces blur but still shows noticeable geometric distortions" and it lists "high computational cost, slow sampling, and limited scalability to long-range or HR settings" as the limits of diffusion VFI.

### B.3 Verdict: would any of it visibly beat RIFE 4.25 at 2x on 1980s family film?

- Not on evidence. Nothing newer than 4.26 exists, the maintainer still recommends 4.25, and 4.26 is contested. GIMM-VFI and EDEN are 3 to 10x slower, fit 8 GB only with downscaled flow or not at all, and neither was tested on grainy film; EDEN is generative and may invent grain. Confidence that we should keep RIFE 4.25 at 2x: high.
- The realistic small gains are elsewhere: interpolate after dust removal and stabilization (cleaner, steadier inputs give better flow; the Super 8 digitiser log says the same), and A/B 4.26 standard on one fast pan. Confidence that 18 to 54 or retiming to 24 would look better: unknown, no evidence; 2x keeps every original frame, which 24 fps retiming does not.

---

## C. Stabilization, gate weave and border recovery

### C.1 AI stabilization with code

| Name | Link | Date | License | 8 GB feasibility | Speed | Install path |
|---|---|---|---|---|---|---|
| GaVS (SIGGRAPH 2025, 3D Gaussian splatting, full-frame) | https://github.com/sinoyou/GaVS (mirror huawei-bayerlab/GaVS), page https://sinoyou.github.io/gavs/ | 2025, 6 commits | MIT | Doubtful and heavy: preprocessing needs GLOMAP poses, UniDepth, RAFT, Grounded SAM 2 masks and ProPainter, then Flash3D reconstruction. No VRAM figure. Assumes a reconstructable static scene; "may struggle with videos that have extreme camera motion or inaccurate 3D camera tracking". | not stated | Python 3.10, CUDA 12.6, custom rasterizer build |
| StabiGS (CVPR 2026 Findings) | https://cvpr.thecvf.com/virtual/2026/poster/41337 | Jun 2026 | | No code found (**unverified**) | | none |
| ComfyUI-Video-Stabilizer (nomadoor) | https://github.com/nomadoor/ComfyUI-Video-Stabilizer | active: v1.3.0 Jul 2026; Jun 2026 commit "Handle large frame counts: lower peak memory" | MIT | Yes for the stabilizer (classic feature tracking or dense flow, CPU/GPU light). | Flow mode "heavier" than classic, no numbers | ComfyUI custom node. Outputs the exposed border area as a mask, with example workflows for Wan2.1 VACE and Wan2.2 VACE-Fun outpainting. |
| FuSta (ICCV 2021), Fast-Stab (ICCV 2023) | https://github.com/alex04072000/FuSta , github.com/zwyking/Fast-Stab | 2021, 2023 | | Older full-frame learned stabilizers; not re-checked for 8 GB | | |

None of these separates camera moves from film jitter; they smooth a trajectory like vid.stab does. No 2025-2026 learned stabilizer targets gate weave or archival film. The only commercial tool found that names gate weave is MTI DRS Nova (Gate Hair Tool, auto-stabilize with camera-motion analysis), not applicable here.

### C.2 Sprocket-hole (perforation) stabilization for overscanned scans

| Name | Link | Date | License | 8 GB feasibility | Speed | Install path |
|---|---|---|---|---|---|---|
| AfterScan | https://github.com/jareff-g/AfterScan | 451 commits, no releases | MIT | CPU | fast OpenCV per frame | Python + OpenCV + NumPy + FFmpeg + Pillow; needs the hole "50% visible at least" |
| cineAlign v2.6 (cpixip) | https://github.com/cpixip/cineAlign | 2026 copyright, 6 commits | GPL-3.0-or-later | CPU | fast | Python 3.11+, numpy, opencv-python, PyQt5; reversal film only (dark surround needed); whole-pixel shifts, no resampling |
| PerfPan (AviSynth) | https://github.com/arnean/PerfPan | 43 commits, no releases | not shown | CPU | slow if `max_search` > 20 | AviSynth plugin; needs a separately prepared black-and-white perforation clip; pans only, no rotation or zoom |
| 8mmScan / mm8scan (K0F) | https://github.com/K0F/8mmScan | | | CPU | | Python; thresholds sprocket candidates, fits skew, accumulates affine with smoothing |

This is the only approach that truly separates gate weave (film position in the gate) from camera motion, because the perforation moves with the film and not with the picture. It requires that the scan include the sprocket hole. If the 1080p scans are already cropped to the picture, none of these apply.

### C.3 Border recovery (inpainting / outpainting)

| Name | Link | Date | License | 8 GB feasibility | Speed | Install path |
|---|---|---|---|---|---|---|
| DePanStabilize border fill (mvtools DePan 2.16) | https://github.com/pinterf/mvtools/releases (2.7.48, 2.7.49) | 2026-10-29 | GPL | CPU | CPU | AviSynth. 2.7.48: "DePan, DePanInterleave and DePanStabilize mark the new empty borders in the alpha plane", fixed "borders left unfilled with prev/next", fixed `addzoom=true`. The `prev`/`next` fill takes border pixels from neighbouring frames. |
| ProPainterX (fork of ProPainter) | https://github.com/Zarxrax/ProPainterX | fork created 2026-09-13 | NTU S-Lab 1.0, non-commercial | Yes at 960x540 ("can run on an 8GB GPU" at defaults); 1080p "likely requires a 24GB GPU". Has a native-resolution mode that composites the prediction "back into the untouched original at full resolution", so one can inpaint at 960x540 and keep the original pixels at 1728x1296 outside the mask. VRAM decoupled from clip length. | "original ran about 40% slower than ProPainterX"; no absolute numbers | pip, torch from pytorch.org; MemFOF flow; `--vram_report` |
| DiffuEraser (diffusion, ProPainter prior) | https://github.com/lixiaowen-xw/DiffuEraser | Jan to Apr 2025 | Apache-2.0 plus ProPainter terms | No: 12 GB at 640x360, 20 GB at 960x540 (L20) | 92 s per 250 frames at 640x360 on L20 | |
| MiniMax-Remover (NeurIPS 2025, Wan2.1-1.3B based) | https://github.com/zibojia/MiniMax-Remover | May 2025 | not shown | Borderline: "around 14GB peak GPU memory (DiT for 8GB, VAE decoding for 6GB)" at 480p, 81 frames; offloading might fit. Object removal, not tested on border masks. | "approximately 24 seconds per video" (480p, 81 frames, 6 steps) on an unnamed GPU | diffusers pipeline |
| Wan2.1 VACE-1.3B outpainting (ComfyUI official workflow, or Wan2GP) | https://docs.comfy.org/tutorials/video/wan/vace , https://github.com/deepbeepmeep/Wan2GP (v20.40, 2026-12-02) | 2025-2026 | Wan license (Apache-2.0 for weights per repo) | Probably: T2V-1.3B needs 8.19 GB per the official repo; VACE-1.3B is 480p only. Border strips would be outpainted at 480p and upscaled or composited. **8 GB for VACE outpainting itself unverified.** | Minutes per 81-frame 480p clip on a 4060-class card per community reports (2 to 6 min); **unverified** | ComfyUI or Wan2GP on Windows |
| RGVI (AAAI 2025) | https://github.com/suhwan-cho/RGVI | 2025 | CC BY-NC plus S-Lab parts | Unknown; test data is 240p | not stated | not practical |
| Video outpainting papers (Follow-Your-Canvas, OutDreamer, HL-OutPaint, M3DDM+) | various | 2024-2026 | | Mostly diffusion at research VRAM; no 8 GB figures found | | |

### C.4 Verdict: would it visibly beat vid.stab smoothing 5 with black borders?

- The black moving borders are the one thing in the current output a viewer sees every second, so filling them is the most visible stabilization gain available, and the stabilization itself (local jitter only, true framing kept) should stay as is. Confidence: high.
- Cheapest fill first: with smoothing 5 and no zoom the exposed strips are a few pixels to a few tens of pixels. DePanStabilize's `prev`/`next` border fill from motion-compensated neighbours (just fixed in mvtools 2.7.48) or an equivalent "fill from warped neighbour frames" step costs no VRAM and will look right wherever the neighbour frame saw that strip, which for jitter is nearly always. Confidence that this alone handles most borders: medium.
- Learned fill where neighbours do not cover: ProPainterX at 960x540 internal resolution with native-resolution compositing is the only released inpainting path that states an 8 GB figure; the NTU S-Lab non-commercial license is fine for family film. Wan VACE-1.3B outpainting is heavier, 480p-only and generative; it would be a fallback for large missing areas, which smoothing 5 does not create.
- AI stabilizers (GaVS, StabiGS) do not fit 8 GB or the footage (moving people, no reliable static reconstruction) and do not address gate weave. Perforation registration is the right tool for gate weave only if the scans are overscanned; otherwise keep vid.stab.

---

## D. One model for several stages

| Name | What it covers | 8 GB | Verdict |
|---|---|---|---|
| DART / MambaOFR / RTN family | dirt, scratches, some noise and flicker in one pass | DART possibly, see A.1 | Replaces the dust stage only, not denoise choice, interpolation or stabilization. DART is monochrome-only. |
| OmniVR, LTX-2.3 dearchive LoRA | "restore archival footage" generatively | No (22B) | Rewrites the picture; not restoration in our sense. |
| Commercial (Topaz, MTI DRS Nova, UniFab) | multiple stages | n/a | Not checked in depth; closed, no code. |

No released 2025-2026 model replaces dust removal, interpolation and stabilization together within 8 GB. Keep the staged pipeline.

---

## Recommendation

1. Dust (do first, highest expected return per hour): replace RemoveDirt (Clense + RestoreMotionBlocks) with a motion-compensated remover, SpotLess on mvtools 2.7.49, still before denoise, still followed by DeScratch. Confidence it visibly reduces eaten moving objects and kept grain on fast shots: medium-high. Experiment: three shots (a fast pan, a child running or a ball, a static interior), run RemoveDirt and SpotLess at matched dirt sensitivity (SpotLess RadT 1, ThSAD 5000, BlkSz 16, OLap 6, Pel 2 as a start), export a difference-against-source video for each, count missed spots and vanished objects by eye at normal speed. Keep johnmeyer's practice: keep the dirty copy to swap in where something vanishes.

2. Dust, learned (second, as a probe): run DART on the luma plane of one 300-frame shot with real scratches and fast motion, `--chunk-size 5`, fp16 or tiles if it OOMs; look at `masks/` as much as at the restored frames. If the mask is good but the fill smears, use the mask to drive a classic motion-compensated fill. Confidence that DART itself visibly beats SpotLess on colour 8mm: low-medium. It is three weeks old; expect rough edges.

3. Interpolation: keep Practical-RIFE 4.25 at 2x per shot; there is nothing newer and no evidence that 3x or 24 fps retiming looks better. One cheap A/B: 4.26 standard against 4.25 on the worst fast pan, blind. Confidence that this stage is already at the practical ceiling for 8 GB: high.

4. Stabilization: keep vid.stab smoothing 5, optzoom 0. Build the border fill: first neighbour-frame fill (DePanStabilize `prev`/`next` in AviSynth with mvtools 2.7.49, or the same idea with our own flow warps), with the alpha-plane border mask the 2.7.48 DePan now emits; then ProPainterX at 960x540 internal, native-resolution compositing, only on frames where the neighbour fill leaves holes. Experiment: one 10-second shot, measure the fraction of border pixels the neighbour fill covers, then time ProPainterX on the remainder. Confidence that this removes the visible black borders without visible seams: medium-high for neighbour fill, medium for the learned remainder.

5. Gate weave: only if the scans include the sprocket hole, try cineAlign or AfterScan on one reel to register to the perforation before vid.stab. If the scans are cropped to the picture, there is no sprocket path and no better separation of weave from camera motion than what vid.stab with low smoothing already gives.

## Not verified / could not read

- VideoHelp thread from Sep 2026 on an 8mm pipeline (deflicker, spot removal, stabilization, RIFE model trial and error): blocked by the site's bot check; not read.
- DART memory and speed at 1728x1296: extrapolated from 256x256 figures.
- Whether a MambaOFR checkpoint exists anywhere; HaineiFRDM code; MASS and MGMVFI code; GIMM-VFI license type; VACE-1.3B outpainting at exactly 8 GB; any RemoveDirtMC GitHub home.

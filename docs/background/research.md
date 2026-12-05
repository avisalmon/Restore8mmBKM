# MOV8mm v3 — Build Specification & Recommendation

**Status:** Recommendation / starting point for a fresh build
**Date:** June 2026
**Author:** Architecture review based on v1/v2 learnings + mid-2026 SOTA research
**Hardware target:** NVIDIA RTX 4060 Laptop GPU (8GB VRAM), Windows 11, Python/PyTorch

---

## 0. Why rebuild instead of refactor

v1 was a real success — "top 5% hobbyist" — but its architecture has three baked-in assumptions that block the next quality tier:

1. **Linear frame-in → frame-out chain.** Every stage processes the whole reel uniformly. But a home-movie reel is *many spliced shots* with different exposure, color, and grain. Correct exposure/color is impossible without treating shots individually.
2. **Single monolithic environment.** The 2025–2026 best-in-class models have mutually hostile dependencies (basicsr pins, mmcv rot, torchvision breaks). One env = dependency hell or stuck on old models.
3. **Lossy intermediates + non-resumable runs.** XVID-AVI intermediates inject generation loss; a 6-hour run that dies at step 4 is painful to recover.

v3 fixes all three at the architectural level. **The single biggest insight from the research:** resolution is not what makes footage feel modern — *per-shot exposure and color consistency* is, and that requires a shot-aware pipeline. This is the organizing principle of v3.

---

## 1. Design principles

1. **Shot-aware, not frame-uniform.** Detect shot boundaries first; process each shot independently for anything photometric (exposure, color, white balance). This is the architectural backbone.
2. **Temporal-first models.** Every AI stage that has a video-native option uses it (KEEP for faces, BasicVSR++/diffusion for SR). Per-frame models are the fallback, not the default. This kills "breathing" and flicker by design.
3. **Modular environments, orchestrated by subprocess.** Each conflicting model lives in its own isolated venv (each literally named `env` per project convention). The orchestrator never imports them — it calls them as subprocesses. Protects a working pipeline from any single dependency break.
4. **Lossless intermediates, fully resumable.** Stages hand off via lossless FFV1/UTVideo (or PNG sequences). Every stage checkpoints; re-running resumes from the last completed shot×stage.
5. **Dual-mode output.** "Faithful" (preserve film character) vs "Modern" (shot-today look) from the same pipeline via a mode flag. Don't force one aesthetic.
6. **VapourSynth as a first-class library, not a separate tool.** It's natively Python-scriptable — it slots into the orchestrator and replaces the three weakest v1 stages (denoise, scratch, grain) with the actual professional film-restoration toolchain.
7. **Validate with metrics, not vibes.** Temporal consistency, face landmark jitter, exposure variance, identity similarity — automated, per build, so regressions are caught.

---

## 2. Hardware reality (RTX 4060 Laptop, 8GB)

The 8GB ceiling is the dominant design constraint. It dictates *which* of the SOTA models are usable and forces a two-track strategy for the heavy stages:

- **Throughput track** — runs on 8GB comfortably, used for whole archives: VapourSynth denoise, BasicVSR++, KEEP faces, classical color/exposure. This is the default pipeline.
- **Quality track** — diffusion models (SeedVR2, FlashVSR) that need GGUF quantization + block-swap + tiling to fit 8GB at 5–35 sec/frame. Reserved for short "hero" clips, opt-in per shot. Not the backbone.

**Immediate hardware action:** update the GPU driver from 561.17 to current (≥570 required; 595.97+ shipped 2026). This unlocks **NVENC API 13 and AV1 hardware encode** on the 4060 (Ada) — both blocked in v1 by the stale driver.

---

## 3. Architecture

### 3.1 Repository layout

```
mov8mm-v3/
├── env/                          # main orchestrator + classical CV (per convention: venv named `env`)
├── orchestrator/
│   ├── pipeline.py               # shot-aware DAG runner, checkpoint/resume
│   ├── shots.py                  # shot detection + per-shot job fan-out
│   ├── state.py                  # JSON manifest: shot × stage × status
│   └── stages/                   # thin wrappers; classical stages run in-process
│       ├── stabilize.py
│       ├── deflicker.py          # scale-time photometric normalization
│       ├── color.py              # per-shot cast removal + WB + LUT
│       └── encode.py             # 3-tier output
├── runners/                      # isolated model environments, called via subprocess
│   ├── vapoursynth/env/          # denoise (TemporalDegrain2+BM3DCUDA), scratch (SpotLess), BasicVSR++
│   ├── keep/env/                 # temporal face restoration
│   ├── diffusion_sr/             # SeedVR2 / FlashVSR (ComfyUI or venv) — quality track
│   └── propainter/env/           # border inpaint (de-crop) + severe-damage inpaint
├── work/                         # lossless intermediates, per shot × stage (gitignored)
├── my_reels/scans/  my_reels/restored/  models/
├── config/                       # mode presets (faithful.json, modern.json) + per-stage params
├── tests/                        # metric tools + regression corpus
├── docs/spec.md  docs/backlog.md
├── index.html  README.md  requirements.txt  .gitignore
```

**Environment convention:** every venv is named `env` (per global rule), but they live in separate component directories so each is isolated. The orchestrator's `env` only needs lightweight, conflict-free deps (numpy, opencv, scenedetect, ffmpeg via subprocess, colour-science). Heavy/conflicting models never touch it.

### 3.2 Execution model

```
Ingest → Shot Detection → [ per shot: Stabilize → Photometric Norm → Denoise/Defect →
         Super-Res → Faces → Color ] → Reassemble → Grain → Encode (3 tiers)
```

- The orchestrator builds a job grid of (shot × stage), runs classical stages in-process and model stages via subprocess into the right `runners/*/env`, and writes each output as a lossless intermediate plus a status entry in the manifest.
- **Resume** = skip any (shot, stage) already marked done. A crash costs one shot-stage, not the whole reel.
- **Parallelism:** classical CPU stages can run across shots concurrently; GPU stages are serialized (single 8GB card).

### 3.3 Intermediate format

Lossless throughout: **FFV1 in MKV** (or PNG sequence where a model expects frames). No XVID, no lossy MP4 between stages. The two-step AVI workaround from v1 is gone — see §5.7 for the correct Python→FFmpeg pattern.

---

## 4. Pipeline stages — recommended tech

For each stage: **primary** recommendation, why, 8GB feasibility, and the fallback. Repo links included for the build.

### 4.1 Shot detection — NEW, the keystone stage
- **Primary:** PySceneDetect 0.7 `AdaptiveDetector` (`pip install scenedetect[opencv]`). Rolling-average normalization tolerates the brightness flicker that causes false cuts on old film. Run *first*, before deflicker. ([repo](https://github.com/Breakthrough/PySceneDetect))
- **Cross-check (optional):** TransNetV2 (PyTorch port) for gradual transitions; keep boundaries where both agree.
- **8GB:** CPU, trivial. **Why it's the keystone:** unlocks correct per-shot exposure/color, the thing that actually reads as "modern."
- ⚠️ v0.7 has breaking API changes vs 0.6.x tutorials.

### 4.2 Stabilization
- **Primary:** FFmpeg **vid.stab** two-pass (`vidstabdetect` → `vidstabtransform=smoothing=30:optzoom=1`). Purpose-built, less per-clip tuning than the v1 Kalman code. Needs an FFmpeg build with `--enable-libvidstab` (gyan.dev Windows builds have it). ([vid.stab](https://github.com/georgmartius/vid.stab))
- **De-crop upgrade (hero shots):** ProPainter border inpainting to recover the 10% crop instead of losing it. Run per-shot to bound memory; fits 8GB with fp16 at your resolution. ([ProPainter](https://github.com/sczhou/ProPainter))
- **Fallback:** keep the v1 OpenCV+Kalman path for shots where you want custom per-shot logic.
- **8GB:** vid.stab is CPU; ProPainter yes with fp16/reduced subvideo length.

### 4.3 Photometric normalization (replaces v1 deflicker)
- **Primary:** **Scale-time / midway histogram equalization** in Python (NumPy/OpenCV), run **per shot**. Per frame compute the luminance CDF; per shot fit a smooth temporal trajectory of CDFs over a ~25–49 frame window; remap each frame by histogram specification toward its smoothed target. This is the published basis of current SOTA (BlazeBVD) and fixes "pulsing" without flattening real scene lighting — which a single brightness scalar (v1 median) can't do.
- **Stopgap:** FFmpeg `deflicker=size=31:mode=pm` per shot while you build the real thing.
- **8GB:** CPU, real-time. **Skip** the neural deflickers (All-In-One-Deflicker is unmaintained, ~200-frame cap; BlazeBVD has no public code).

### 4.4 Denoise + grain management (replaces v1 temporal NLM)
- **Primary:** **VapourSynth TemporalDegrain2** with a **BM3DCUDA** prefilter (GPU V-BM3D, motion-compensated). This is the actual tool serious 8mm restorers use; it removes temporal noise while preserving detail that persists across frames — exactly the smearing failure mode of v1's NLM. `postMix` blends real grain back for authenticity. ([BM3DCUDA](https://github.com/WolframRhodium/VapourSynth-BM3DCUDA), [TemporalDegrain2 in Selur's scripts](https://github.com/Selur/VapoursynthScriptsInHybrid))
- **Workflow:** prototype params in the **Hybrid** GUI, copy the generated `.vpy`, call it from Python via the `vapoursynth` module or `vspipe | ffmpeg`.
- **8GB:** Yes — ~36–54 fps at your resolution. **Avoid** the `bm3d` pip package (CPU, minutes/frame, non-commercial license).

### 4.5 Scratch / dust / defect removal (was disabled in v1 — "ruined everything")
- **Primary:** **SpotLess / SpotDelta** + **RemoveDirtMC** (VapourSynth, motion-compensated temporal median). These only touch pixels that differ from motion-tracked neighbors — a dust speck exists in one frame, real detail in three, and that asymmetry *is* the detector. SpotDelta even restores detail wrongly removed. This is precisely why v1's spatial inpaint failed: it had no temporal evidence.
- **Persistent vertical scratches:** DeScratch (the one defect temporal medians can't fix). ([descratch](https://github.com/vapoursynth/descratch))
- **Severe localized damage:** ProPainter, masked regions only — zero risk to good frames.
- **8GB:** Yes.

### 4.6 Super-resolution (replaces Real-ESRGAN)
Two-track by design:
- **Throughput (default, whole archive):** **BasicVSR++** via `pip install vsbasicvsrpp` (HolyWu's VapourSynth wrapper — PyTorch 2.5+, no mmagic/mmcv rot, auto-downloads weights). Temporal → kills the per-frame flicker. ~1 fps-class on 8GB. ([vs-basicvsrpp](https://github.com/HolyWu/vs-basicvsrpp))
- **Quality (hero clips, opt-in):** **SeedVR2-3B** (GGUF Q4/Q8 + BlockSwap + tiled VAE, batch ≥5 for temporal coherence) via the numz ComfyUI node, or **FlashVSR+** (`tile_dit`, more conservative on real film). Expect 5–35 sec/frame on 8GB and quantized quality below the demos — test on 10s first. ([SeedVR2 node](https://github.com/numz/ComfyUI-SeedVR2_VideoUpscaler), [FlashVSR+](https://github.com/lihaoyun6/FlashVSR_plus))
- **Dead ends:** RealBasicVSR/VRT/RVRT (abandoned, dependency rot), STAR/DOVE/SVFR-SR (need ≥16GB).
- **Always denoise before SR** so grain isn't amplified.

### 4.7 Face restoration (replaces GFPGAN) — most important stage for family film
- **Primary:** **KEEP** (ECCV 2024) — video-native, Kalman feature propagation. Best open identity + temporal metrics; built on the CodeFormer codebase; runs on 8GB; maintained (training code May 2025). Kills "breathing" by design. ([KEEP](https://github.com/jnjaby/KEEP))
- **Critical ordering:** KEEP fails on *heavy* degradation — so faces run **after** denoise + deflicker + upscale, never on raw footage.
- **The real identity win — reference-guided restoration:** collect a few sharp portraits of each recurring relative and use them as identity anchors. **InstantRestore** (single-step, ~4 refs, no per-identity training) or **RestorerID** (single ref) now; **IP-FVR** (video + reference + identity feedback) when its code ships. This directly attacks "that doesn't look like Dad," which a fidelity weight only partially controls. ([InstantRestore](https://github.com/snap-research/InstantRestore), [RestorerID](https://github.com/YingJiacheng/RestorerID))
- **Fallback:** CodeFormer at fidelity **0.2–0.4** (not 0.7). Note the two bugs found in the existing v2 script: `--has_aligned` is wrong for full frames, and the 0.7 default contradicts the plan.
- **Watch list (need >8GB):** DVFace, SVFR (also colorizes), OSDFace, CodeFormer++.
- **8GB:** KEEP and CodeFormer yes; reference-diffusion methods are tight — run per-anchor-frame, not per-frame.

### 4.8 Color restoration (replaces gamma+saturation)
Per-shot, three layers:
1. **Cast removal (restoration):** per shot, on an average of anchor frames, per-channel percentile stretch (e.g. 0.5%/99.5%) + gray-world/white-patch hybrid white point, applied identically to every frame of the shot. Reverses differential dye fade (cyan dies first → magenta cast). ~50 lines of NumPy.
2. **Optional neural assist:** Deep White-Balance Editing on the shot's anchor frame; derive a transform, apply shot-wide. ([Deep_White_Balance](https://github.com/mahmoudnafifi/Deep_White_Balance))
3. **Look (modern mode only):** one film-print LUT (Kodak 2383 / Kodachrome-tone) via `colour-science` `LUT3D` or FFmpeg `lut3d`, blended 50–70%.
- **Temporal rule:** never estimate white balance per frame — per shot only, or it flickers.
- **8GB:** CPU (+ tiny GPU for the optional WB net).

### 4.9 Grain re-injection (modern mode)
- **Primary:** TemporalDegrain2 `postMix ≈ 10–30` (keeps real grain — most authentic, zero synthesis).
- **At encode:** SVT-AV1 `--film-grain 8–15 --adaptive-film-grain` (decoder re-synthesizes grain; Netflix's approach). Never `--film-grain-denoise`. Or **grav1synth** to build a grain table from your own pre/post-denoise diff. ([grav1synth](https://github.com/rust-av/grav1synth))

### 4.10 Frame interpolation — optional, off by default
- Native 20fps is a legitimate archival choice (v1 was right). If used: **Practical-RIFE 4.25** (PyTorch), run *after* denoise, 2x (20→40). Avoid 4.26.heavy, avoid 60fps (soap-opera). ([Practical-RIFE](https://github.com/hzwer/Practical-RIFE))
- **Alternative to smoothness:** interpolate high then average frames (FFmpeg `tmix`) to synthesize shutter blur — fixes strobe without the synthetic look.

### 4.11 Encoding (replaces XVID→x264 two-step)
Three tiers from the lossless master:
- **Archival master:** FFV1 in MKV (FADGI "Preferred Format", lossless).
- **Viewing master:** SVT-AV1 10-bit, preset 4–6, CRF 18–24, with film-grain synthesis.
- **Sharing copy:** x264 10-bit-aware CRF 18 slow, `+faststart`.
- **Fast previews:** NVENC AV1 (after driver update).
- **10-bit everywhere** (`yuv420p10le`) to prevent banding in denoised gradients.

---

## 5. Cross-cutting decisions

### 5.1 Dual-mode presets
- **Faithful:** light denoise (preserve grain), KEEP/CodeFormer high fidelity, BasicVSR++, minimal color, no LUT, native fps. "How it looked when new."
- **Modern:** aggressive denoise + grain re-inject, reference-guided faces, diffusion SR on hero shots, full color + LUT + photometric norm. "As if shot today."
- Implemented as config presets selecting which stages/params run.

### 5.2 Dependency strategy
Modular venvs (`env` per component dir), orchestrator calls via subprocess. This is the lesson from the v2 CodeFormer/basicsr conflict. Pin every runner; never let a model upgrade touch the orchestrator's `env`. Document each runner's exact torch/CUDA in its own `requirements.txt`.

### 5.3 Resumability & state
A JSON manifest tracks `(shot_id, stage) → {status, output_path, params_hash}`. Re-run skips completed work; changing a stage's params invalidates that stage onward (hash mismatch). MD5/hash-based, same spirit as the file-sync skill.

### 5.4 Validation harness (`tests/`)
Automated metrics, run on a fixed 5-clip corpus per build: temporal consistency (optical-flow variance), face landmark jitter, exposure variance, SNR, face identity similarity (ArcFace embedding). Targets from the v2 plan still apply (<5% flow variance, <2px jitter, >0.90 identity). Plus a regression gate: new build must be within 10% of baseline or improved.

### 5.5 Python→FFmpeg without hangs
The v1 hang was the classic Windows pipe deadlock (PIPE on stdout/stderr fills and blocks). Correct pattern — pipe **stdin only**, stderr to a logfile:
```python
proc = subprocess.Popen(
    ["ffmpeg","-y","-f","rawvideo","-pix_fmt","bgr24","-s","1728x1296","-r","20",
     "-i","pipe:0","-c:v","ffv1","-level","3","out.mkv"],
    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=open("ffmpeg.log","wb"))
for f in frames: proc.stdin.write(f.tobytes())
proc.stdin.close(); proc.wait()
```
Or use **ffmpegcv** / **PyAV** (in-process, no pipes). Never an XVID intermediate.

---

## 6. Build phases (sequenced by leverage-per-effort)

**Phase 0 — Plumbing (days, low risk):** scaffold repo + modular envs; update GPU driver; 3-tier encoding + stdin-only pipe; lossless intermediates; resumable manifest. Immediate payoff, no model risk.

**Phase 1 — Shot-aware core (the real visual win):** PySceneDetect → per-shot photometric normalization + 3-layer color. Pure Python/NumPy, no heavy GPU, and per the research this does more for "modern feel" than any GAN.

**Phase 2 — Faces (most emotional impact):** KEEP integration in its isolated env; reference-guided experiment (InstantRestore/RestorerID) with portraits of recurring relatives. Validate identity similarity.

**Phase 3 — VapourSynth denoise/scratch/grain:** adopt TemporalDegrain2 + BM3DCUDA + SpotLess + postMix. Retires v1's three weakest stages together.

**Phase 4 — Super-resolution:** BasicVSR++ via `vsbasicvsrpp` as the workhorse; SeedVR2/FlashVSR quality track for hero clips.

**Phase 5 — Polish:** stabilization (vid.stab + optional ProPainter de-crop), optional RIFE, dual-mode presets, full regression run.

MVP = Phases 0–2: a shot-aware pipeline with great color and recognizable faces already beats v1 decisively.

---

## 7. Tech stack summary

| Concern | v1 | v3 recommendation |
|---|---|---|
| Shot detection | — | PySceneDetect 0.7 (AdaptiveDetector) |
| Stabilization | OpenCV+Kalman | FFmpeg vid.stab (+ ProPainter de-crop) |
| Deflicker | LAB median | Scale-time histogram equalization, per shot |
| Denoise | temporal NLM | VapourSynth TemporalDegrain2 + BM3DCUDA |
| Scratch/dust | naive inpaint (off) | SpotLess/SpotDelta + RemoveDirtMC + DeScratch |
| Super-res | Real-ESRGAN | BasicVSR++ (bulk) + SeedVR2/FlashVSR (hero) |
| Faces | GFPGAN 1.4 | KEEP + reference-guided (InstantRestore) |
| Color | gamma+sat | per-shot cast removal + WB + film LUT |
| Grain | — | TemporalDegrain2 postMix + AV1 FGS |
| Interpolation | Farneback (off) | Practical-RIFE 4.25 (optional) |
| Encode | XVID→x264 | FFV1 / SVT-AV1 / x264 (3-tier), NVENC AV1 |
| Architecture | linear, 1 env, lossy | shot-aware, modular envs, lossless, resumable |

---

## 8. Open decisions (resolve before/early in build)

1. **VapourSynth commitment** — adopting it is the biggest toolchain shift. High payoff (denoise+scratch+grain at once), but a new stack to learn. Recommend yes; prototype in Hybrid first.
2. **ComfyUI vs venv for diffusion SR** — ComfyUI has the maintained 8GB-friendly nodes (BlockSwap, GGUF); a pure venv is more scriptable but more work. Recommend ComfyUI for the quality track, called as a subprocess/API.
3. **How much reference-guided face work** — collecting clean portraits per relative is manual but is the single biggest recognizability lever. Decide if the payoff justifies the curation.
4. **Default mode** — ship Faithful or Modern as default? Recommend Faithful default, Modern opt-in, given the family-archive audience.
5. **Throughput vs quality SR per reel** — diffusion SR is impractical for whole archives on 8GB. Decide the policy: bulk via BasicVSR++, diffusion only on flagged hero shots.

---

## 9. References

All recommendations trace to mid-2026 research (see conversation log for the five research streams: SR, faces, denoise/grain, stabilization/color, interpolation/encoding). Key repos linked inline above. Maintenance status was a hard filter — abandoned models (RealBasicVSR, VRT/RVRT, mmagic) and >8GB-only models (STAR, DOVE, full SVFR) were deliberately excluded from primary recommendations.

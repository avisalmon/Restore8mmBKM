# runners/avisynth — B5 denoise + B6 dust/scratch removal (AviSynth+)

The Film9 / AviSynth school of 8mm restoration, driven the lean way: `run_avs.py`
generates a `.avs` script and **ffmpeg (built `--enable-avisynth`) reads it** — no
Python frameserver, no VapourSynth.

- **B6 scratch (dust/dirt)** — `Clense` (temporal median kills single-frame
  specks) then `RestoreMotionBlocks` copies the original back into motion blocks,
  so motion stays sharp while static dust is removed. Classic RemoveDirt.
- **B5 denoise** — `MDegrain2` motion-compensated temporal denoise (the proven
  8mm grain remover; upgrade over the FFmpeg `hqdn3d` stopgap in `stages/denoise.py`).

Dust runs **before** denoise (RemoveDirt detects dirt by temporal difference, so
it must see the un-denoised clip).

Tracked in git: **`run_avs.py`** + this README.
NOT tracked (regenerable): `plugins/` (DLLs) and `_dl/` (archives).

## Rebuild

1. **AviSynth+** (system; winget auto-elevates, no manual admin needed):
   ```powershell
   winget install AviSynth.AviSynthPlus --source winget --silent --accept-package-agreements
   ```
2. **Plugins** → put the x64 DLLs in `runners/avisynth/plugins/` (loaded explicitly
   by `run_avs.py`, so they do NOT need to go into Program Files):
   - `ffms2.dll` — [FFMS/ffms2](https://github.com/FFMS/ffms2/releases) (source any format into AviSynth)
   - `mvtools2.dll` — [pinterf/mvtools](https://github.com/pinterf/mvtools/releases) (MSuper/MAnalyse/MDegrain)
   - `RgTools.dll` — [pinterf/RgTools](https://github.com/pinterf/RgTools/releases) (Clense)
   - `RemoveDirt.dll` — [pinterf/RemoveDirt](https://github.com/pinterf/RemoveDirt/releases) (RestoreMotionBlocks)
   - `DeScratch.dll` — [vapoursynth/descratch R3](https://github.com/vapoursynth/descratch/releases) x64 (vertical film scratches)

   The release archives are `.7z`; extract with `py7zr` if 7-Zip isn't installed.

3. **Verify** ffmpeg can read a script:
   ```powershell
   '"Version()"' | Out-File -Encoding ascii t.avs ; ffmpeg -i t.avs -frames:v 1 -f null -
   ```

## Runner contract

```
python run_avs.py --stage {scratch|denoise} --in IN.mkv --out OUT.mkv [--log LOG]
```

Needs only stdlib + ffmpeg, so the orchestrator runs it under its own `env`.
Graceful fallback: on any error → lossless-copy input→output, exit 0.

## Notes / knobs (constants in run_avs.py / the .avs bodies)

- Dust: `RestoreMotionBlocks(..., dist=1, dmode=2, gmthreshold=80, mthreshold=160)`.
- Denoise: `MDegrain2(..., thSAD=400)` over ±2 frames, `blksize=8 overlap=4`.
- Upgrade path: `RemoveDirtMC` (motion-compensated dust) for heavy/fast-motion dirt;
  `BM3DCUDA` prefilter for denoise. Both are documented future quality bumps.
- Verified on Windows 11 / AviSynth+ 3.7.5 / ffmpeg gyan.dev (--enable-avisynth).

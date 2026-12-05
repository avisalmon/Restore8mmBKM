# runners/upscale — B7 super-resolution (Real-ESRGAN)

Per-frame detail restoration + upscale via
[Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) (`RealESRGAN_x4plus`,
final factor set by `OUTSCALE` in `run_upscale.py`, default 2×).

Chosen over BasicVSR++ because BasicVSR++ needs `mmcv`/`mmagic`, which have **no
prebuilt wheel for torch 2.6 / cu124** (would require Python 3.11 + torch 2.1 +
a fragile mmcv/mmagic stack). Real-ESRGAN installs on our standard stack with no
mmcv and runs on the GPU. Trade-off: per-frame (no temporal model), so it can
shimmer slightly in motion vs BasicVSR++. A temporal upgrade can come later.

Tracked in git: **`run_upscale.py`** + this README.
NOT tracked (regenerable): `env/`, `weights/*.pth`.

## Rebuild the runner

From `runners/upscale/`:

```powershell
# CUDA venv (reuses the cu124 stack; CUDA torch FIRST so we don't get the CPU wheel)
py -3.12 -m venv env
.\env\Scripts\python.exe -m pip install --upgrade pip
.\env\Scripts\python.exe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
.\env\Scripts\python.exe -m pip install realesrgan

# REQUIRED PATCH: basicsr imports a torchvision API removed in torchvision>=0.17.
# Edit env\Lib\site-packages\basicsr\data\degradations.py line 8:
#   from torchvision.transforms.functional_tensor import rgb_to_grayscale
# ->
#   from torchvision.transforms.functional import rgb_to_grayscale

# weights
mkdir weights
curl -L -o weights\RealESRGAN_x4plus.pth https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth

# sanity
.\env\Scripts\python.exe -c "import torch; from realesrgan import RealESRGANer; assert torch.cuda.is_available(); print('OK')"
```

## Runner contract

```
env\Scripts\python.exe run_upscale.py --stage upscale --in IN.mkv --out OUT.mkv [--log LOG]
```

Streams frames through ffmpeg (decode → model → encode), so only one frame is in
RAM at a time; the model is **tiled** (`TILE=512`) and **fp16** to fit the x4
intermediate in 8 GB VRAM. Output is lossless FFV1 at the source fps, upscaled by
`OUTSCALE`. Graceful fallback: on any error → lossless-copy input→output, exit 0.

## Notes

- `OUTSCALE` / `TILE` / `HALF` are constants in `run_upscale.py`.
- On very soft / un-denoised 8 mm, the detail gain is modest — SR has little real
  detail to recover and amplifies grain. It performs best **after denoise (B5)**
  (spec: "denoise before super-resolution").
- Upscaling does **not** improve KEEP face detection: KEEP downsizes each frame to
  640 px before detecting, so a bigger frame doesn't make faces bigger *to the
  detector*. Fix few-faces via KEEP's detection resolution, not here.
- Verified on Windows 11 / Python 3.12 / torch 2.6.0+cu124 / RTX 4060 (8 GB).

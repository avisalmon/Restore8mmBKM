# runners/rife — B12 frame interpolation (Practical-RIFE)

Doubles the frame rate (2×, e.g. 20 → 40 fps) by synthesizing a middle frame
between each consecutive pair, so old choppy home-movie motion becomes smooth.
Uses [Practical-RIFE](https://github.com/hzwer/Practical-RIFE) (model 4.25) on the
GPU. Run **per shot** by the orchestrator so it never interpolates across a scene
cut (which would morph between unrelated frames).

Tracked in git: **`run_rife.py`** + this README.
NOT tracked (regenerable): `env/`, `repo/` (incl. the downloaded `train_log/`).

## Rebuild

From `runners/rife/`:

```powershell
git clone --depth 1 https://github.com/hzwer/Practical-RIFE.git repo

py -3.12 -m venv env
.\env\Scripts\python.exe -m pip install --upgrade pip
.\env\Scripts\python.exe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
.\env\Scripts\python.exe -m pip install opencv-python tqdm gdown

# model 4.25 (a zip containing train_log/ = arch code + flownet.pkl) -> into repo/
.\env\Scripts\python.exe -m gdown 1ZKjcbmt1hypiFprJPIKW0Tt0lr_2i7bg -O model.zip
# extract, then move the train_log/ folder to repo\train_log\

.\env\Scripts\python.exe -c "import torch; assert torch.cuda.is_available(); print('CUDA OK')"
```

`from train_log.RIFE_HDv3 import Model` requires `repo/train_log/` and the model
loads `flownet.pkl` relative to cwd, so `run_rife.py` chdir's into `repo/`.

## Runner contract

```
env\Scripts\python.exe run_rife.py --stage interpolate --in IN.mkv --out OUT.mkv [--log LOG]
```

Streams frames through ffmpeg (decode → model → encode); output is lossless FFV1
at **2× the source fps**. Graceful fallback: on any error → lossless-copy
input→output, exit 0. Note: the output fps change flows through reassemble +
encode (neither hardcodes fps).

## Notes / knobs

- `SCALE` (run_rife.py) = RIFE flow scale; drop to 0.5 if VRAM is tight on large
  frames. Input is padded to a multiple of 64 (RIFE 4.x).
- Fast: ~14 s for 80 frames at 1728×1296 on an RTX 4060.
- "Faithful" purists may prefer interpolation OFF (preserves film cadence) — set
  `"interpolate": { "enabled": false }` in `config/faithful.json`.
- Verified on Windows 11 / Python 3.12 / torch 2.6.0+cu124 / RTX 4060.

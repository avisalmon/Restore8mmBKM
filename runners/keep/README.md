# runners/keep — B8 face restoration (KEEP)

Video-native face restoration via [KEEP](https://github.com/jnjaby/KEEP)
(ECCV 2024). Restores recognizable faces per shot, with temporal coherence from
its Kalman-inspired flow propagation (GMFlow).

Tracked in git: **`run_keep.py`** (our runner) + this README.
NOT tracked (regenerable, large — rebuild with the steps below):
`repo/` (cloned source + ~800 MB weights) and `env/` (CUDA venv).

## Rebuild the runner

From `runners/keep/`:

```powershell
# 1. clone KEEP source WITH the GMFlow submodule (required for inference)
git clone --recursive https://github.com/jnjaby/KEEP.git repo

# 2. CUDA venv named `env` (CUDA torch FIRST — plain `pip install torch`
#    pulls the CPU-only wheel on Windows and silently runs on CPU)
py -3.12 -m venv env
.\env\Scripts\python.exe -m pip install --upgrade pip
.\env\Scripts\python.exe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
.\env\Scripts\python.exe -m pip install -r repo\requirements.txt

# 3. build KEEP's bundled basicsr (run from the repo dir)
cd repo; ..\env\Scripts\python.exe setup.py develop; cd ..

# 4. sanity: CUDA must be available
.\env\Scripts\python.exe -c "import torch; assert torch.cuda.is_available(); print('CUDA OK', torch.cuda.get_device_name(0))"
```

Model weights (KEEP 605 MB, RetinaFace 104 MB, ParseNet 81 MB) auto-download to
`repo/weights/` on first inference.

## Runner contract

```
env\Scripts\python.exe run_keep.py --stage faces --in IN.mkv --out OUT.mkv [--log LOG]
```

Decodes the lossless input to PNG frames (KEEP's CLI won't read `.mkv`), runs
KEEP (cwd=repo for its relative weight paths), then re-encodes the pasted-back
`final_results` frames to lossless FFV1 at the source fps. The orchestrator
invokes it for the `faces` stage.

**Graceful fallback:** if KEEP errors, finds no faces, or returns a different
frame count, the runner lossless-copies input → output and exits 0 — so a
face-free shot (landscape, objects) passes through untouched instead of failing
the reel.

## Required patches (re-apply after re-cloning `repo/`)

KEEP's default face detection is too conservative for soft/distant 8mm faces.
Two small patches expose tuning knobs that `run_keep.py` drives via env vars:

1. `repo/facelib/utils/face_restoration_helper.py` — in `get_face_landmarks_5`,
   the detector call:
   ```python
   bboxes = self.face_detector.detect_faces(input_img)
   # -> read a tunable confidence (default 0.8 rejects soft faces):
   _conf = float(os.environ.get('KEEP_CONF_THRESHOLD', '0.8'))
   bboxes = self.face_detector.detect_faces(input_img, conf_threshold=_conf)
   ```
2. `repo/inference_keep.py` — the `get_face_landmarks_5(...)` call:
   ```python
   eye_dist_threshold=5
   # -> read a tunable min eye distance:
   eye_dist_threshold=float(os.environ.get('KEEP_EYE_DIST', '5'))
   ```

`run_keep.py` sets `KEEP_CONF_THRESHOLD` / `KEEP_EYE_DIST` (constants
`CONF_THRESHOLD`, `EYE_DIST`) so the knobs live in our tracked code.

## Notes / knobs

- `MAX_LENGTH` (in `run_keep.py`) caps the temporal chunk for VRAM. KEEP stacks
  every face crop onto the GPU at once, so very long shots can OOM on 8 GB —
  lower this if needed.
- KEEP restores the **largest center face** per frame (`only_center_face`); it is
  not a crowd/multi-face restorer.
- `fidelity` / `reference_guided` in the preset are CodeFormer-style knobs and do
  not apply to KEEP; they are ignored here.
- Verified on Windows 11 / Python 3.12 / torch 2.6.0+cu124 / RTX 4060 (8 GB).

# runners/ — isolated model environments

Each heavy/conflicting model lives here in its **own folder with its own venv
named `env`** and its own `requirements.txt`. The orchestrator never imports
them — it calls each as a **subprocess** using that runner's own interpreter:

```
runners/<name>/env/Scripts/python.exe  runners/<name>/run_<name>.py  --in A.mkv --out B.mkv
```

This is the whole point of the architecture: KEEP's torch can't break
BasicVSR++'s, and neither can touch the orchestrator's `env`.

## GPU / CUDA — non-negotiable for model runners

This is a **GPU project** (RTX 4060 Laptop, 8GB). Every model runner here must run
on CUDA, not CPU. The trap: on Windows, plain `pip install torch` installs the
**CPU-only** wheel — a GPU project then silently runs on CPU. Avoid it:

- Install torch from the CUDA wheel index, e.g.
  `pip install torch --index-url https://download.pytorch.org/whl/cu124`
  (match the CUDA version to the installed driver; 610.x supports cu124+).
- Each runner must **assert CUDA at startup** and fail loudly if it's missing:
  `assert torch.cuda.is_available(), "runner requires CUDA"`.
- Respect the 8GB VRAM budget: tiling / BlockSwap / GGUF / fp16 as the model
  needs (this is why SeedVR2 uses GGUF+BlockSwap and BasicVSR++ runs tiled).
- The orchestrator's own `env` stays torch-free forever — GPU lives only here.

The orchestrator preflight (`doctor.py`) already gates on NVIDIA driver >= 570 and
verifies NVENC, so the host GPU is checked before any reel is processed.

## Runner contract (file-based, no pipes)

Every runner script accepts at minimum:

```
--stage NAME --in PATH --out PATH [--log PATH]
```

reads the lossless input, writes a lossless output, and exits 0 on success.
See `_stub/run_stage.py` for the reference implementation.

## Planned runners

| Folder          | Model(s)                          | Phase | Status         |
|-----------------|-----------------------------------|-------|----------------|
| `_stub/`        | pass-through (proves dispatch)    | 0     | **done**       |
| `vapoursynth/`  | TemporalDegrain2 + BM3DCUDA, SpotLess, BasicVSR++ | 3–4 | env TBD |
| `keep/`         | KEEP face restoration             | 2     | env TBD        |
| `diffusion_sr/` | SeedVR2 / FlashVSR (hero clips)   | 4     | env TBD        |
| `propainter/`   | border de-crop + severe inpaint   | 5     | env TBD        |

Until a runner's real env exists, the orchestrator points that stage at the
stub (`runner: None`), so the full pipeline runs end-to-end with no models.

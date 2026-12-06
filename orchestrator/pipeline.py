"""
pipeline.py — the orchestrator ("the boss").

It never imports a model. It builds a job grid of (shot x stage), runs cheap
classical stages in-process, dispatches heavy/conflicting stages as SUBPROCESSES
into their own runner env, hands every result off as a lossless file, and records
each cell in a resumable JSON manifest.

PHASE 0 status:
  * shot detection      -> single-shot stub (shots.py)
  * per-shot stages     -> pass-through stubs (in-proc copy, or subprocess stub)
  * reassemble + encode -> REAL (encode is the one real stage)

A recipe (recipes/<name>.json) defines the FLOW (ordered stages) + parameters;
the CLI defines the per-run bits (which input, what to cut). See --help for the
full file/folder conventions.

Run:
  python -m orchestrator.pipeline scan.mp4 --recipe faithful --clean
  python -m orchestrator.pipeline scan.mp4 --cut 0:33-0:35 --clean   # experiment
  python -m orchestrator.pipeline scan.mp4 --recipe modern --clean
  python -m orchestrator.pipeline --doctor                           # checks only
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import analyze, cut, doctor, ffio, shots
from . import state
# denoise (B5) now runs via the AviSynth runner; stages/denoise.py (hqdn3d) is
# kept as a classical fallback but no longer wired in-proc.
from .stages import color, encode, grain, light, photometric, sharpen, stabilize

ROOT = Path(__file__).resolve().parent.parent
from orchestrator.paths import OUT, WORK, INPUTS, USER_RECIPES  # noqa: E402  (my_reels/, see paths.py)
CONFIG = ROOT / "config"
STUB_RUNNER = ROOT / "runners" / "_stub" / "run_stage.py"

# Real model runners (isolated env + script). A subproc stage with no runner
# falls back to the stub (still proves separate-process, file-based dispatch).
KEEP_PY = ROOT / "runners" / "keep" / "env" / "Scripts" / "python.exe"   # B8 faces
KEEP_SCRIPT = ROOT / "runners" / "keep" / "run_keep.py"
UPSCALE_PY = ROOT / "runners" / "upscale" / "env" / "Scripts" / "python.exe"  # B7
UPSCALE_SCRIPT = ROOT / "runners" / "upscale" / "run_upscale.py"
# AviSynth restore runner (B5 denoise + B6 dust). Needs no special env — just
# stdlib + ffmpeg(--enable-avisynth) — so it runs under the orchestrator's python.
AVS_PY = ROOT / "env" / "Scripts" / "python.exe"
AVS_SCRIPT = ROOT / "runners" / "avisynth" / "run_avs.py"
RIFE_PY = ROOT / "runners" / "rife" / "env" / "Scripts" / "python.exe"  # B12 interpolate
RIFE_SCRIPT = ROOT / "runners" / "rife" / "run_rife.py"

# Per-shot pipeline stages, in execution order.
#   kind="inproc"  -> classical, runs in the orchestrator env
#   kind="subproc" -> heavy/conflicting, dispatched to a runner env via subprocess
#   runner/script  -> that runner's python.exe + entry script (None -> stub)
# Note ordering: scratch (dust) runs BEFORE denoise — RemoveDirt detects dirt by
# temporal difference, so it must see the un-denoised clip ("put other filters
# after RemoveDirt", RemoveDirt docs). Both run via the AviSynth runner.
STAGES = [
    {"name": "stabilize",   "kind": "inproc"},
    {"name": "photometric", "kind": "inproc"},
    {"name": "scratch",     "kind": "subproc",
     "runner": str(AVS_PY), "script": str(AVS_SCRIPT)},        # B6 dust (RemoveDirt)
    {"name": "denoise",     "kind": "subproc",
     "runner": str(AVS_PY), "script": str(AVS_SCRIPT)},        # B5 denoise (MDegrain2)
    {"name": "light",       "kind": "inproc"},                 # tone: black-point/veil, contrast, gamma
    {"name": "upscale",     "kind": "subproc",
     "runner": str(UPSCALE_PY), "script": str(UPSCALE_SCRIPT)},
    {"name": "sharpen",     "kind": "inproc"},               # CAS, after upscale
    {"name": "faces",       "kind": "subproc",
     "runner": str(KEEP_PY), "script": str(KEEP_SCRIPT)},
    {"name": "color",       "kind": "inproc"},
    {"name": "interpolate", "kind": "subproc",                 # B12 RIFE 2x fps
     "runner": str(RIFE_PY), "script": str(RIFE_SCRIPT)},
    {"name": "grain",       "kind": "inproc"},                 # B11 grain re-inject (last)
]
STAGE_NAMES = [s["name"] for s in STAGES]

# The stage REGISTRY: the code owns the stage implementations; a recipe only
# composes them by name (it cannot invent a stage). This is the boundary that
# keeps recipes powerful but safe.
STAGE_REGISTRY = {s["name"]: s for s in STAGES}


# The keys that only choose a code path. They are carried by the impl tag (below), so
# they stay OUT of the parameter hash: an old shot made with the implicit default keeps
# its cache when a recipe later spells that default out.
MODE_KEYS = {"grain": {"model"}, "stabilize": {"edges"}, "scratch": {"method"}, "faces": {"mode"}}


def hash_params(name: str, params: dict) -> dict:
    return {k: v for k, v in params.items() if k not in MODE_KEYS.get(name, ())}


def impl_version(name: str, params: dict) -> str:
    """The implementation tag that goes into a stage's cache key. A stage that keeps its
    old code path behind a parameter keeps the old tag for it, so turning a new model on
    in one recipe never invalidates the shots other recipes already finished."""
    if name == "grain":
        return "noise-v1" if str(params.get("model", "film")) == "noise" else "film-v1"
    if name == "stabilize":
        return "v2" if str(params.get("edges", "still")) == "wobble" else "v3-still"
    if name == "scratch":
        return ("spotless-descratch-v1" if str(params.get("method", "removedirt")) == "spotless"
                else "removedirt-descratch-v1")
    if name == "faces":
        return "keep-tracks-v1" if str(params.get("mode", "whole")) == "tracks" else "keep-v3"
    return STAGE_IMPL_VERSION.get(name, "stub")

RECIPES = ROOT / "recipes"       # dedicated folder of recipe JSONs


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def resolve_input(name: str) -> Path:
    """A bare filename resolves to my_reels/scans/<name>; a real path is used as-is."""
    p = Path(name)
    if p.exists():
        return p
    cand = INPUTS / name
    return cand if cand.exists() else p


def load_recipe(name_or_path: str) -> dict:
    """Load + validate a recipe. A bare name resolves to recipes/<name>.json."""
    p = Path(name_or_path)
    if not p.exists():
        for folder in (USER_RECIPES, RECIPES):   # the user's own tweaks win
            cand = folder / f"{name_or_path}.json"
            if cand.exists():
                p = cand
                break
    if not p.exists():
        known = ", ".join(sorted(f.stem for f in RECIPES.glob("*.json"))) or "(none)"
        raise SystemExit(f"recipe not found: {name_or_path!r} "
                         f"(looked in {RECIPES}; available: {known})")
    # utf-8-sig tolerates a BOM (PowerShell's Set-Content -Encoding utf8 adds one).
    data = json.loads(p.read_text(encoding="utf-8-sig"))
    data.setdefault("name", p.stem)
    validate_recipe(data, p.name)
    return data


def validate_recipe(data: dict, fname: str) -> None:
    """Fail fast on a malformed recipe; warn on suspicious stage ordering."""
    pipe = data.get("pipeline")
    if not isinstance(pipe, list) or not pipe:
        raise SystemExit(f"recipe {fname}: needs a non-empty 'pipeline' list")
    names = []
    for i, entry in enumerate(pipe):
        st = (entry or {}).get("stage")
        if st not in STAGE_REGISTRY:
            raise SystemExit(
                f"recipe {fname}: pipeline[{i}] unknown stage {st!r}. "
                f"Known stages: {', '.join(STAGE_REGISTRY)}")
        if not isinstance(entry.get("params", {}), dict):
            raise SystemExit(f"recipe {fname}: pipeline[{i}] 'params' must be an object")
        if "when" in entry:
            if not isinstance(entry["when"], dict):
                raise SystemExit(f"recipe {fname}: pipeline[{i}] 'when' must be an object of gates")
            analyze.validate_gate(entry["when"], f"recipe {fname}: pipeline[{i}] ({st})")
        names.append(st)
    # soft ordering sanity — warn, don't block (the recipe author may know better)
    idx = {n: i for i, n in enumerate(names)}
    if "scratch" in idx and "denoise" in idx and idx["scratch"] > idx["denoise"]:
        log("WARNING: recipe runs 'scratch' (dust) AFTER 'denoise' — dust detection "
            "expects the un-denoised clip.")
    if "sharpen" in idx and "upscale" in idx and idx["sharpen"] < idx["upscale"]:
        log("WARNING: recipe runs 'sharpen' before 'upscale' — usually sharpen after.")
    if "grain" in idx and idx["grain"] != len(names) - 1:
        log("WARNING: recipe 'grain' is not the last stage — re-grain is normally last.")


# In-proc classical stages with a real implementation. Anything not listed here
# falls back to a lossless pass-through.
INPROC_IMPL = {
    "stabilize": stabilize.run,       # B3
    "photometric": photometric.run,   # B4
    "light": light.run,               # tone / veil-lift
    "sharpen": sharpen.run,           # CAS sharpening
    "color": color.run,               # B9
    "grain": grain.run,               # B11 grain re-injection
}

# Implementation version per stage, folded into the cache key. Stages absent here
# are stubs ("stub"). Bump a stage's tag whenever its implementation changes so
# the manifest re-runs it even when the params are unchanged — otherwise turning a
# stub into a real stage (same params) would silently reuse the stale stub output.
STAGE_IMPL_VERSION = {
    "stabilize": "v3-still",      # v3: edges kept still by a per-shot crop (edges=still); edges=wobble keeps v2
    "photometric": "v1",
    "scratch": "spotless-descratch-v1",     # motion-compensated median (SpotLess idea); method=removedirt keeps the old tag
    "denoise": "mdegrain3-v2",    # v2: strength-driven thSAD + matched chroma denoise
    "light": "levels-eq-v4",      # v4: + black_strength scaler (gentler auto lift)
    "sharpen": "cas-unsharp-v1",  # CAS + unsharp mask (classical CV sharpening)
    "color": "v4",                # v4: + saturation/contrast eq pop (layer 4)
    "upscale": "realesrgan-v2",   # v2: params (outscale, fit-back-to-source) via STAGE_PARAMS
    "faces": "keep-v3",   # whole-frame KEEP behind a face-size gate; mode=tracks is keep-tracks-v1 (every face, per track)
    "interpolate": "rife-v1",     # B12 RIFE 2x frame interpolation
    "grain": "film-v1",           # film: midtone-weighted, sized, low chroma; model=noise keeps noise-v1
}


def dispatch_inproc(stage: str, src: Path, dst: Path, log_path: Path,
                    params: dict | None = None) -> None:
    """Route a classical stage to its implementation; stub stages pass through."""
    impl = INPROC_IMPL.get(stage)
    if impl is None:
        ffio.copy_lossless(src, dst, log_path)
    else:
        impl(src, dst, params or {}, log_path)


def dispatch_subproc(stage: str, runner: str | None, src: Path, dst: Path,
                     log_path: Path, script: str | None = None,
                     params: dict | None = None) -> None:
    """
    Dispatch a stage to a SEPARATE PROCESS that talks only through files.
    runner=None  -> this interpreter runs the stub (still a separate process).
    runner/script set -> that runner's env runs its own script (e.g. KEEP faces).

    The recipe's stage params are handed over in the STAGE_PARAMS env var (JSON) —
    an env var rather than a CLI flag so runners that ignore params need no change
    to their arg contract. A runner opts in by reading os.environ['STAGE_PARAMS'].
    """
    python = runner or sys.executable
    runner_script = script or str(STUB_RUNNER)
    env = {**os.environ, "STAGE_PARAMS": json.dumps(params or {})}
    rc = subprocess.run(
        [python, runner_script,
         "--stage", stage, "--in", str(src), "--out", str(dst), "--log", str(log_path)],
        stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, env=env,
    ).returncode
    if rc != 0:
        raise RuntimeError(f"subprocess stage '{stage}' failed (rc={rc}); see {log_path}")


def run(input_path: Path, recipe: dict, reset: bool, skip_doctor: bool,
        ranges: list[cut.Range] | None = None, clean: bool = False) -> int:
    stem = input_path.stem
    recipe_name = recipe.get("name", "recipe")
    # Each (input, recipe, cut) is its own isolated resumable job. Keying the work
    # dir by recipe matters: different recipes must not share a manifest (their
    # stage caches would thrash) nor a final-output short-circuit (a completed shot
    # from recipe A must never be reused for recipe B). A cut also gets its own job
    # (it changes the master's content and the detected shot list).
    run_key = f"{stem}__{recipe_name}"
    if ranges:
        cut_sig = state.params_hash({"ranges": [[r.start, r.end] for r in ranges]})[:8]
        run_key += f"__cut{cut_sig}"
    job_dir = WORK / run_key
    logs = job_dir / "logs"
    shots_dir = job_dir / "shots"
    cut_master = job_dir / "cut.mkv"
    master = job_dir / "master.mkv"
    manifest_path = job_dir / "manifest.json"

    # Output convention: my_reels/restored/<input>/ holds every result for this input;
    # each run's files are named <input>_<recipe>_<timestamp> so recipes and repeat
    # runs never clobber each other.
    ts = time.strftime("%y%m%d-%H%M%S")
    out_dir = OUT / stem
    out_stem = f"{stem}_{recipe_name}_{ts}"

    if reset and job_dir.exists():
        log(f"--reset: removing {job_dir}")
        shutil.rmtree(job_dir)

    job_dir.mkdir(parents=True, exist_ok=True)
    logs.mkdir(exist_ok=True)

    # --- preflight --------------------------------------------------------
    if not skip_doctor:
        rep = doctor.check(verbose=True)
        if not rep.healthy:
            log("Preflight FAILED — fix the [FAIL] items above (or pass --no-doctor). Aborting.")
            return 1

    # Every runner the recipe needs must be installed, or the run would fail hours in.
    part_of = {"scratch": "avisynth", "denoise": "avisynth", "upscale": "upscale",
               "faces": "keep", "interpolate": "rife"}
    plugins = ROOT / "runners" / "avisynth" / "plugins" / "mvtools2.dll"
    missing = sorted({part_of[e["stage"]] for e in recipe["pipeline"] if e["stage"] in part_of
                      and not (plugins.exists() if part_of[e["stage"]] == "avisynth"
                               else Path(STAGE_REGISTRY[e["stage"]]["runner"]).exists())})
    if missing:
        log(f"Recipe '{recipe_name}' needs runner(s) not installed yet: {', '.join(missing)}. "
            f"Run: .\\env\\Scripts\\python.exe scripts\\setup_runners.py {' '.join(missing)}")
        return 1

    if not input_path.exists():
        log(f"Input not found: {input_path}")
        return 1

    # The ordered stage list IS the flow (recipe-defined). Absence = skipped.
    active = [(e["stage"], e.get("params", {})) for e in recipe["pipeline"]]
    active_names = [n for n, _ in active]
    gates = {e["stage"]: e["when"] for e in recipe["pipeline"] if e.get("when")}
    log(f"recipe '{recipe_name}': {' -> '.join(active_names)}"
        + (f"  (gated: {', '.join(gates)})" if gates else ""))

    # A signature of the WHOLE per-shot recipe (ordered stages + params + impl
    # versions + gates). The --clean resume short-circuit reuses a completed shot only
    # when this matches what produced it — so editing a recipe (tuning) correctly
    # re-runs instead of silently reusing the stale output.
    recipe_sig = state.params_hash({
        "pipeline": [[n, hash_params(n, p)] for n, p in active],
        "impls": {n: impl_version(n, p) for n, p in active},
        "gates": gates,
    })

    m = state.Manifest.load_or_create(manifest_path, source=str(input_path),
                                      mode=recipe_name)

    REEL = "_reel"

    # --- B0 cut & stitch (optional, reel-level, resumable) ----------------
    # Keep only the requested time ranges and stitch them into a shorter clip;
    # everything downstream then works on that clip alone. Changing the ranges
    # re-cuts and invalidates ingest (its input content changed).
    cut_ran = False
    ingest_src = input_path
    if ranges:
        cut_h = state.params_hash(
            {"src": str(input_path), "ranges": [[r.start, r.end] for r in ranges]}
        )
        if m.is_valid(REEL, "cut", cut_h):
            log(f"cut: cached -> {cut_master.name}")
        else:
            kept = sum(r.dur for r in ranges)
            log(f"cut: keeping {len(ranges)} range(s), ~{kept:g}s -> cut.mkv")
            cut.cut_to_ffv1(input_path, ranges, cut_master, logs / "cut.log",
                            keep_audio=cut.has_audio(input_path))
            m.mark(REEL, "cut", state.DONE, cut_master, cut_h)
            m.save()
            cut_ran = True
        ingest_src = cut_master

    # --- B1 ingest (reel-level, resumable) --------------------------------
    ingest_h = state.params_hash(
        {"src": str(ingest_src),
         "ranges": [[r.start, r.end] for r in ranges] if ranges else None}
    )
    if m.is_valid(REEL, "ingest", ingest_h) and not cut_ran:
        log(f"ingest: cached -> {master.name}")
    else:
        log(f"ingest: {ingest_src.name} -> lossless master.mkv")
        ffio.transcode_to_ffv1(ingest_src, master, logs / "ingest.log")
        m.mark(REEL, "ingest", state.DONE, master, ingest_h)
        m.save()

    # Probing an FFV1 master means decoding all of it to count frames (7 minutes for
    # 16 minutes of film), and shot detection is another 6; both depend only on the
    # master, so a resumed run reads them from the manifest instead.
    cached = m.data.get("master_cache") or {}
    if cached.get("ingest_h") == ingest_h and cached.get("info") and cached.get("shots"):
        info = ffio.VideoInfo(**cached["info"])
        detected = [shots.Shot(**s) for s in cached["shots"]]
        log(f"master: {info.size} @ {info.fps:.3f}fps, {info.nframes} frames (cached)")
        log(f"shots: {len(detected)} (cached)")
    else:
        info = ffio.probe(master)
        log(f"master: {info.size} @ {info.fps:.3f}fps, {info.nframes} frames")
        # --- B2 shot detection --------------------------------------------
        detected = shots.detect_shots(master, info=info)
        log(f"shots: detected {len(detected)} via AdaptiveDetector")
        m.data["master_cache"] = {
            "ingest_h": ingest_h, "info": dataclasses.asdict(info),
            "shots": [dataclasses.asdict(s) for s in detected]}
    m.register_shots([s.id for s in detected])
    m.save()

    # --- reel-level colour prior (December 2026, tier 2 item 6) -------------
    # A colour stage with reference="reel" balances every shot toward the reel's own
    # white balance (the median of all shots' gray-world gains) instead of each shot
    # alone. The prior depends only on the master and the colour params, so it is
    # cached in the manifest; it is injected into the stage's params, which puts it in
    # the cache key and the recipe signature (a new prior re-runs the colour stage).
    for i, (name, sparams) in enumerate(active):
        if name == "color" and str(sparams.get("reference", "")) == "reel":
            prior_sig = state.params_hash({"_ingest": ingest_h, "clip_percent": sparams.get("clip_percent", 0.5),
                                           "neutral_wb": sparams.get("neutral_wb", False),
                                           "neutral_sat": sparams.get("neutral_sat", 0.15), "_v": "wb-prior-v1"})
            cache = (m.data.get("master_cache") or {}).get("color_prior") or {}
            if cache.get("sig") == prior_sig:
                prior = cache["prior"]
                log(f"color: reel white-balance prior (cached): gains B/G/R = {prior['gains']}")
            else:
                prior = color.reel_prior(master, [(s.start_frame, s.end_frame) for s in detected], info.fps,
                                         sparams, log=log)
                m.data.setdefault("master_cache", {})["color_prior"] = {"sig": prior_sig, "prior": prior}
                m.save()
            active[i] = (name, {**sparams, "_reel_gains": prior["gains"]})
    recipe_sig = state.params_hash({
        "pipeline": [[n, hash_params(n, p)] for n, p in active],
        "impls": {n: impl_version(n, p) for n, p in active},
        "gates": gates,
    })

    # --- per-shot grid ----------------------------------------------------
    # If anything upstream actually re-runs, the reel-level steps that consume
    # it (reassemble -> encode) must redo too, even though their own param hash
    # is unchanged — their *inputs' content* changed.
    upstream_ran = False
    final_shot_files: list[Path] = []
    final_name = active_names[-1]  # last stage in the recipe (its output is reassembled)

    # --clean disk rule (December 2026, after a full reel nearly filled the disk):
    # the lossless final of ONE shot is 1-2 GB, so 260 of them are 300 GB. Each shot
    # is therefore encoded to its mp4 tiers the moment its chain finishes, its lossless
    # files are deleted, and the reel is stitched at the end by stream copy. The disk
    # holds one shot's worth of lossless files at a time, and a resumed run reuses the
    # small encoded segments, never a lossless final.
    enc_params = recipe.get("encode", {})
    SEG_TIERS = ("viewing", "sharing")
    seg_enc_h = state.params_hash({**enc_params, "_recipe": recipe_sig, "_mode": "per-shot"})
    segment_tiers: dict[str, list[Path]] = {t: [] for t in SEG_TIERS}

    def fold_shot(shot_id: str, sdir: Path, final: Path) -> None:
        log(f"{shot_id}/encode: shot -> mp4 tiers, lossless files deleted")
        outs = encode.encode_all(final, sdir, "enc", params=enc_params, log_dir=sdir,
                                 skip_archival=True)
        m.mark(shot_id, "encode", state.DONE, sdir / "enc.viewing.mp4", seg_enc_h)
        m.data["shots"][shot_id]["encode"]["outputs"] = outs
        m.save()
        for f in sdir.glob("*.mkv"):
            try:
                f.unlink()
            except OSError:
                pass
        for t in SEG_TIERS:
            segment_tiers[t].append(sdir / f"enc.{t}.mp4")

    for shot in detected:
        sdir = shots_dir / shot.id
        sdir.mkdir(parents=True, exist_ok=True)

        # Resume short-circuit for --clean long runs: if this shot's FINAL stage
        # output already exists, the manifest marks it done, AND it was produced by
        # the SAME recipe (signature match), reuse it without re-running the chain.
        # Under --clean a completed shot's intermediates are gone, so this lets a
        # crashed reel resume at the first unfinished shot — while the signature
        # check ensures a recipe edit (tuning) still forces a proper re-run.
        final_out = sdir / f"{final_name}.mkv"
        if clean and m.is_valid(shot.id, "encode", seg_enc_h) and \
                all((sdir / f"enc.{t}.mp4").exists() for t in SEG_TIERS):
            log(f"{shot.id}: done (resume) -> encoded segments")
            for t in SEG_TIERS:
                segment_tiers[t].append(sdir / f"enc.{t}.mp4")
            continue
        if clean and final_out.exists() and \
                m.cell(shot.id, final_name).get("status") == state.DONE and \
                m.data.get("recipe_sigs", {}).get(shot.id) == recipe_sig:
            log(f"{shot.id}: done (resume) -> reuse {final_name}")
            fold_shot(shot.id, sdir, final_out)
            continue

        # extract segment (resumable). The segment hash carries the reel master's
        # fingerprint (ingest_h) so ANY upstream change — new cut ranges, a new
        # source — re-cuts the segment even when the shot's frame span is unchanged.
        seg = sdir / "segment.mkv"
        seg_h = state.params_hash({"start": shot.start_frame, "end": shot.end_frame,
                                   "_master": ingest_h})
        if m.is_valid(shot.id, "segment", seg_h):
            log(f"{shot.id}/segment: cached")
        else:
            shots.extract_segment(master, shot, seg, logs / f"{shot.id}_segment.log",
                                  fps=info.fps, total_frames=info.nframes)
            m.mark(shot.id, "segment", state.DONE, seg, seg_h)
            m.save()
            upstream_ran = True

        # Chain an upstream fingerprint through the stages: each stage's cache key
        # includes the identity of its input (the prior stage's key, seeded by the
        # segment hash). A change anywhere upstream therefore cascades invalidation
        # down the whole chain instead of a stage falsely reusing a stale output.
        # Per-shot facts (faces, motion, light) for the gates and for the record.
        # Cheap, CPU, cached on the segment's identity.
        features: dict = {}
        if gates:
            an_h = state.params_hash({"_seg": seg_h, "_impl": analyze.VERSION})
            cell = m.cell(shot.id, "analyze")
            if cell.get("status") == state.DONE and cell.get("params_hash") == an_h:
                features = cell.get("features", {})
            else:
                features = analyze.shot_features(seg, logs / f"{shot.id}_analyze.log")
                m.mark(shot.id, "analyze", state.DONE, seg, an_h)
                m.data["shots"][shot.id]["analyze"]["features"] = features
                m.save()
            log(f"{shot.id}: " + ", ".join(f"{k}={v}" for k, v in features.items()))

        upstream_h = seg_h
        prev = seg
        for name, sparams in active:
            st = STAGE_REGISTRY[name]
            allowed, why = analyze.gate_ok(features, gates.get(name))
            phash = state.params_hash({**hash_params(name, sparams), "_kind": st["kind"],
                                       "_impl": impl_version(name, sparams),
                                       "_in": upstream_h, "_gate": allowed})
            dst = sdir / f"{name}.mkv"
            lp = logs / f"{shot.id}_{name}.log"

            if m.is_valid(shot.id, name, phash):
                log(f"{shot.id}/{name}: cached (skip)")
                prev = Path(m.cell(shot.id, name)["output_path"])
                upstream_h = phash
                continue

            if not allowed:
                # The gate says this shot does not need the stage: hand the previous
                # output straight on (no copy), and remember why.
                log(f"{shot.id}/{name}: skipped by gate ({why})")
                m.invalidate_from(shot.id, active_names, name)
                m.mark(shot.id, name, state.DONE, prev, phash)
                m.data["shots"][shot.id][name]["gated"] = why
                m.save()
                upstream_h = phash
                upstream_ran = True
                continue

            # params or input changed (or never run) -> invalidate this stage onward
            m.invalidate_from(shot.id, active_names, name)
            m.mark(shot.id, name, state.RUNNING)
            m.save()

            log(f"{shot.id}/{name}: running [{st['kind']}]")
            if st["kind"] == "inproc":
                dispatch_inproc(name, prev, dst, lp, sparams)
            else:
                dispatch_subproc(name, st.get("runner"), prev, dst, lp,
                                 st.get("script"), params=sparams)

            m.mark(shot.id, name, state.DONE, dst, phash)
            m.save()
            prev = dst
            upstream_h = phash
            upstream_ran = True

        final_shot_files.append(prev)
        # Record which recipe produced this shot's final, so the resume
        # short-circuit only reuses it for an identical recipe (see above).
        m.data.setdefault("recipe_sigs", {})[shot.id] = recipe_sig
        m.save()

        # Disk control for long reels: encode this shot now and delete its lossless
        # files (see the --clean disk rule above). Trade-off: a later settings change
        # re-runs the shot from its segment (no mid-chain resume).
        if clean:
            fold_shot(shot.id, sdir, prev)

    # --- reassemble + encode ----------------------------------------------
    if clean:
        # Disk-safe stitch: the shots are already encoded; join them by stream copy.
        # No lossless reassembled master and no FFV1 archival tier are ever written
        # (each would be hundreds of GB for a 16-minute 1080p reel).
        enc_h = state.params_hash({"_segments": [str(p) for p in segment_tiers["viewing"]],
                                   "_mode": "concat-copy-v2"})
        if m.is_valid(REEL, "encode", enc_h) and not upstream_ran:
            log("encode: cached")
            outputs = m.cell(REEL, "encode").get("outputs", {})
        else:
            log(f"stitch: joining {len(segment_tiers['viewing'])} encoded shots by stream copy")
            outputs = encode.concat_segments(segment_tiers, out_dir, out_stem, log_dir=logs)
            first = detected[0].id if detected else None
            if first:
                outputs["_viewing_encoder"] = m.cell(first, "encode").get("outputs", {}).get(
                    "_viewing_encoder", "")
            m.mark(REEL, "encode", state.DONE, out_dir / f"{out_stem}.viewing.mp4", enc_h)
            m.data["shots"][REEL]["encode"]["outputs"] = outputs
            m.save()
    else:
        reassembled = job_dir / "reassembled.mkv"
        files_key = state.params_hash({"files": [str(f) for f in final_shot_files]})
        reassemble_ran = False
        if m.is_valid(REEL, "reassemble", files_key) and not upstream_ran:
            log("reassemble: cached")
        else:
            log(f"reassemble: {len(final_shot_files)} shot(s) -> reassembled.mkv")
            shots.reassemble(final_shot_files, reassembled, logs / "reassemble.log")
            m.mark(REEL, "reassemble", state.DONE, reassembled, files_key)
            reassemble_ran = True
            m.save()

        enc_h = state.params_hash(enc_params)
        if m.is_valid(REEL, "encode", enc_h) and not reassemble_ran:
            log("encode: cached")
            outputs = m.cell(REEL, "encode").get("outputs", {})
        else:
            log("encode: producing 3 tiers (FFV1 / SVT-AV1 / x264)...")
            outputs = encode.encode_all(reassembled, out_dir, out_stem,
                                        params=enc_params, log_dir=logs)
            m.mark(REEL, "encode", state.DONE, reassembled, enc_h)
            m.data["shots"][REEL]["encode"]["outputs"] = outputs
            m.save()

    # Drop a sidecar next to the outputs recording exactly how they were made.
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"{out_stem}.recipe.json").write_text(
            json.dumps({"input": str(input_path), "recipe": recipe,
                        "cut": [[r.start, r.end] for r in ranges] if ranges else None,
                        "timestamp": ts, "outputs": outputs}, indent=2),
            encoding="utf-8")
    except OSError:
        pass

    log("DONE. Outputs:")
    for tier, path in outputs.items():
        log(f"  {tier:9s} -> {path}")
    print()
    print("Manifest summary:")
    print(m.summary(active_names))
    return 0


CONVENTIONS = """\
File & folder conventions  (every default below can be overridden by a flag)

  input       a BARE filename resolves to  my_reels/scans/<name>
              (a real relative/absolute path is used as-is)

  --recipe    a BARE name resolves to  recipes/<name>.json   (default: faithful)
              The recipe is the whole recipe: it defines the FLOW (an ordered list
              of stages) AND each stage's parameters. Stages run in the recipe's
              order; a stage that isn't listed simply doesn't run. Available stages:
                stabilize, photometric, scratch, denoise, upscale, sharpen,
                faces, color, interpolate, grain

  outputs     go to  my_reels/restored/<input>/  named  <input>_<recipe>_<timestamp>:
                <input>_<recipe>_<ts>.viewing.mp4   AV1  10-bit  (best to watch)
                <input>_<recipe>_<ts>.sharing.mp4   x264 10-bit  (most compatible)
                <input>_<recipe>_<ts>.recipe.json   the exact settings used
              The timestamp keeps recipes and repeat runs from ever clobbering.

  --cut       the B0 cut & stitch FRONT step lives on the command line, never in
              the recipe (it is per-run, input-specific):
                --cut 0:33-0:35,1:10-1:15   keeps only those spans, stitched, and
              the entire pipeline then runs on that short clip.

  recipes/    the dedicated folder of recipe JSONs (add your own, name them well)
  my_reels/work/  resumable scratch intermediates; --clean bounds its size on long reels

Examples
  python -m orchestrator.pipeline scan_zb4qFtgDwsM.mp4 --recipe faithful --clean
  python -m orchestrator.pipeline scan_zb4qFtgDwsM.mp4 --cut 0:33-0:35 --clean
  python -m orchestrator.pipeline scan_zb4qFtgDwsM.mp4 --recipe modern --clean
  python -m orchestrator.pipeline --doctor
"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m orchestrator.pipeline",
        description="MOV8mm v3 - shot-aware 8mm film restoration pipeline.",
        epilog=CONVENTIONS,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?",
                    help="source video: bare name -> my_reels/scans/<name>, or a path")
    ap.add_argument("--recipe", default="faithful", metavar="NAME",
                    help="recipe (flow + params): bare name -> recipes/<name>.json "
                         "(default: faithful)")
    ap.add_argument("--mode", metavar="NAME", help="deprecated alias for --recipe")
    ap.add_argument("--cut", "--keep", dest="cut", metavar="RANGES",
                    help="B0 cut & stitch: keep only these spans, "
                         "e.g. 0:33-0:35,1:10-1:15")
    ap.add_argument("--edl", metavar="FILE",
                    help="B0 cut from a JSON edit-list {source, keep:[[s,e],...]}")
    ap.add_argument("--clean", action="store_true",
                    help="delete per-shot intermediates as each shot finishes "
                         "(bounds disk; enables the disk-safe direct stitch)")
    ap.add_argument("--reset", action="store_true",
                    help="delete this job's work dir before running")
    ap.add_argument("--no-doctor", action="store_true", help="skip environment preflight")
    ap.add_argument("--doctor", action="store_true", help="run environment checks and exit")
    args = ap.parse_args(argv)

    if args.doctor:
        return 0 if doctor.check().healthy else 1

    # B0 cut ranges: from --cut/--keep (CLI) or --edl (JSON). An EDL may also name
    # the source, used only when no input is given on the command line.
    ranges: list[cut.Range] = []
    if args.edl:
        edl_source, ranges = cut.load_edl(args.edl)
        if not args.input:
            args.input = edl_source
    elif args.cut:
        ranges = cut.parse_keep_cli(args.cut)

    if not args.input:
        ap.error("input video required (or use --doctor)")

    recipe = load_recipe(args.mode or args.recipe)   # --mode kept as a back-compat alias
    input_path = resolve_input(args.input)
    return run(input_path, recipe, args.reset, args.no_doctor, ranges, args.clean)


if __name__ == "__main__":
    raise SystemExit(main())

"""
color.py — B9 color restoration, per shot.

Three layers, all estimated once over the whole shot and applied uniformly to
every frame — white balance per shot, NEVER per frame, because per-frame
estimation flickers (the spec's non-negotiable ordering rule):

  1. Cast removal — a per-channel percentile stretch sets a consistent black and
     white point for each of B, G, R, which pulls out the color casts that 8mm
     film picks up with age and storage.
  2. Gray-world white balance — scale the channels so the shot's average is
     neutral gray.
  3. Film LUT (Modern look) — optional 3-D LUT blend; skipped with a note if no
     LUT name is given or the .cube file isn't available yet.

Layers 1+2 fold into a single per-channel 1-D LUT (256->256) built from the
shot's histogram in one pass, then applied by numpy index in the second pass —
so the heavy pass does no per-pixel float math and memory stays flat regardless
of shot length.

`strength` blends the correction with the original (0 = passthrough, 1 = full),
so Faithful can stay gentle ("minimal color") while Modern goes full.
"""

from __future__ import annotations

from pathlib import Path

import subprocess
from pathlib import Path

import numpy as np

from .. import ffio

LUTS_DIR = Path(__file__).resolve().parents[2] / "config" / "luts"


def _apply_film_lut(path: Path, lut_name: str, blend: float,
                    log_path: str | Path | None) -> None:
    """Layer 3: blend a 3-D film LUT (.cube) over `path` in place via FFmpeg lut3d.
    Runs with cwd=luts dir + a relative filename to dodge Windows ':' escaping in
    the filtergraph. No-op (with a note) if the .cube isn't present."""
    cube = LUTS_DIR / f"{lut_name}.cube"
    if not cube.exists():
        print(f"    color: film LUT '{lut_name}.cube' not found in config/luts -> skipped")
        return
    # absolute paths: ffmpeg runs with cwd=luts dir (so the .cube is relative)
    path = Path(path).resolve()
    tmp = path.with_suffix(".lut.mkv")
    w = max(0.0, min(1.0, blend))
    fc = (f"[0]split[a][b];[b]lut3d={cube.name}[g];"
          f"[a][g]blend=all_expr='A*(1-{w})+B*{w}'")
    log = open(log_path, "ab") if log_path else subprocess.DEVNULL
    rc = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(path), "-filter_complex", fc,
         "-c:v", "ffv1", "-level", "3", "-g", "1", str(tmp)],
        cwd=str(LUTS_DIR), stdout=subprocess.DEVNULL, stderr=log,
    ).returncode
    if log not in (subprocess.DEVNULL, None):
        log.close()
    if rc == 0 and tmp.exists():
        tmp.replace(path)
    else:
        tmp.unlink(missing_ok=True)
        print(f"    color: film LUT apply failed (rc={rc}) -> kept WB-only result")


def _apply_eq(path: Path, saturation: float, contrast: float,
              log_path: str | Path | None) -> None:
    """Vibrance/contrast pop via FFmpeg eq, in place. saturation/contrast = 1.0
    is a no-op; >1 boosts. Applied last (after WB + film LUT) so it shapes the
    final graded look."""
    path = Path(path).resolve()
    tmp = path.with_suffix(".eq.mkv")
    log = open(log_path, "ab") if log_path else subprocess.DEVNULL
    rc = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(path),
         "-vf", f"eq=saturation={saturation}:contrast={contrast}",
         "-c:v", "ffv1", "-level", "3", "-g", "1", str(tmp)],
        stdout=subprocess.DEVNULL, stderr=log,
    ).returncode
    if log not in (subprocess.DEVNULL, None):
        log.close()
    if rc == 0 and tmp.exists():
        tmp.replace(path)
    else:
        tmp.unlink(missing_ok=True)
        print(f"    color: eq (saturation/contrast) failed (rc={rc}) -> skipped")


def _channel_hist(src: str | Path) -> tuple[np.ndarray, int]:
    """Accumulate per-channel 256-bin histograms (B, G, R) over all frames."""
    hist = np.zeros((3, 256), dtype=np.float64)
    n = 0
    for frame in ffio.read_frames(src):
        for c in range(3):
            hist[c] += np.bincount(frame[:, :, c].ravel(), minlength=256)
        n += 1
    return hist, n


def _percentile_value(channel_hist: np.ndarray, pct: float) -> float:
    """Pixel value at the given percentile (0-100) of a 256-bin histogram."""
    cdf = np.cumsum(channel_hist)
    total = cdf[-1]
    if total <= 0:
        return 0.0
    return float(np.searchsorted(cdf, pct / 100.0 * total))


def _stretch_maps(hist: np.ndarray, clip_percent: float) -> list[np.ndarray]:
    """The per-channel cast-removal stretch (256->256 float map) for B, G, R."""
    idx = np.arange(256, dtype=np.float64)
    maps = []
    for c in range(3):
        lo = _percentile_value(hist[c], clip_percent)
        hi = _percentile_value(hist[c], 100.0 - clip_percent)
        m = idx.copy() if hi <= lo else np.clip((idx - lo) * 255.0 / (hi - lo), 0, 255)
        maps.append(m)
    return maps


def _neutral_sum(s: np.ndarray, sat_thresh: float) -> tuple[np.ndarray, int]:
    """Per-channel sum + count over the NEAR-NEUTRAL (low-saturation) pixels of a
    stretched frame `s` (HxWx3 float). Gray-world estimated from these alone is far
    more stable than over all pixels — a grass field or a blue-lit hall no longer
    drags the whole shot toward a wrong neutral. Near-black pixels are excluded
    (their hue is unreliable)."""
    mx = s.max(axis=2)
    mn = s.min(axis=2)
    sat = (mx - mn) / (mx + 1e-6)
    mask = (sat < sat_thresh) & (mx > 8.0)
    k = int(mask.sum())
    if k == 0:
        return np.zeros(3, dtype=np.float64), 0
    return s[mask].sum(axis=0).astype(np.float64), k


def _neutral_means(src: str | Path, stretch_maps: list[np.ndarray],
                   sat_thresh: float, min_pixels: int = 1000) -> list[float] | None:
    """Mean of each stretched channel over near-neutral pixels across the shot.
    Returns None if too few neutrals were found (caller falls back to all-pixel)."""
    sums = np.zeros(3, dtype=np.float64)
    count = 0
    for frame in ffio.read_frames(src):
        s = np.empty(frame.shape, dtype=np.float32)
        for c in range(3):
            s[:, :, c] = stretch_maps[c][frame[:, :, c]]
        fs, k = _neutral_sum(s, sat_thresh)
        sums += fs
        count += k
    if count < min_pixels:
        return None
    return [float(sums[c] / count) for c in range(3)]


def wb_gains(means: list[float]) -> list[float]:
    """Gray-world gains (B, G, R) that make these channel means equal."""
    gray = float(np.mean(means))
    return [gray / m if m > 1e-3 else 1.0 for m in means]


def blend_gains(shot: list[float], reel: list[float] | None, strength: float) -> list[float]:
    """The shot's white-balance gains pulled toward the reel's (geometrically) by `strength`:
    0 = each shot balanced on its own (the old behaviour), 1 = one balance for the whole reel.
    A reel was shot on one film stock under a few lights, so its shots should agree on what
    is white; a shot that is mostly a pink dress or a green lawn must not be balanced as if
    the dress were gray. The reel prior is what keeps it honest (December 2026, tier 2 item 6)."""
    if reel is None or strength <= 0:
        return list(shot)
    s = min(1.0, float(strength))
    return [float(np.exp((1 - s) * np.log(max(a, 1e-6)) + s * np.log(max(b, 1e-6)))) for a, b in zip(shot, reel)]


def sample_shot(master: str | Path, start_s: float, dur_s: float, width: int = 480,
                max_frames: int = 6) -> list[np.ndarray]:
    """A few frames of one shot straight from the master (input seek, so it is quick)."""
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{start_s:.3f}", "-i", str(master), "-t", f"{max(dur_s, 0.05):.3f}",
           "-vf", f"fps={max_frames / max(dur_s, 0.05):.4f},scale={width}:-2", "-frames:v", str(max_frames),
           "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
    raw = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", str(master)], capture_output=True, text=True).stdout.strip()
    w, h = (int(x) for x in probe.split(",")[:2])
    height = int(round(h * width / w)) & ~1
    n = len(raw) // (width * height * 3)
    return list(np.frombuffer(raw[: n * width * height * 3], np.uint8).reshape(n, height, width, 3))


def shot_gains(frames: list[np.ndarray], clip_percent: float, neutral_sat: float | None) -> list[float] | None:
    """The gray-world gains this shot would get on its own, from a few of its frames: the same
    stretch and the same near-neutral estimate the stage uses, so the prior lives in the same space."""
    if not frames:
        return None
    hist = np.zeros((3, 256), dtype=np.float64)
    for f in frames:
        for c in range(3):
            hist[c] += np.bincount(f[:, :, c].ravel(), minlength=256)
    maps = _stretch_maps(hist, clip_percent)
    if neutral_sat is not None:
        sums = np.zeros(3); count = 0
        for f in frames:
            s = np.empty(f.shape, dtype=np.float32)
            for c in range(3):
                s[:, :, c] = maps[c][f[:, :, c]]
            fs, k = _neutral_sum(s, neutral_sat)
            sums += fs; count += k
        if count >= 200:
            return wb_gains([float(sums[c] / count) for c in range(3)])
    means = [float((hist[c] * maps[c]).sum() / hist[c].sum()) if hist[c].sum() > 0 else 128.0 for c in range(3)]
    return wb_gains(means)


def reel_prior(master: str | Path, shots: list[tuple[int, int]], fps: float, params: dict,
               log=None) -> dict:
    """The reel's white balance: the per-channel MEDIAN of every shot's own gray-world gains,
    from a few frames of each shot. Shots shorter than half a second are skipped. Returns
    {"gains": [b, g, r], "shots": n} (gains [1, 1, 1] when nothing could be measured)."""
    clip_percent = float(params.get("clip_percent", 0.5))
    neutral = float(params.get("neutral_sat", 0.15)) if params.get("neutral_wb", False) else None
    per_shot = []
    for start, end in shots:
        if end - start < fps / 2:
            continue
        g = shot_gains(sample_shot(master, start / fps, (end - start) / fps), clip_percent, neutral)
        if g:
            per_shot.append(g)
    if not per_shot:
        return {"gains": [1.0, 1.0, 1.0], "shots": 0}
    med = np.median(np.array(per_shot), axis=0)
    out = {"gains": [round(float(x), 4) for x in med], "shots": len(per_shot)}
    if log:
        log(f"color: reel white-balance prior from {len(per_shot)} shots: gains B/G/R = {out['gains']}")
    return out


def _build_luts(hist: np.ndarray, clip_percent: float, white_balance: bool,
                strength: float, blue_shadow: float = 0.0,
                shadow_knee: int = 96, wb_means: list[float] | None = None,
                prior: list[float] | None = None, prior_strength: float = 0.0) -> np.ndarray:
    """Fold cast-removal stretch + gray-world WB + strength blend into 3x256 LUTs.

    blue_shadow (0..1) additionally attenuates the BLUE channel in shadows — old
    film tends to grow a blue cast/grain in dark areas (a Film9 trick). The weight
    ramps from full at black to zero at `shadow_knee`.

    wb_means (optional): channel means to drive gray-world from, instead of the
    all-pixel stretched means — used to pass in the near-neutral estimate.
    prior / prior_strength: the reel's white-balance gains and how far to pull this
    shot's gains toward them (see blend_gains).
    """
    idx = np.arange(256, dtype=np.float64)
    stretched_maps = _stretch_maps(hist, clip_percent)
    stretched_means = []
    for c in range(3):
        total = hist[c].sum()
        stretched_means.append(
            float((hist[c] * stretched_maps[c]).sum() / total) if total > 0 else 128.0)

    if white_balance:
        means = wb_means if wb_means is not None else stretched_means
        gains = blend_gains(wb_gains(means), prior, prior_strength)
    else:
        gains = [1.0, 1.0, 1.0]

    luts = np.empty((3, 256), dtype=np.uint8)
    for c in range(3):
        corrected = np.clip(stretched_maps[c] * gains[c], 0, 255)
        blended = idx * (1.0 - strength) + corrected * strength
        if c == 0 and blue_shadow > 0:  # BGR: channel 0 is blue
            w = np.clip((shadow_knee - idx) / shadow_knee, 0.0, 1.0)
            blended = blended * (1.0 - blue_shadow * w)
        luts[c] = np.clip(blended, 0, 255).astype(np.uint8)
    return luts


def run(src: str | Path, dst: str | Path, params: dict | None = None,
        log_path: str | Path | None = None) -> Path:
    params = params or {}
    clip_percent = float(params.get("clip_percent", 0.5))
    white_balance = bool(params.get("white_balance", True))
    neutral_wb = bool(params.get("neutral_wb", False))
    neutral_sat = float(params.get("neutral_sat", 0.15))
    strength = float(params.get("strength", 1.0))
    blue_shadow = float(params.get("blue_shadow", 0.0))
    lut = params.get("lut")
    lut_blend = float(params.get("lut_blend", 0.0))
    saturation = float(params.get("saturation", 1.0))
    contrast = float(params.get("contrast", 1.0))
    eq_wanted = abs(saturation - 1.0) > 1e-3 or abs(contrast - 1.0) > 1e-3

    if strength <= 0 and blue_shadow <= 0 and not eq_wanted and not (lut and lut_blend > 0):
        return ffio.copy_lossless(src, dst, log_path)

    info = ffio.probe(src)
    hist, n = _channel_hist(src)
    if n == 0:
        raise ValueError("color: source yielded no frames")

    # Near-neutral gray-world (opt-in): estimate WB from low-saturation pixels only.
    # Adds one streaming pass; falls back to all-pixel means if too few neutrals.
    wb_means = None
    if white_balance and neutral_wb:
        wb_means = _neutral_means(src, _stretch_maps(hist, clip_percent), neutral_sat)

    # Reel prior (reference="reel"): the pipeline measured the whole reel's white balance
    # and passed it in as _reel_gains; pull this shot's gains toward it.
    prior = params.get("_reel_gains")
    prior_strength = float(params.get("reference_strength", 0.6)) if prior else 0.0
    luts = _build_luts(hist, clip_percent, white_balance, strength, blue_shadow,
                       wb_means=wb_means, prior=prior, prior_strength=prior_strength)

    def corrected():
        for frame in ffio.read_frames(src):
            out = np.empty_like(frame)
            for c in range(3):
                out[:, :, c] = luts[c][frame[:, :, c]]
            yield out

    ffio.write_frames(corrected(), dst, fps=info.fps_str, log_path=log_path)

    # Layer 3: film LUT (Modern look), blended over the WB-corrected result.
    if lut and lut_blend > 0:
        _apply_film_lut(Path(dst), str(lut), lut_blend, log_path)
    # Layer 4: vibrance/contrast pop (applied last, over the final graded result).
    if eq_wanted:
        _apply_eq(Path(dst), saturation, contrast, log_path)
    return Path(dst)

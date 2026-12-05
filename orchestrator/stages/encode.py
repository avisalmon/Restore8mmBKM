"""
encode.py — B13 three-tier encode (the one real, non-stub stage in Phase 0).

From the lossless master, produce:
  * archival : FFV1 / MKV   (FADGI preferred, lossless)
  * viewing  : SVT-AV1 10-bit, with film-grain synthesis
  * sharing  : x264 10-bit, +faststart
  * preview  : NVENC AV1 (only if available — optional)

10-bit everywhere (yuv420p10le) to avoid banding in denoised gradients.
Each encode is a plain file->file ffmpeg call (no pipes), stderr -> logfile.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

FFMPEG = "ffmpeg"

# Defaults; overridable via config presets later.
DEFAULTS = {
    "av1_preset": 6,
    "av1_crf": 22,
    "av1_film_grain": 10,
    "x264_crf": 18,
    "make_preview": False,
}


def _run(cmd: list[str], log_path: Path) -> None:
    with open(log_path, "wb") as log:
        rc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=log).returncode
    if rc != 0:
        raise RuntimeError(f"encode failed (rc={rc}); see {log_path}\n  cmd: {' '.join(cmd)}")


def _encoder_list() -> str:
    try:
        return subprocess.run([FFMPEG, "-hide_banner", "-encoders"],
                              capture_output=True, text=True).stdout
    except FileNotFoundError:
        return ""


def _has_encoder(name: str) -> bool:
    return name in _encoder_list()


def _av1_view_cmd(in_args: list[str], dst: Path, p: dict) -> tuple[list[str], str]:
    """
    Build the viewing-tier AV1 command. Prefer SVT-AV1 (spec default); fall back
    to libaom-av1 if the FFmpeg build lacks SVT-AV1, so the 3-tier pipeline still
    runs. `in_args` is the ffmpeg input spec (either ["-i", master] or a concat
    demuxer list). Returns (cmd, encoder_name_used).
    """
    enc = _encoder_list()
    common = [FFMPEG, "-y", "-v", "error", *in_args]
    tail = ["-pix_fmt", "yuv420p10le", "-movflags", "+faststart", str(dst)]
    if "libsvtav1" in enc:
        cmd = common + [
            "-c:v", "libsvtav1",
            "-preset", str(p["av1_preset"]),
            "-crf", str(p["av1_crf"]),
            "-svtav1-params", f"film-grain={p['av1_film_grain']}",
        ] + tail
        return cmd, "libsvtav1"
    if "libaom-av1" in enc:
        # libaom uses cpu-used (0=slow..8=fast) and -crf with -b:v 0 for CRF mode.
        cmd = common + [
            "-c:v", "libaom-av1",
            "-cpu-used", "6", "-crf", str(p["av1_crf"]), "-b:v", "0",
        ] + tail
        return cmd, "libaom-av1 (SVT-AV1 not in this FFmpeg build)"
    raise RuntimeError("no AV1 software encoder available (need libsvtav1 or libaom-av1)")


def encode_all(master: str | Path, out_dir: str | Path, stem: str,
               params: dict | None = None, log_dir: str | Path | None = None,
               concat_list: str | Path | None = None,
               skip_archival: bool = False) -> dict[str, str]:
    """Produce the tiers and return {tier: output_path}.

    `concat_list` (optional): a concat-demuxer list file of the per-shot finals.
    When given, ffmpeg concatenates + encodes the shots DIRECTLY into each tier,
    so no ~hundreds-of-GB lossless reassembled master is ever written — essential
    for long reels on a constrained disk. `skip_archival` drops the lossless FFV1
    tier (the other giant), leaving the watchable mp4s.
    """
    p = {**DEFAULTS, **(params or {})}
    master = Path(master)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    log_dir = Path(log_dir or out_dir)
    log_dir.mkdir(parents=True, exist_ok=True)

    in_args = (["-f", "concat", "-safe", "0", "-i", str(concat_list)]
               if concat_list else ["-i", str(master)])

    outputs: dict[str, str] = {}

    # 1) Archival — lossless FFV1/MKV (skipped on constrained disk / concat mode)
    if not skip_archival:
        archival = out_dir / f"{stem}.archival.mkv"
        _run([FFMPEG, "-y", "-v", "error", *in_args,
              "-c:v", "ffv1", "-level", "3", "-g", "1", str(archival)],
             log_dir / "encode_archival.log")
        outputs["archival"] = str(archival)

    # 2) Viewing — AV1 10-bit (SVT-AV1 preferred; libaom-av1 fallback)
    viewing = out_dir / f"{stem}.viewing.mp4"
    cmd, used = _av1_view_cmd(in_args, viewing, p)
    _run(cmd, log_dir / "encode_viewing.log")
    outputs["viewing"] = str(viewing)
    outputs["_viewing_encoder"] = used

    # 3) Sharing — x264 10-bit, faststart
    sharing = out_dir / f"{stem}.sharing.mp4"
    _run([FFMPEG, "-y", "-v", "error", *in_args,
          "-c:v", "libx264", "-preset", "slow",
          "-crf", str(p["x264_crf"]),
          "-pix_fmt", "yuv420p10le",
          "-movflags", "+faststart", str(sharing)],
         log_dir / "encode_sharing.log")
    outputs["sharing"] = str(sharing)

    # 4) Preview — NVENC AV1 (optional, only if hardware/driver supports it)
    if p.get("make_preview") and _has_encoder("av1_nvenc"):
        preview = out_dir / f"{stem}.preview.mp4"
        _run([FFMPEG, "-y", "-v", "error", *in_args,
              "-c:v", "av1_nvenc", "-preset", "p4", "-cq", "30",
              "-movflags", "+faststart", str(preview)],
             log_dir / "encode_preview.log")
        outputs["preview"] = str(preview)

    return outputs


def concat_segments(segments: dict[str, list[Path]], out_dir: str | Path, stem: str,
                    log_dir: str | Path) -> dict[str, str]:
    """Join per-shot mp4 segments of each tier into the reel's output by stream copy.

    This is the disk-safe path for long reels: every shot was encoded to its tiers the
    moment it finished (so its lossless final could be deleted), and the reel is a
    plain concatenation. No re-encode, so quality is exactly what the per-shot encode
    made, with a keyframe at every cut.
    """
    out_dir, log_dir = Path(out_dir), Path(log_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs: dict[str, str] = {}
    for tier, files in segments.items():
        if not files:
            continue
        lst = log_dir / f"_concat_{tier}.txt"
        lst.write_text("".join(f"file '{Path(f).resolve().as_posix()}'\n" for f in files), encoding="utf-8")
        dst = out_dir / f"{stem}.{tier}.mp4"
        _run([FFMPEG, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
              "-c", "copy", "-movflags", "+faststart", str(dst)], log_dir / f"concat_{tier}.log")
        outputs[tier] = str(dst)
    return outputs

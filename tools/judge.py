"""
judge.py — the automatic judge: numbers first, then a vision model, pairwise only.

The December 2026 review (docs/background/review_2026-12/platform.md, section 2) settled the
shape: vision models are unreliable at absolute scores and at subtle full-frame artifacts, and
reliable at FORCED-CHOICE comparisons of matched, magnified crops. So the judge has two layers:

  1. metrics   cheap numbers from the pixels, no model, no key, seconds per clip:
                 flicker      std of the frame-mean luma around its own slow trend (percent)
                 sharpness    mean Laplacian variance (bigger = crisper or over-sharpened)
                 halo         high-frequency energy in the band next to strong edges, relative
                              to the edges themselves (ringing from sharpening or upscaling)
                 grain        std of the fine residual in flat areas (film texture, or noise)
                 shimmer      how much that fine residual CHANGES frame to frame in flat areas
                              (denoise "boiling", dancing noise)
                 ssim_t       mean structural similarity between consecutive frames
                 saturation   mean HSV saturation
               They rank candidates and say what changed; they do not say what is better.
  2. pair      for two candidates of the same shot: a contact sheet per sampled frame (the
               same frame from each side, a 2x crop of the largest face, a 2x crop of the
               busiest edge, and an 8-frame temporal strip so flicker shows as banding), and
               one forced-choice question per artifact to a vision model, JSON out, with the
               model's one-line reason next to each answer so a person can overrule it.
               Sides are shuffled per pair and the mapping is recorded.
  3. calibrate before the judge is trusted, a person answers the same questions on ~20 pairs;
               this compares the two and reports agreement per question. A question under
               about 75 percent agreement is dropped from the tuning loop.

Usage (repo root, inside env):
  python tools/judge.py metrics A.mp4 [B.mp4 ...] [--json out.json]
  python tools/judge.py pair A.mp4 B.mp4 --out my_reels/judge/<name> [--frames 3] [--no-model]
  python tools/judge.py calibrate my_reels/judge/calibration.json

The vision model is Claude (model id claude-opus-5-5) through the official anthropic package,
read from the ANTHROPIC_API_KEY environment variable. Without a key, `pair` still writes the
sheets and the metrics and says so; nothing is sent anywhere. A pair costs a few cents.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "runners" / "keep"))

MODEL = "claude-opus-5-5"
SAMPLE_W = 640                 # metrics run at this width
MAX_FRAMES = 240               # per clip, spread over its length

QUESTIONS = {
    "wax": "Skin and faces: which side looks more like a real person on film, and which looks "
           "waxy, plastic or painted (smoothed skin, invented or doll-like features)? Choose the "
           "side that looks MORE REAL.",
    "halo": "Edges: which side is free of halos, bright or dark outlines along edges, or crunchy "
            "over-sharpened texture? Choose the side with FEWER halos.",
    "shimmer": "Fine texture over the 8 frames: which side has noise or texture that dances, "
               "boils or crawls between frames rather than staying put? Choose the side that is "
               "MORE STEADY.",
    "flicker": "Brightness over the 8-frame strip: which side's brightness is steadier from frame "
               "to frame (banding in the strip means flicker)? Choose the STEADIER side.",
    "texture": "Film texture: which side still looks like film (fine, even grain, natural detail) "
               "rather than smeared, plasticky or digital? Choose the side that looks MORE LIKE FILM.",
    "overall": "Overall, which side would a family rather watch on their television tonight?",
}

SCHEMA = {
    "type": "object",
    "properties": {
        q: {
            "type": "object",
            "properties": {
                "choice": {"type": "string", "enum": ["A", "B", "same"]},
                "reason": {"type": "string"},
            },
            "required": ["choice", "reason"],
            "additionalProperties": False,
        }
        for q in QUESTIONS
    },
    "required": list(QUESTIONS),
    "additionalProperties": False,
}


# ----------------------------------------------------------------------------- frames

def probe(path: Path) -> tuple[int, int, float, int]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
                          "-show_entries", "stream=width,height,r_frame_rate,nb_read_frames",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout.strip()
    w, h, fr, n = out.split(",")[:4]
    num, den = fr.split("/")
    return int(w), int(h), float(num) / float(den), int(n)


def read_frames(path: Path, width: int | None, indices: list[int] | None = None,
                gray: bool = False, step: int | None = None, count: int | None = None) -> list[np.ndarray]:
    """Decoded frames scaled to `width` (None: native): all of them, those at `indices` (a short
    list: ffmpeg's select expression has a length limit around 40 terms), or every `step`-th
    frame up to `count` of them."""
    w, h, _, _ = probe(path)
    if width is None:
        width = w
    height = int(round(h * width / w)) & ~1
    vf = [f"scale={width}:{height}"]
    extra: list[str] = []
    if indices is not None:
        if len(indices) > 40:
            raise ValueError("read_frames: more than 40 indices; use step/count")
        sel = "+".join(f"eq(n\\,{i})" for i in indices)
        vf = [f"select='{sel}'"] + vf
    elif step and step > 1:
        vf = [f"select='not(mod(n\\,{step}))'"] + vf
    if count:
        extra = ["-frames:v", str(count)]
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-vf", ",".join(vf), "-vsync", "0", *extra,
           "-f", "rawvideo", "-pix_fmt", "gray" if gray else "bgr24", "pipe:1"]
    raw = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
    ch = 1 if gray else 3
    n = len(raw) // (width * height * ch)
    arr = np.frombuffer(raw[: n * width * height * ch], np.uint8)
    return list(arr.reshape(n, height, width, ch) if ch == 3 else arr.reshape(n, height, width))


def spread(n: int, k: int) -> list[int]:
    if n <= k:
        return list(range(n))
    return sorted(set(int(round(x)) for x in np.linspace(0, n - 1, k)))


# ----------------------------------------------------------------------------- metrics

def _ssim_gray(a: np.ndarray, b: np.ndarray) -> float:
    a = a.astype(np.float32); b = b.astype(np.float32)
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    mu_a = cv2.GaussianBlur(a, (0, 0), 1.5); mu_b = cv2.GaussianBlur(b, (0, 0), 1.5)
    s_aa = cv2.GaussianBlur(a * a, (0, 0), 1.5) - mu_a ** 2
    s_bb = cv2.GaussianBlur(b * b, (0, 0), 1.5) - mu_b ** 2
    s_ab = cv2.GaussianBlur(a * b, (0, 0), 1.5) - mu_a * mu_b
    s = ((2 * mu_a * mu_b + c1) * (2 * s_ab + c2)) / ((mu_a ** 2 + mu_b ** 2 + c1) * (s_aa + s_bb + c2))
    return float(s.mean())


def frame_metrics(gray: np.ndarray) -> dict:
    g = gray.astype(np.float32)
    resid = g - cv2.GaussianBlur(g, (0, 0), 1.2)                     # the fine detail
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3); gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.sqrt(gx * gx + gy * gy)
    strong = mag > np.percentile(mag, 95)
    flat = mag < np.percentile(mag, 30)
    k3 = np.ones((3, 3), np.uint8); k9 = np.ones((9, 9), np.uint8)
    edge = cv2.dilate(strong.astype(np.uint8), k3) > 0
    band = (cv2.dilate(strong.astype(np.uint8), k9) > 0) & ~edge
    halo = float(np.abs(resid[band]).mean() / (np.abs(resid[edge]).mean() + 1e-6)) if band.any() and edge.any() else 0.0
    return {
        "luma": float(g.mean()),
        "sharpness": float(cv2.Laplacian(g, cv2.CV_32F).var()),
        "halo": halo,
        "grain": float(resid[flat].std()) if flat.any() else 0.0,
        "_resid": resid, "_flat": flat,
    }


def clip_metrics(path: Path) -> dict:
    w, h, fps, n = probe(path)
    step = max(1, n // MAX_FRAMES)
    frames = read_frames(path, SAMPLE_W, step=step, count=MAX_FRAMES)
    per = []
    prev = None
    shimmer, ssim_t, sat = [], [], []
    for f in frames:
        gray = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        m = frame_metrics(gray)
        sat.append(float(cv2.cvtColor(f, cv2.COLOR_BGR2HSV)[..., 1].mean()))
        if prev is not None:
            both = m["_flat"] & prev["_flat"]
            if both.any():
                shimmer.append(float(np.abs(m["_resid"][both] - prev["_resid"][both]).mean()))
            ssim_t.append(_ssim_gray(prev["_gray"], gray))
        m["_gray"] = gray
        per.append(m); prev = m
    luma = np.array([m["luma"] for m in per])
    # flicker: departure from the slow trend (a moving median over 9 frames), in percent of the mean
    if len(luma) >= 9:
        pad = np.pad(luma, 4, mode="edge")
        trend = np.array([np.median(pad[i:i + 9]) for i in range(len(luma))])
    else:
        trend = np.full_like(luma, luma.mean())
    flicker = float(100 * np.std(luma - trend) / (luma.mean() + 1e-6))
    return {
        "clip": str(path), "frames": n, "fps": round(fps, 3), "size": f"{w}x{h}",
        "flicker_pct": round(flicker, 3),
        "sharpness": round(float(np.mean([m["sharpness"] for m in per])), 1),
        "halo": round(float(np.mean([m["halo"] for m in per])), 3),
        "grain": round(float(np.mean([m["grain"] for m in per])), 2),
        "shimmer": round(float(np.mean(shimmer)) if shimmer else 0.0, 3),
        "ssim_t": round(float(np.mean(ssim_t)) if ssim_t else 1.0, 4),
        "saturation": round(float(np.mean(sat)), 1),
    }


def print_table(rows: list[dict]) -> None:
    keys = ["flicker_pct", "sharpness", "halo", "grain", "shimmer", "ssim_t", "saturation"]
    print(f"{'clip':40s} " + " ".join(f"{k:>12s}" for k in keys))
    for r in rows:
        name = Path(r["clip"]).name[-40:]
        print(f"{name:40s} " + " ".join(f"{r[k]:>12}" for k in keys))


# ----------------------------------------------------------------------------- contact sheets

def _label(img: np.ndarray, text: str) -> np.ndarray:
    out = img.copy()
    cv2.rectangle(out, (0, 0), (len(text) * 13 + 10, 26), (0, 0, 0), -1)
    cv2.putText(out, text, (5, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
    return out


def _crop2x(frame: np.ndarray, cx: int, cy: int, size: int) -> np.ndarray:
    h, w = frame.shape[:2]
    x0 = int(np.clip(cx - size // 2, 0, w - size)); y0 = int(np.clip(cy - size // 2, 0, h - size))
    return cv2.resize(frame[y0:y0 + size, x0:x0 + size], (size * 2, size * 2), interpolation=cv2.INTER_NEAREST)


def _face_centre(frame: np.ndarray) -> tuple[int, int] | None:
    try:
        import tracks as T
        h, w = frame.shape[:2]
        det_h = max(32, int(round(T.DETECT_WIDTH * h / w)))
        boxes = T.detect_frame(T.detector(T.DETECT_WIDTH, det_h), frame, T.DETECT_WIDTH, det_h)
    except Exception:
        return None
    if len(boxes) == 0:
        return None
    b = boxes[np.argmax(boxes[:, 2] * boxes[:, 3])]
    return int(b[0] + b[2] / 2), int(b[1] + b[3] / 2)


def _edge_centre(frame: np.ndarray, size: int) -> tuple[int, int]:
    g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float32)
    mag = cv2.magnitude(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1))
    box = cv2.boxFilter(mag, -1, (size, size))
    y, x = np.unravel_index(int(np.argmax(box)), box.shape)
    return int(x), int(y)


def build_sheets(a: Path, b: Path, out: Path, n_sheets: int = 3) -> list[Path]:
    """One PNG per sampled frame: full frames side by side, a 2x face crop and a 2x edge
    crop from the same spot on both sides, and an 8-frame temporal strip from each side."""
    out.mkdir(parents=True, exist_ok=True)
    wa, ha, _, na = probe(a); wb, hb, _, nb = probe(b)
    width = min(wa, wb, 1280)
    picks = spread(min(na, nb) - 9, n_sheets)
    sheets = []
    for k, i in enumerate(picks):
        idx = list(range(i, i + 8))
        fa = read_frames(a, width, idx); fb = read_frames(b, width, idx)
        if len(fa) < 8 or len(fb) < 8:
            continue
        A, B = fa[0], fb[0]
        h, w = A.shape[:2]
        size = max(120, min(w, h) // 4)                 # crops are the point; full frames are context
        face = _face_centre(A) or _face_centre(B)
        edge = _edge_centre(A, size)
        small = (640, int(round(640 * h / w)))
        rows = [np.hstack([_label(cv2.resize(A, small, interpolation=cv2.INTER_AREA), "A: full frame"),
                           _label(cv2.resize(B, small, interpolation=cv2.INTER_AREA), "B: full frame")])]
        crops = []
        if face:
            crops.append(np.hstack([_label(_crop2x(A, *face, size), "A: face 2x"),
                                    _label(_crop2x(B, *face, size), "B: face 2x")]))
        crops.append(np.hstack([_label(_crop2x(A, *edge, size), "A: edge 2x"),
                                _label(_crop2x(B, *edge, size), "B: edge 2x")]))
        # temporal strips: the same narrow vertical slice through the middle of 8 consecutive frames
        sw = max(24, w // 24); x0 = w // 2 - sw // 2
        strip_a = np.hstack([f[:, x0:x0 + sw] for f in fa]); strip_b = np.hstack([f[:, x0:x0 + sw] for f in fb])
        strips = np.hstack([_label(strip_a, "A: 8 frames"), np.zeros((h, 20, 3), np.uint8), _label(strip_b, "B: 8 frames")])
        canvas_w = max(r.shape[1] for r in rows + crops + [strips])

        def pad(img):
            return np.hstack([img, np.zeros((img.shape[0], canvas_w - img.shape[1], 3), np.uint8)])

        sheet = np.vstack([pad(r) for r in rows] + [pad(c) for c in crops] + [pad(strips)])
        if sheet.shape[0] > 1568 or sheet.shape[1] > 1568:          # the model's long side
            s = 1568 / max(sheet.shape[:2])
            sheet = cv2.resize(sheet, (int(sheet.shape[1] * s), int(sheet.shape[0] * s)), interpolation=cv2.INTER_AREA)
        p = out / f"sheet_{k}_frame{i:05d}.png"
        cv2.imwrite(str(p), sheet)
        sheets.append(p)
    return sheets


# ----------------------------------------------------------------------------- the model

def ask_model(sheets: list[Path], log=print) -> dict | None:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        log("no ANTHROPIC_API_KEY in the environment: sheets and metrics only, nothing was sent")
        return None
    try:
        import anthropic
    except ImportError:
        log("the anthropic package is not installed: .\\env\\Scripts\\pip.exe install -r requirements.txt")
        return None
    content = []
    for p in sheets:
        data = base64.standard_b64encode(p.read_bytes()).decode()
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": data}})
    questions = "\n".join(f"- {k}: {v}" for k, v in QUESTIONS.items())
    content.append({"type": "text", "text": (
        "These contact sheets compare two restorations, A and B, of the same 8mm home-movie shot. "
        "Each sheet shows the same frame from both sides, 2x crops of the same spot, and a strip of "
        "the same 8 consecutive frames from each side. Answer every question with A, B or same, and "
        "one short sentence saying what you saw that decided it. If you cannot tell, say same.\n\n"
        + questions)})
    client = anthropic.Anthropic()
    t0 = time.time()
    try:
        resp = client.beta.messages.create(
            model=MODEL, max_tokens=4000,
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            system=("You are a film restoration colourist judging two versions of the same shot. "
                    "You prefer what looks like real people on real film over what looks processed. "
                    "You answer only from what is visible in the pictures."),
            messages=[{"role": "user", "content": content}],
            output_config={"format": {"type": "json_schema", "schema": SCHEMA}},
        )
    except anthropic.APIStatusError as e:
        log(f"model call failed ({e.status_code}): {e.message}")
        return None
    except anthropic.APIConnectionError:
        log("model call failed: no connection")
        return None
    if resp.stop_reason == "refusal":
        log("the model declined to answer")
        return None
    text = next((b.text for b in resp.content if b.type == "text"), "")
    verdict = json.loads(text)
    u = resp.usage
    verdict["_usage"] = {"input": u.input_tokens, "output": u.output_tokens, "seconds": round(time.time() - t0, 1),
                         "model": resp.model}
    return verdict


# ----------------------------------------------------------------------------- commands

def cmd_metrics(args) -> int:
    rows = [clip_metrics(Path(p)) for p in args.clips]
    print_table(rows)
    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return 0


def cmd_pair(args) -> int:
    a, b = Path(args.a), Path(args.b)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    swapped = rng.random() < 0.5                       # which clip is shown as "A"
    shown_a, shown_b = (b, a) if swapped else (a, b)
    print(f"metrics ...")
    metrics = {"a": clip_metrics(a), "b": clip_metrics(b)}
    print_table([metrics["a"], metrics["b"]])
    print(f"sheets ... (shown as A: {shown_a.name}, as B: {shown_b.name})")
    sheets = build_sheets(shown_a, shown_b, out, args.frames)
    for s in sheets:
        print("  ", s)
    record = {"a": str(a), "b": str(b), "shown_as_A": str(shown_a), "shown_as_B": str(shown_b),
              "sheets": [str(s) for s in sheets], "metrics": metrics, "model": None}
    if not args.no_model and sheets:
        verdict = ask_model(sheets)
        if verdict:
            # translate the shown letters back to the caller's a/b
            back = {"A": "b" if swapped else "a", "B": "a" if swapped else "b", "same": "same"}
            record["model"] = {q: {"winner": back[v["choice"]], "reason": v["reason"]}
                               for q, v in verdict.items() if q in QUESTIONS}
            record["model"]["_usage"] = verdict.get("_usage")
            print("\nverdict (winner is the clip you passed as a or b):")
            for q in QUESTIONS:
                r = record["model"][q]
                print(f"  {q:8s} {r['winner']:5s} {r['reason']}")
            print(f"  usage: {record['model']['_usage']}")
    (out / "pair.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    print(f"\nrecord: {out / 'pair.json'}")
    return 0


def cmd_calibrate(args) -> int:
    """pairs.json: [{"pair": "<dir with pair.json>", "human": {"wax": "a"|"b"|"same", ...}}, ...]"""
    data = json.loads(Path(args.pairs).read_text(encoding="utf-8"))
    agree = {q: [0, 0] for q in QUESTIONS}
    for item in data:
        rec = json.loads((Path(item["pair"]) / "pair.json").read_text(encoding="utf-8"))
        if not rec.get("model"):
            continue
        for q, h in item.get("human", {}).items():
            if q in agree:
                agree[q][1] += 1
                agree[q][0] += rec["model"][q]["winner"] == h
    print(f"{'question':10s} {'agree':>6s} {'of':>4s}  verdict")
    for q, (ok, n) in agree.items():
        pct = 100 * ok / n if n else 0
        verdict = "trust" if n >= 10 and pct >= 75 else ("drop" if n >= 10 else "need more pairs")
        print(f"{q:10s} {pct:5.0f}% {n:4d}  {verdict}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("metrics"); m.add_argument("clips", nargs="+"); m.add_argument("--json")
    p = sub.add_parser("pair"); p.add_argument("a"); p.add_argument("b"); p.add_argument("--out", required=True)
    p.add_argument("--frames", type=int, default=3); p.add_argument("--no-model", action="store_true")
    p.add_argument("--seed", type=int, default=None)
    c = sub.add_parser("calibrate"); c.add_argument("pairs")
    args = ap.parse_args()
    return {"metrics": cmd_metrics, "pair": cmd_pair, "calibrate": cmd_calibrate}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())

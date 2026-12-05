"""
state.py — resumable manifest (A6).

A JSON manifest tracks every (shot_id, stage) cell:

    { status, output_path, params_hash, updated }

Resume logic:
  * cell done AND params_hash matches  -> skip (already valid).
  * cell missing / not done            -> run.
  * params changed (hash mismatch)     -> run THIS stage and invalidate every
                                          downstream stage for that shot (their
                                          inputs are about to change).

The manifest is written atomically (temp file + replace) so a crash mid-write
can't corrupt it.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

DONE = "done"
RUNNING = "running"
PENDING = "pending"
FAILED = "failed"

SCHEMA_VERSION = 1


def params_hash(params: dict[str, Any]) -> str:
    """Stable short hash of a stage's params dict."""
    blob = json.dumps(params or {}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


class Manifest:
    def __init__(self, path: str | Path, source: str = "", mode: str = ""):
        self.path = Path(path)
        self.data: dict[str, Any] = {
            "schema": SCHEMA_VERSION,
            "source": source,
            "mode": mode,
            "shots": {},   # shot_id -> { stage -> cell }
        }

    # ---- persistence -------------------------------------------------------
    @classmethod
    def load_or_create(cls, path: str | Path, source: str = "", mode: str = "") -> "Manifest":
        m = cls(path, source, mode)
        if m.path.exists():
            m.data = json.loads(m.path.read_text(encoding="utf-8"))
            m.data.setdefault("shots", {})
        return m

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(self.path.parent), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2, sort_keys=True)
            # os.replace can transiently fail with WinError 5 (access denied) when
            # an antivirus / indexer momentarily holds the target. Retry rather than
            # crash the whole run (a crash mid-reel is very costly under --clean).
            for attempt in range(20):
                try:
                    os.replace(tmp, self.path)
                    break
                except PermissionError:
                    if attempt == 19:
                        raise
                    time.sleep(0.25)
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass

    # ---- shot registry -----------------------------------------------------
    def register_shots(self, shot_ids: list[str]) -> None:
        for sid in shot_ids:
            self.data["shots"].setdefault(sid, {})

    @property
    def shot_ids(self) -> list[str]:
        return list(self.data["shots"].keys())

    # ---- cell access -------------------------------------------------------
    def cell(self, shot_id: str, stage: str) -> dict[str, Any]:
        return self.data["shots"].setdefault(shot_id, {}).get(stage, {})

    def is_valid(self, shot_id: str, stage: str, phash: str) -> bool:
        """A cell is reusable only if done, hash-matching, and output exists."""
        c = self.cell(shot_id, stage)
        if c.get("status") != DONE or c.get("params_hash") != phash:
            return False
        out = c.get("output_path")
        return bool(out) and Path(out).exists()

    def mark(self, shot_id: str, stage: str, status: str,
             output_path: str | None = None, phash: str | None = None) -> None:
        cell = {"status": status}
        if output_path is not None:
            cell["output_path"] = str(output_path)
        if phash is not None:
            cell["params_hash"] = phash
        # preserve prior fields on status-only updates
        prior = self.data["shots"].setdefault(shot_id, {}).get(stage, {})
        prior.update(cell)
        self.data["shots"][shot_id][stage] = prior

    def invalidate_from(self, shot_id: str, stages: list[str], start_stage: str) -> None:
        """Clear start_stage and everything after it in pipeline order for a shot."""
        if start_stage not in stages:
            return
        idx = stages.index(start_stage)
        for st in stages[idx:]:
            self.data["shots"].get(shot_id, {}).pop(st, None)

    # ---- reporting ---------------------------------------------------------
    def summary(self, stages: list[str]) -> str:
        lines = []
        for sid in self.shot_ids:
            if sid.startswith("_"):  # reserved reel-level pseudo-shot
                continue
            cells = self.data["shots"][sid]
            marks = " ".join(
                f"{st}:{cells.get(st, {}).get('status', '-')[:4]}" for st in stages
            )
            lines.append(f"  {sid}  {marks}")
        return "\n".join(lines) if lines else "  (no shots registered)"

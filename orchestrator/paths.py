"""
Where the user's reels live. Every tool imports its folders from here.

Default: my_reels/ inside this repo (git-ignored, so updates never touch it):

    my_reels/scans/      the scanned films, exactly as received (never modified)
    my_reels/restored/   results, one folder per scan: <scan>/<scan>_<recipe>_<time>.*
    my_reels/work/       resumable working files (big; safe to delete when a reel is done)
    my_reels/recipes/    the user's own recipe tweaks (searched before recipes/)
    my_reels/PROGRESS.md where the user is in the journey

The working files are huge, so the reels can live on another drive. To move them,
write the folder into my_reels/location.txt (one line, e.g.  E:\\8mm ). That file
stays in the repo's my_reels/ so the AI always finds it; PROGRESS.md stays there too.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOME = ROOT / "my_reels"
LOCATION_FILE = HOME / "location.txt"


def reels_root() -> Path:
    if LOCATION_FILE.exists():
        text = LOCATION_FILE.read_text(encoding="utf-8").strip()
        if text:
            return Path(text)
    return HOME


REELS = reels_root()
INPUTS = REELS / "scans"
OUT = REELS / "restored"
WORK = REELS / "work"
USER_RECIPES = HOME / "recipes"
PROGRESS = HOME / "PROGRESS.md"

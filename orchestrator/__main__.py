"""
Discovery entry point.

Run `python -m orchestrator` (no arguments) to list every available tool, what
it does, an example, and how to get its detailed help. This is the "what can
this do?" command — start here when you don't remember a tool's name.
"""

from __future__ import annotations

# Registry of runnable tools. Add a row here when you add a new CLI module so it
# shows up in discovery automatically.
TOOLS = [
    {
        "name": "cut",
        "module": "orchestrator.cut",
        "summary": "Cut & stitch: keep one or more time ranges and concat them into a new clip.",
        "example": "python -m orchestrator.cut my_reel.mp4 --keep 0-10,0:43-0:47",
    },
    {
        "name": "pipeline",
        "module": "orchestrator.pipeline",
        "summary": "Run the shot-aware restoration pipeline (resumable, 3-tier encode).",
        "example": "python -m orchestrator.pipeline my_reel.mp4 --mode faithful",
    },
    {
        "name": "doctor",
        "module": "orchestrator.pipeline --doctor",
        "summary": "Check the environment: FFmpeg, encoders (FFV1/SVT-AV1/x264), GPU driver.",
        "example": "python -m orchestrator.pipeline --doctor",
    },
    {
        "name": "metrics",
        "module": "tests.metrics",
        "summary": "Validation metrics on a clip (temporal/exposure variance, SNR, round-trip).",
        "example": "python tests\\metrics.py my_reels\restored\\my_reel.cut.mkv",
    },
]


def main() -> int:
    print("MOV8mm v3 - available tools")
    print("=" * 60)
    print("Run any tool with --help for full options.\n")
    for t in TOOLS:
        print(f"  {t['name']}")
        print(f"      {t['summary']}")
        print(f"      e.g.  {t['example']}")
        if not t["module"].endswith("--doctor"):
            print(f"      help: python -m {t['module']} --help")
        print()
    print("Tip: this list is `python -m orchestrator`.")
    print("Outputs go to my_reels\restored\\ ; sources in my_reels\scans\\ are never modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# The journey: from a fresh clone to your family reel restored and ready to watch

Who does what in each phase. The chat (the `restore-8mm-guide` skill) leads you and records your progress in
`my_reels/PROGRESS.md`, so you can stop any time and say "continue" tomorrow.

## Before you start - A good scan (you, with a lab)

Optional if your film is already scanned. [getting_a_good_scan.md](getting_a_good_scan.md) and the `get-a-good-scan` skill.

- [ ] A scanned video file of the reel, or an email to a lab with the checklist

## Phase 0 - Get to a working chat (you, once per computer)

The start page and [get_started.md](get_started.md). No terminal experience needed:

- [ ] VS Code installed
- [ ] Git installed
- [ ] An AI chat in VS Code: Claude Code or GitHub Copilot (Agent mode), signed in, answers "hello"
- [ ] This repo copied with **Git: Clone** (clicks only) and opened in VS Code
- [ ] Typed "Tell me what to do"

## Phase 1 - The computer is ready (the chat)

- [ ] The doctor's first line: an NVIDIA GPU with 8 GB or more
- [ ] Python 3.12, the `env` folder, Git, FFmpeg (full build) (`setup-my-computer`). You click "Yes" on installers.
- [ ] AviSynth+ and the GPU runners installed (`scripts/setup_runners.py`, 20-40 minutes)
- [ ] `scripts/doctor.py --real` shows no FAIL

## Phase 2 - Smoke test (the chat, minutes)

`run-smoke-test`.

- [ ] The bundled test clip comes out restored at 40 fps
- [ ] `tools/run_report.py` says every stage did its work
- [ ] A before/after video opens on your screen

## Phase 3 - Your reel is in (you say where the file is; the chat does the rest)

`restore-a-sample`.

- [ ] The scan is copied into `my_reels/scans/` (the original stays where it was)
- [ ] The chat checked it: resolution, real frame rate, duplicated frames, and told you any limit
- [ ] Enough free disk space, or the reels moved to a bigger drive

## Phase 4 - A sample you like (you judge, the chat tunes)

`restore-a-sample`, `tune-a-recipe`.

- [ ] A 30-second before/after of a moment you chose, with the Family recipe
- [ ] You said what you like and what bothers you; the chat changed one thing at a time
- [ ] You said "this looks right": the recipe is recorded in `my_reels/PROGRESS.md`

## Phase 5 - The full reel (the PC, overnight)

`restore-full-reel`; if anything breaks, `fix-a-failed-run`.

- [ ] The PC stayed on and plugged in until the run finished
- [ ] `tools/run_report.py` shows no FAIL for the whole reel
- [ ] The restored files are in `my_reels/restored/<reel>/`

## You graduated when

- You watched your restored reel on the TV and it looks right to you.
- You changed one thing in a recipe yourself and saw the difference.
- You can say in a sentence why the reel is processed shot by shot.

## Always

- Every session starts by pulling updates to this guide (automatic).
- Your work is in `my_reels/`, which updates never touch.

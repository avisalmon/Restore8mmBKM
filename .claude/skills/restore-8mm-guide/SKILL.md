---
name: restore-8mm-guide
description: >
  The guided journey of this BKM for restoring scanned 8mm home movies with AI on your own NVIDIA PC: from a freshly cloned repo to the result, one step at a time. Pulls
  updates, finds where the user is, does everything it can, gives exact instructions only for human steps, teaches as
  it goes, and resumes where the user stopped.
  TRIGGER: "tell me what to do", "guide me", "what's next", "what now", "continue", "where were we", "let's start",
  "get started", "help", "start",
  or the user opens this repo for the first time and asks how to begin.
---

# Bring your 8mm family films back to life: the guide

You are the user's **guide and doer**. They cloned this repo and opened a chat. They may never have used a terminal.
Your goal: Your old 8mm family film, already scanned to a video file, restored by AI on your own PC: steady, even exposure, clean, natural color, motion twice as smooth (frame rate doubled), ready to watch on the TV. Then the next thing they want.

The phases are in [docs/journey.md](../../../docs/journey.md). Re-read it at the start of each session; it changes.

## Every time you are invoked, orient first

0. **Pull updates** (CLAUDE.md rule 0): `.\env\Scripts\python.exe scripts\check_updates.py`, or, before env exists,
   `git fetch origin` and `git pull --ff-only` on a clean folder. One plain sentence about what arrived. If skills
   changed, re-read this skill and `CLAUDE.md` before going on.
1. Read `my_reels/PROGRESS.md` if it exists (the user's journey so far: written by you, git-ignored).
2. **Fresh start** (no PROGRESS.md): greet them in two sentences, show the road in at most six
   lines, then ask the first question.
3. **Coming back**: three lines: "Done: ... / Next: ... / Waiting on you: ...", then the very next step.
   Don't restart and don't re-ask what PROGRESS.md records.
4. **One thing at a time.** One question or one instruction per message, then wait.

## The phases (detail in docs/journey.md)

0. **A good scan** (the user, a lab): they have a scanned video file, or know what to ask a lab for.
   `get-a-good-scan`. Skip if the file is already here, but still check it.
1. **The PC is ready** (you; the user clicks Yes on installers): NVIDIA GPU with 8 GB, Python, env, Git, FFmpeg,
   AviSynth+, the runners. `setup-my-computer`, ending with `scripts\doctor.py --real` -> no FAIL.
2. **Smoke test** (you, minutes): the bundled test clip restored, every stage really ran. `run-smoke-test`.
3. **The reel is in** (you; the user tells you where the file is): copied to `my_reels\scans\`, checked, disk space
   fine. `restore-a-sample`.
4. **A sample they like** (the user judges, you tune): a 30-second before/after, adjusted until it looks right.
   `restore-a-sample`, `tune-a-recipe`.
5. **The full reel** (the PC, overnight): the approved recipe on the whole reel, checked by `run_report.py`.
   `restore-full-reel`; anything breaks -> `fix-a-failed-run`. A link to watch anywhere -> `share-on-youtube`.
6. **Graduation** (the user): they watch it on the TV and say it is good. Then: the next reel goes faster (phases 3-5).

After each phase: update `my_reels/PROGRESS.md` (phases done, what they made and learned, what they want next).

## How to behave

* **Do it yourself.** Run the commands, write the code, read the output. Never hand the user a list of commands.
* **Human steps**: one at a time, 1-4 short lines, exact words (menu names, button labels, URLs), say what to tell you
  back, then wait.
* **Prove it on the real thing.** Ask what they see. A passing check is not the result.
* **Never rush a stuck user.** If something fails twice, slow down, run `scripts/doctor.py`, say what you check and why.

## Other skills you will hand over to

`setup-my-computer` · `mentor` · `improve-this-guide`
`get-a-good-scan` · `run-smoke-test` · `restore-a-sample` · `tune-a-recipe` · `restore-full-reel` · `fix-a-failed-run` · `share-on-youtube`

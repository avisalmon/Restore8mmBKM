# Restore8mmBKM

### Bring your 8mm family films back to life

<!-- last-updated:start -->
**Last updated 18 December 2026** · 3 new lessons · [See what's new](docs/lessons_log.md)
<!-- last-updated:end -->

**Start page: https://avisalmon.github.io/Restore8mmBKM/**

---

A BKM (best known method) for restoring scanned 8mm home movies with AI on your own NVIDIA PC. Your old 8mm family film, already scanned to a video file, restored by AI on your own PC: steady, even exposure, clean, natural color, motion twice as smooth, ready to watch on the TV.

Open this repo in VS Code with **Claude Code** or **GitHub Copilot** (Agent mode), type **"Tell me what to do"**
and the chat:

* installs what is missing on your computer,
* does the work with you, one step at a time, and stops only for what needs a human,
* teaches as it goes, and resumes where you stopped next time,
* pulls the newest version of this guide at the start of every session.

**You need** a Windows PC with an **NVIDIA graphics card with 8 GB or more**, and your film **already scanned** to a
video file ([what to ask a lab for](docs/getting_a_good_scan.md)).

**You will have:**

* every tool installed and checked by `scripts/doctor.py`, with pinned versions;
* a 30-second before/after of a moment you chose, tuned until you like it;
* your whole reel restored overnight: stabilized, deflickered per shot, dust and grain removed, color corrected,
  frame rate doubled by AI, as an AV1 file for the TV and an H.264 copy that plays anywhere;
* the exact recipe that made it, to use again on the next reel.

Examples, original and restored: on the [start page](https://avisalmon.github.io/Restore8mmBKM/#examples).

## Start here

1. Install [VS Code](https://code.visualstudio.com), [Git](https://git-scm.com/downloads), and an AI chat in VS Code
   (Claude Code, or GitHub Copilot in Agent mode).
2. In VS Code: **Ctrl+Shift+P** -> **Git: Clone** -> paste `https://github.com/avisalmon/Restore8mmBKM.git` -> pick a folder -> **Open**.
3. In the chat, type: `Tell me what to do`

Every click, and what a terminal is if you want one, is in [docs/get_started.md](docs/get_started.md).
The whole road is [docs/journey.md](docs/journey.md).

## What's in the box

```text
index.html             The start page (GitHub Pages)
CLAUDE.md              The AI's standing rules for this repo
.claude/skills/        The playbooks (source); .github/skills/ is the generated copy for GitHub Copilot
scripts/               doctor (read-only checks), check_updates, sync_skills
orchestrator/          The pipeline: shot detection, stages, resumable runs; paths.py says where reels live
recipes/               The four tested looks: faithful, family (default), vivid, max
runners/               AviSynth+ and the GPU models, each in its own env (installed by scripts/setup_runners.py)
tools/                 before_after.py, run_report.py, compare.py
assets/test_clip.mp4   A 3-second clip for the smoke test
my_reels/              YOUR scans and results (git-ignored, so updates never touch it)
docs/                  journey, scanning advice, the 10-step guide, background, gotchas, what's new
```

## Honest status

Verified on 5 December 2026, on one PC (Windows 11, RTX 4060 Laptop 8 GB, Python 3.12):

* `scripts/setup_runners.py` installed AviSynth+'s plugins and all three GPU runners **from scratch** in a fresh
  clone: every pinned download matched its checksum, both patches applied, every runner uses the GPU, and running it
  again is safe (skips what is done).
* `scripts/doctor.py --real`: no FAIL.
* Smoke test (Family and Max) on the bundled clip: every stage ran, 20 fps in, 40 fps out.
* A 30-second sample of a **real family reel** with Family: 8 shots, every stage did its work, 25 minutes; the
  before/after looks right.
* Max on 3 seconds of the same reel: the face runner restored real faces (54 frames); 18 minutes, so Max is for
  short moments, not whole reels.
* A **full 16.5-minute reel** with Family from this repo (6 December 2026): 261 shots, 11 hours under `--clean`, the
  working folder peaked at 24 GB plus 11 GB of finished mp4s. It found two bugs that the sample could not: a stitch
  that lost 57 seconds of running time, and one shot whose denoise silently passed through after an earlier killed
  run. Both are fixed and checked by `run_report.py` (gotchas 10 and 11).
* The recipes and the workflow come from the maintainer's workshop repo, where full reels were restored and watched
  (the examples on the start page).
* The full reel above was watched by the maintainer at the PC (18 December 2026) and judged good to go. The A/B
  decisions of the December technology review are now in the recipes: still edges everywhere, faces per track in
  Max, the flat grain model kept (it won a six-way grid), RemoveDirt kept for dust.

Not verified yet (see [docs/backlog.md](docs/backlog.md)): a PC that has nothing installed (Python, Git, FFmpeg and
AviSynth+ were already on this one), the pinned FFmpeg 9.0.2 (validated with a June 2026 build), disk use without
`--clean`, GPUs other than an 8 GB RTX 4060, and the GitHub Copilot path.

## License

[MIT](LICENSE).

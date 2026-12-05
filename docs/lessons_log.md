# What we learned, by date

The short version of every lesson added to this guide, newest first. Each line points to where the full rule lives.
They come from real sessions; most of them came from something going wrong.

## 2026-12-05

- **A long run must bound its disk use per unit of work, and the estimate must be measured, not guessed.** The first
  full reel from this repo would have filled the disk at shot 110; shots are now encoded and freed as they finish.
  [gotchas.md](gotchas.md) #7

- **A technology review every half year.** Five sourced passes found no model that replaces the pipeline on 8 GB, and
  ten cheaper changes that a viewer would see. [tech_review_2026-12.md](background/tech_review_2026-12.md)

- **The guide is born.** Bring your 8mm family films back to life: the first version, built from the maintainer's
  MOV8mm v3 workshop (tag `v3-bkm2`). [journey.md](journey.md)
- **A finished run can still be unrestored.** Runners pass a shot through unchanged on error, so every run is now
  checked with `tools/run_report.py`. [gotchas.md](gotchas.md) #3
- **One command installs the runners.** `scripts/setup_runners.py` replaces four manual READMEs: pinned commits,
  patches applied for you, every download checked by SHA-256. [setup-my-computer](../.claude/skills/setup-my-computer/SKILL.md)

# What we learned, by date

The short version of every lesson added to this guide, newest first. Each line points to where the full rule lives.
They come from real sessions; most of them came from something going wrong.

## 2026-12-18

- **One evaluation page, answered twelve days later in five minutes.** The decisions a remote maintainer could not
  make were put on one private page: a clip per question, forced choices, a copy-as-text button. The answers came
  back as one block and went straight into the recipes and the judge's calibration the same hour. Build the page
  while the pictures are fresh; the person answers when they can. [backlog.md](backlog.md)
- **The new model does not always win, and that is why it sits behind a switch.** Of five December changes judged
  at the PC, three were adopted (still edges, faces per track, the finer film grain over the coarser) and two were not
  (the flat noise grain beat every film variant on the grid, RemoveDirt stays for clean scans). Nothing had to be
  reverted, because every change shipped off by default and the recipes decided. [recipes](../recipes)
- **Green on the PC, red on GitHub.** Twelve new tests passed here and failed in CI: four called the Windows
  interpreter by a fixed path, eight needed ffprobe, which the bare runner does not have. Tests call
  `sys.executable`, clip tests skip without ffmpeg, and CI installs it. Watch the CI run after every push;
  a local pass is one machine's opinion. [ci.yml](../.github/workflows/ci.yml)
- **A judge's "same" is a miss when the person has a preference.** On the first calibration pair the chat tied
  three of six questions where the maintainer chose a side on all six; calibration counts a tie against the judge,
  and a judge that ties too often is as useless as one that is wrong. [tools/judge.py](../tools/judge.py)

## 2026-12-06

- **Independent frames go to independent processes, bounded.** The grain stage ran one frame at a time on one core
  with the GPU idle; a pool of workers with at most a few frames in flight (never `imap` over a generator, which
  would swallow a whole shot into memory), frames handed over in shared memory rather than pickled, made it 2.7x
  faster with pixel-identical output, since each frame is seeded by its index; the ceiling is memory bandwidth. [grain.py](../orchestrator/stages/grain.py)
- **Say what a run leaves behind, and give the user one command to clear it.** `tools/tidy.py` lists the leftovers
  with sizes and deletes only on `--yes`. [restore-full-reel](../.claude/skills/restore-full-reel/SKILL.md)
- **Results travel as links, not files.** A finished reel is 5-10 GB: it never goes into git and it does not go by
  mail. `share-on-youtube` puts it on the user's own channel (private by default, their decision, one-time sign-in
  that works from a phone) and keeps `uploads.json` as the pointer from the local result to its video.
  [share-on-youtube](../.claude/skills/share-on-youtube/SKILL.md)
- **The judge is the AI in the chat, not a model behind a key.** Everyone who uses this guide runs it with an AI
  beside them that can look at pictures, so a tool that asked for an `ANTHROPIC_API_KEY` was asking the user to buy
  what they already have. `judge.py pair` now writes the sheets and the questions, the chat opens them and answers,
  `judge.py answer` records the verdict; no SDK, nothing sent anywhere. [tune-a-recipe](../.claude/skills/tune-a-recipe/SKILL.md)
- **Every frame present and still 57 seconds short.** Per-shot mp4 segments inherit a slightly different frame rate
  and time base each (millisecond-rounded MKV timestamps), and the concat demuxer with stream copy does not rescale
  between them: the first full reel played 6 percent fast. Every mp4 is now written on one 90 kHz clock, older
  segments are remuxed onto it before the join, and `run_report.py` compares the output's running time with the
  master's. A check of "all frames there" is not a check of "plays right". [gotchas.md](gotchas.md) #10
- **A killed run leaves things behind that the next run trips on.** The AviSynth runner's FFMS2 index survived a
  killed run; the next run rebuilt the shot's input, the index no longer matched, and the stage passed the shot
  through. Runners now clear their own leftovers before they start. [gotchas.md](gotchas.md) #11
- **The first full run from a repo always finds what the sample cannot.** Two bugs above, both invisible on a
  30-second sample; plus the measured figures (11 hours, 24 GB peak, 11 GB of output for 16.5 minutes) that replaced
  three estimates in the docs, the skills and the doctor. [backlog.md](backlog.md)

## 2026-12-05 (evening)

- **Measure the problem before building the fix, on the reel itself.** A dust census of every scan on this PC
  (specks that live on one frame only, counted where nothing moves) showed the family reel is clean and the older
  scans are grainy, not dusty: a naive count had flagged patterned dresses in motion as "dust". The dust A/B
  therefore runs on synthetic specks with a known mask. [backlog.md](backlog.md), SpotLess item
- **One white balance for the reel, each shot pulled toward it.** Per-shot gray-world balance made the colour drift
  from shot to shot (a 17-unit range in red-green across 110 shots); the colour stage now takes
  `"reference": "reel"`, measured once on the master and cached. [tune-a-recipe](../.claude/skills/tune-a-recipe/SKILL.md)
- **Every face, each in its own window.** The face stage has a `tracks` mode: faces are tracked, cut as steady 512 px
  windows, restored one track at a time with a short window, and pasted back only where the restorer changed pixels,
  at 75 percent. Memory is one window, not the shot; the runner logs a time per phase. Off by default until the A/B.
  [runners/keep/tracks.py](../runners/keep/tracks.py)
- **A judge that compares, never scores.** `tools/judge.py`: picture numbers (flicker, sharpness, halo, grain,
  shimmer) in seconds, then contact sheets with magnified crops and an 8-frame strip, and six forced-choice
  questions to a vision model with a reason each; calibrated against a person before it is trusted.
  [tune-a-recipe](../.claude/skills/tune-a-recipe/SKILL.md)
- **FFmpeg's `select` expression has a length limit.** Picking frames by a list of `eq(n,i)` terms stops returning
  frames past about 40 terms, silently; sample with `not(mod(n,step))` instead. [tools/judge.py](../tools/judge.py)

## 2026-12-05

- **Runners are read from disk per shot: never edit them under a running reel; recipes spell every mode out.**
  [gotchas.md](gotchas.md) #8, #9
- **A fill that invents pixels loses to a crop that does not.** The border fill from neighbouring frames left a frozen
  strip; a per-shot crop to what 95 percent of frames cover keeps the edges still with nothing invented.
  [tech_review_2026-12.md](background/tech_review_2026-12.md) tier 1 item 1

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

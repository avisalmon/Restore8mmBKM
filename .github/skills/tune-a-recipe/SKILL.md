---
name: tune-a-recipe
description: >
  Turn what the user says about a restored sample ("too smooth", "faces look plastic", "colors too blue", "still
  flickers", "too sharp", "I miss the grain") into a small change in a recipe, saved as their own recipe in
  my_reels/recipes, rerun on the same sample and compared. One change at a time.
  TRIGGER: "too smooth", "too sharp", "waxy", "plastic", "colors are off", "too blue", "too warm", "still flickers",
  "shaky", "grain", "tune", "adjust", "change the recipe", "I don't like it", "make it", "can it be".
---

# Tune a recipe

The user says what they see; you translate it to one dial, rerun the **same sample**, and show a new before/after.
Never change two things at once: they could not tell which one helped.

## Where changes go

Never edit `recipes/*.json` (an update would overwrite it, CLAUDE.md rule 4). Copy the recipe to
`my_reels\recipes\<name>.json`, change `"name"` to match the file name (e.g. `family_warm`), and edit there. The
pipeline looks in `my_reels\recipes\` first, so `--recipe family_warm` just works.

## What they say -> what to change

| They say | Stage and dial | Direction |
|---|---|---|
| "too smooth", "plastic", "lost detail" | `denoise.strength` | `aggressive` -> `medium` -> `light` |
| "still grainy / noisy" | `denoise.strength` | -> `max` |
| "too sharp", "halos" | `sharpen.strength`, `sharpen.unsharp` | lower by 0.2-0.3 |
| "soft", "blurry" | `sharpen.strength` | up to 1.1 at most |
| "flicker", "brightness pumps" | `photometric.window` | 31 -> 45 (slower average) |
| "one corner flickers" | `photometric.tiles` | 4 (local) is already on in Family |
| "too shaky" | `stabilize.smoothing` | 5 -> 10 (zoom stays off: `optzoom` 0) |
| "floaty", "seasick" | `stabilize.smoothing` | lower, 5 -> 3 |
| "too blue / too cold" | `color.lut_blend`, `color.neutral_wb` | blend 0.22 -> 0.35 |
| "too orange / too warm" | `color.lut_blend` | 0.22 -> 0.1 or 0 |
| "washed out", "dull" | `color.saturation`, `light.contrast` | 1.2 -> 1.35; 0.08 -> 0.12 |
| "too colorful" | `color.saturation` | -> 1.0 |
| "the colour jumps from shot to shot", "one shot is pink, the next green" | `color.reference` | add `"reference": "reel"` (one white balance for the reel, each shot pulled 60% toward it; `reference_strength` 0.6 -> 0.8 for more) |
| "dark faces", "milky blacks" | `light.black_strength` | 0.55 -> 0.4 (less lift) or 0.7 |
| "motion looks fake / soap opera" | remove the `interpolate` stage | keeps the film's own cadence |
| "I miss the film grain" | `grain.strength` | 7 -> 12 |
| "faces are blurry" | add `faces` (KEEP), as in `max` | slow; check for waxy faces |
| "only one face got fixed", "the others are still soft" | `faces.mode` | `whole` -> `tracks` (every face on screen, each in its own window) |
| "the fixed faces look waxy" | `faces.blend` (tracks mode) | 0.75 -> 0.6 (more of the real face); or `faces.min_face_frac` 0.08 -> 0.12 to leave small faces alone |
| "dust specks remain", "dirt flashes" | `scratch.method` | `removedirt` -> `spotless` (motion-compensated); check moving areas for smearing |

## When the eye is tired: you are the judge

Two renders of the same cut can be compared by numbers and by eye, pairwise, before the user looks. **The judge is
you, the AI in this chat**: you can open pictures, so there is no key to buy and nothing is sent anywhere.

```powershell
.\env\Scripts\python.exe tools\judge.py metrics A.mp4 B.mp4          # flicker, sharpness, halo, grain, shimmer, in seconds
.\env\Scripts\python.exe tools\judge.py pair A.mp4 B.mp4 --out my_reels\judge\<name>
```

`pair` writes contact sheets (the same frame from both sides, 2x face and edge crops, an 8-frame strip) with the
sides shuffled, and `questions.md`. Then:

1. Open every sheet (the Read tool shows pictures) and answer the six forced-choice questions (wax, halos, shimmer,
   flicker, film texture, overall) with A, B or same and one sentence saying what you saw. Answer only from the
   pictures; "same" is a fine answer; a still sheet cannot show grain motion, so say so rather than guess.
2. Write them as `answers.json` in the shown letters and record them:
   `.\env\Scripts\python.exe tools\judge.py answer my_reels\judge\<name> --answers answers.json`
   The record translates the letters back to the clips the user named and keeps your reasons.

The judge ranks and explains; **the user decides**. Read your reasons out loud, then show the before/after. When the
user answers the same questions on a pair, keep their answers in `my_reels/judge/calibration.json` and run
`judge.py calibrate` now and then: a question where you and the user disagree is one you stop trusting yourself on.

Each stage is explained, with pictures of what it fixes, in [docs/guide/](../../../docs/guide/) (10 chapters) and the
long story of how the Family recipe was found is [docs/background/story.md](../../../docs/background/story.md).
Use them to explain *why* in one sentence (CLAUDE.md rule 6).

## Loop

1. Change one dial in the user's recipe. Say what you changed and why.
2. Rerun the same `--cut`, then `run_report.py` and `before_after.py` with the new recipe name.
3. Ask: better, worse, or the same? Keep or revert. Two or three rounds is usual; after five, suggest going back to
   Family and stopping: the eye gets tired.
4. Record the winning recipe name and what changed in `my_reels/PROGRESS.md`.

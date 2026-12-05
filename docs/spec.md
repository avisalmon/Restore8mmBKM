# Spec: Restore8mmBKM

## What it is

A BKM for restoring scanned 8mm home movies with AI on your own NVIDIA PC. Your old 8mm family film, already scanned to a video file, restored by AI on your own PC: steady, even exposure, clean, natural color, motion twice as smooth, ready to watch on the TV. The user sets up an editor with an AI chat, clones this repo and says
"Tell me what to do"; the AI guides them, installs what is needed and does the work with them, teaching as it goes.

## Audience

Adults with old family reels who have never written code. They own a Windows PC with an NVIDIA card of 8 GB or more
and will let it work for hours. English only.

## Decisions

* **Windows first.** Other platforms are adapted by the chat and marked unverified until someone tests them.
* **The user's work never conflicts with updates**: it lives in git-ignored `my_reels/`; every session pulls.
* **Pinned versions**, so what works today works next year.
* **An NVIDIA GPU with 8 GB or more is a requirement**, checked first by the doctor. The pipeline's AI stages
  (frame interpolation, optional upscale and faces) need CUDA. Tested on an RTX 4060 Laptop, 8 GB.
* **The method is copied in, not linked.** The pipeline comes from the maintainer's workshop repo (MOV8mm v3, tag
  `v3-bkm2`); this repo stands alone with the code, the four tested recipes and the knowledge.
* **Shot-aware.** The reel is split into shots first and every exposure and color fix is computed per shot: that,
  not resolution, is what makes old footage read as modern (docs/background/research.md).
* **Four recipes, not twenty-four.** Faithful, Family (the default and best known method), Vivid, Max. The user's own
  tweaks live in `my_reels/recipes/` and win over the built-in ones.
* **Each AI model in its own `env`** (`runners/`), called as a separate process, so their libraries never conflict.
  `scripts/setup_runners.py` installs them with pinned versions and checksums.
* **Runners never crash a reel; they pass a shot through unchanged.** So every run is checked with
  `tools/run_report.py` before anyone judges it.
* **Videos never go in git.** GitHub refuses files over 100 MB and restored reels are gigabytes. Examples are
  YouTube videos; the repo holds only a 93 KB test clip.
* **Users never push.** They clone, and every session pulls updates; their reels live in git-ignored `my_reels/`.

## Not in scope

* Scanning the film (advice only: docs/getting_a_good_scan.md).
* PCs without an NVIDIA GPU of 8 GB, macOS and Linux (untested; the chat may try, and must say so).
* Editing, titles, music, sharing or uploading the result.
* Sound restoration (8mm home movies are usually silent; sound reels keep their audio untouched where present).

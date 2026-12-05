---
name: get-a-good-scan
description: >
  Help the user get their 8mm or Super 8 film scanned well before any restoration: which lab or scanner, exactly what
  to ask for (frame by frame, native frame rate, overscan, no lab processing, high bit rate), how to handle old film,
  and checking a scan file they already have (resolution, real frame rate, duplicated frames, cropping).
  TRIGGER: "scan my film", "where do I scan", "which lab", "film scanner", "telecine", "what should I ask the lab",
  "is my scan good", "check my scan", "I don't have a scan yet", "Super 8", "digitize my reels", or phase 0 of the guide.
---

# Get a good scan

This BKM starts from a scanned video file. **The scan sets the ceiling**: the pipeline can remove flicker, dust, shake
and noise, but it cannot invent detail a soft or compressed scan threw away. The full chapter, with sources, is
[docs/getting_a_good_scan.md](../../../docs/getting_a_good_scan.md). Read it before answering; prices there are dated.

## If they do not have a scan yet

1. Ask one question: do they want a lab to do it, or to buy/borrow a scanner? (Default: a lab. Fewer surprises.)
2. Give them the "what to ask for" checklist from the doc as a short email they can paste. The five lines that matter
   most: **frame by frame** (not filmed off a projector screen), **native frame rate** (16 or 18 fps, 24 for sound
   reels, with no duplicated frames), **overscan** (edges visible), **no lab noise reduction, sharpening, stabilizing
   or cropping**, **high bit rate or ProRes**, at least 1080p.
3. Warn about mail-in consumer services that deliver 480p, cropped, frame-rate-converted MP4 (the doc names which).
4. Old film: **do not project it first** to "check it"; a vinegar smell or brittle splices go to the lab as they are.
5. Record in `my_reels/PROGRESS.md`: "Phase 0: waiting for the scan from <lab>". The journey resumes when it arrives.

## If they already have a scan: check it (do this yourself)

```powershell
ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,width,height,r_frame_rate,avg_frame_rate,bit_rate,nb_frames -of default=nw=1 "my_reels\scans\<file>"
```

Read it for them:
* **Resolution**: under 1080 lines tall -> it will work, but say honestly that sharpness is limited.
* **Frame rate 25, 29.97 or 30** for a home movie usually means the lab padded it with duplicated frames. Check:
  `ffmpeg -i <file> -t 20 -vf mpdecimate -loglevel debug -f null - 2>&1 | Select-String "drop" | Measure-Object`
  Many drops = duplicates. The pipeline still runs, but stabilization and interpolation work better on unique frames. Do not "fix" it silently; tell the user and ask.
* **Codec h264 with a low bit rate** (under about 10 Mb/s at 1080p) -> compression blocks the denoiser cannot remove.
* **Black or cropped edges**: grab a frame and look at it with the user:
  `ffmpeg -ss 30 -i <file> -frames:v 1 my_reels\frame_check.png`

Then say in two sentences: "good to go" or "usable, with this limit", and continue the guide.

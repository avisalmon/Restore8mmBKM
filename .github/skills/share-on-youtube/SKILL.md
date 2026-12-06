---
name: share-on-youtube
description: >
  Put a restored reel, or a short A/B clip, on the user's OWN YouTube channel (private by default) so they can
  watch it on a phone, a laptop or the TV from anywhere, and keep the link as the pointer to that result. Only
  when the user asks; it is their family film. One-time sign-in that works from a remote phone.
  TRIGGER: "put it on YouTube", "upload it", "share it", "a link I can watch on my phone", "watch it on the TV
  away from home", "send me the reel", "youtube".
---

# Share on YouTube (the user's own channel, private by default)

A finished reel is 5-10 GB: it never goes into git and it does not travel by mail. A YouTube link does, and it
plays on every device signed in to the same account, including the TV. **The user decides to share** (CLAUDE.md
rule 7). Never upload without being asked, and default to `private` (only the owner can watch); `unlisted` is for
sending a link to family; `public` only when they say so.

## One-time setup (a person does three clicks-worth; you do the rest)

`tools/youtube_upload.py auth` prints exactly what is missing. The human steps, in the Google Cloud console
(a laptop is easier than a phone, but a phone works):

1. A project, "APIs & Services" -> "Library" -> enable **YouTube Data API v3**.
2. "OAuth consent screen" -> External. Either add their own Gmail as a **test user** (the token then expires every
   7 days and `auth` is repeated), or set the app **In production** (the sign-in shows an "unverified app" warning
   once, click through; the token then refreshes itself).
3. "Credentials" -> "Create credentials" -> "OAuth client ID" -> **Desktop app** -> "Download JSON", saved as
   `my_reels/youtube/client_secret.json` (git-ignored). If the user is remote, they can mail the file to
   themselves and you fetch it; **never** paste its contents into a chat.

Then the sign-in, which works with the user on another device:

```powershell
.\env\Scripts\python.exe tools\youtube_upload.py auth
```

Send them the link it prints. They open it anywhere, sign in, approve; the browser lands on an error page at
`http://localhost:1/?code=...` (expected). They send you that page's address, and you finish:

```powershell
.\env\Scripts\python.exe tools\youtube_upload.py auth --code "<the address they sent>"
```

## Uploading

```powershell
.\env\Scripts\python.exe tools\youtube_upload.py upload my_reels\restored\<scan>\<file>.viewing.mp4 --title "<reel> (restored, family recipe)" --description "<what and when>"
.\env\Scripts\python.exe tools\youtube_upload.py list
```

* Upload the `.viewing.mp4` (AV1; YouTube takes it) or the `.sharing.mp4` (H.264) of a reel. For an A/B, make a
  short side-by-side first (the compare clips in `my_reels/experiments/`), one pair per video, labelled on the
  picture, so the user can name what they prefer.
* Resumable: a dropped connection retries by itself; a 5 GB reel takes 10-30 minutes on a home line.
* Every upload is appended to `my_reels/youtube/uploads.json` with the file's hash and the link. **That file is the
  pointer**: when the user later deletes the big local file, the link and which recipe made it (`.recipe.json`)
  remain.
* YouTube may force uploads from an unverified API project to `private` (Google's docs say both). Private still
  plays for the owner on every signed-in device, which is all a remote evaluation needs. Public examples for a
  start page are uploaded by hand in the browser.

## Evaluating from a distance

Phone screens hide grain and show edges and faces well; the TV shows all of it. For each decision make one
short clip with both sides labelled on the picture, upload it, and ask the six judge questions
(`tune-a-recipe`, "you are the judge"): the user answers A, B or same with a sentence each. Record their answers
with `judge.py answer --by <name>` and run `judge.py calibrate` now and then.

"""youtube_upload.py — put a restored reel (or an A/B clip) on the user's OWN YouTube channel, private by
default, and keep the pointer.

Why: a finished reel is 5-10 GB. It never goes into git, and a link is what you watch on a phone or on the TV
from anywhere. The user decides to share (CLAUDE.md rule 7); this tool only does what they ask, and the default
is private, which only the signed-in owner can watch.

One-time setup (a human does steps 1-3, once; the chat does the rest):
  1. https://console.cloud.google.com -> a project -> "APIs & Services" -> "Library" -> enable "YouTube Data API v3".
  2. "OAuth consent screen": External. Either add yourself as a test user (then the token expires every 7 days
     and `auth` must be repeated), or set the app "In production" (the sign-in shows an "unverified app" warning
     you click through once, and the token keeps refreshing itself).
  3. "Credentials" -> "Create credentials" -> "OAuth client ID" -> "Desktop app" -> "Download JSON" and save it as
     my_reels/youtube/client_secret.json  (git-ignored; never paste it in a chat).
  4. python tools/youtube_upload.py auth
     prints a sign-in link. Open it on ANY device (the phone is fine), sign in, approve. The browser then lands on
     an unreachable page at http://localhost:1/?code=... : copy that page's address and run
     python tools/youtube_upload.py auth --code "<the address, or just the code>"
     The token is saved in my_reels/youtube/token.json and refreshes itself from then on.

Then, as often as you like:
  python tools/youtube_upload.py upload my_reels/restored/<scan>/<file>.mp4 --title "..." [--description "..."]
                                        [--privacy private|unlisted|public]
  python tools/youtube_upload.py list

Every upload is appended to my_reels/youtube/uploads.json (file, sha256 prefix, title, url, privacy, date): that
file is the pointer from a local result to its video, and it survives the local file being deleted.

Known limit: YouTube may restrict uploads made through an API project that Google has not verified to private
viewing (the docs say both; see docs/backlog.md). Private videos still play on every device signed in to the same
account, which is all a remote A/B needs. Public examples for the start page are uploaded by hand in the browser.

Set R8_YOUTUBE_DIR to use another folder for the secret, the token and the log (tests do).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
REDIRECT = "http://localhost:1/"          # unreachable on purpose: the user copies the address it lands on
CHUNK = 8 * 1024 * 1024
RETRIES = 10


def yt_dir() -> Path:
    return Path(os.environ.get("R8_YOUTUBE_DIR") or ROOT / "my_reels" / "youtube")


def secret_path() -> Path:
    return yt_dir() / "client_secret.json"


def token_path() -> Path:
    return yt_dir() / "token.json"


def log_path() -> Path:
    return yt_dir() / "uploads.json"


SETUP_HELP = (
    "No {secret} yet. One-time setup, by a person:\n"
    "  1. console.cloud.google.com -> a project -> APIs & Services -> Library -> enable 'YouTube Data API v3'\n"
    "  2. OAuth consent screen -> External (add yourself as a test user, or set it In production)\n"
    "  3. Credentials -> Create credentials -> OAuth client ID -> Desktop app -> Download JSON\n"
    "     and save it as {secret}\n"
    "  then: python tools/youtube_upload.py auth"
)


def parse_code(text: str) -> str:
    """The user pastes either the whole address the browser landed on or the bare code."""
    text = text.strip().strip('"').strip("'")
    if "code=" in text:
        q = parse_qs(urlparse(text).query)
        if q.get("code"):
            return q["code"][0]
        return parse_qs(text.split("?", 1)[-1]).get("code", [text])[0]
    return text


def sha_prefix(path: Path, n: int = 16) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()[:n]


def read_log() -> list[dict]:
    p = log_path()
    if not p.exists():
        return []
    return json.loads(p.read_text(encoding="utf-8"))


def record_upload(entry: dict) -> None:
    rows = read_log()
    rows.append(entry)
    log_path().parent.mkdir(parents=True, exist_ok=True)
    log_path().write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")


# ----------------------------------------------------------------------------- auth

def _flow():
    from google_auth_oauthlib.flow import Flow
    return Flow.from_client_secrets_file(str(secret_path()), scopes=SCOPES, redirect_uri=REDIRECT)


def load_credentials():
    """The saved token, refreshed when it has expired; None when `auth` has not been done."""
    if not token_path().exists():
        return None
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    creds = Credentials.from_authorized_user_file(str(token_path()), SCOPES)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        token_path().write_text(creds.to_json(), encoding="utf-8")
    return creds if creds.valid else None


def cmd_auth(args) -> int:
    if not secret_path().exists():
        print(SETUP_HELP.format(secret=secret_path()))
        return 2
    flow = _flow()
    if not args.code:
        url, _ = flow.authorization_url(access_type="offline", prompt="consent", include_granted_scopes="false")
        print("Open this link on any device, sign in to the YouTube account, approve:\n")
        print(url)
        print("\nThe browser will then show an error page at http://localhost:1/?code=... (that is expected).")
        print("Copy that page's address and run:  python tools/youtube_upload.py auth --code \"<address>\"")
        return 0
    code = parse_code(args.code)
    flow.fetch_token(code=code)
    token_path().parent.mkdir(parents=True, exist_ok=True)
    token_path().write_text(flow.credentials.to_json(), encoding="utf-8")
    print(f"signed in; token saved to {token_path()} (git-ignored). You can upload now.")
    return 0


# ----------------------------------------------------------------------------- upload

def cmd_upload(args) -> int:
    path = Path(args.file)
    if not path.exists():
        print(f"no such file: {path}")
        return 2
    if not secret_path().exists():
        print(SETUP_HELP.format(secret=secret_path()))
        return 2
    creds = load_credentials()
    if creds is None:
        print("not signed in yet: run  python tools/youtube_upload.py auth")
        return 2
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)
    body = {
        "snippet": {"title": args.title, "description": args.description or ""},
        "status": {"privacyStatus": args.privacy, "selfDeclaredMadeForKids": False},
    }
    media = MediaFileUpload(str(path), chunksize=CHUNK, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    size_mb = path.stat().st_size / 1e6
    print(f"uploading {path.name} ({size_mb:.0f} MB) as {args.privacy}: {args.title!r}")
    t0 = time.time()
    response, errors, last_pct = None, 0, -1
    while response is None:
        try:
            status, response = request.next_chunk()
            if status:
                pct = int(status.progress() * 100)
                if pct // 5 != last_pct // 5:
                    print(f"  {pct:3d}%  {time.time() - t0:5.0f} s")
                    last_pct = pct
        except HttpError as e:
            if e.resp.status in (500, 502, 503, 504) and errors < RETRIES:
                errors += 1
                wait = min(2 ** errors, 60)
                print(f"  server {e.resp.status}, retry {errors}/{RETRIES} in {wait} s")
                time.sleep(wait)
                continue
            print(f"upload failed ({e.resp.status}): {e}")
            return 1
        except (ConnectionError, TimeoutError, OSError) as e:
            if errors < RETRIES:
                errors += 1
                wait = min(2 ** errors, 60)
                print(f"  connection dropped ({type(e).__name__}), retry {errors}/{RETRIES} in {wait} s")
                time.sleep(wait)
                continue
            print(f"upload failed: {e}")
            return 1
    vid = response["id"]
    url = f"https://youtu.be/{vid}"
    got_privacy = response.get("status", {}).get("privacyStatus", args.privacy)
    entry = {
        "file": str(path), "sha256": sha_prefix(path), "title": args.title, "url": url,
        "privacy": got_privacy, "date": datetime.now().isoformat(timespec="minutes"),
        "seconds": round(time.time() - t0),
    }
    record_upload(entry)
    print(f"\ndone in {entry['seconds']} s: {url}  (privacy: {got_privacy})")
    if got_privacy != args.privacy:
        print(f"note: YouTube set it to {got_privacy}, not {args.privacy} (an unverified API project); it still plays "
              "on every device signed in to this account.")
    print(f"pointer kept in {log_path()}")
    return 0


def cmd_list(args) -> int:
    rows = read_log()
    if not rows:
        print("nothing uploaded yet")
        return 0
    for r in rows:
        print(f"{r['date']:16s} {r['privacy']:8s} {r['url']:30s} {r['title']}  <- {Path(r['file']).name}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("auth", help="sign in once (prints a link; then --code with what the browser landed on)")
    a.add_argument("--code", help="the address the browser landed on after approving, or the bare code")
    u = sub.add_parser("upload", help="upload one file to the signed-in channel")
    u.add_argument("file")
    u.add_argument("--title", required=True)
    u.add_argument("--description", default="")
    u.add_argument("--privacy", choices=["private", "unlisted", "public"], default="private")
    sub.add_parser("list", help="what was uploaded, with the links")
    args = ap.parse_args()
    return {"auth": cmd_auth, "upload": cmd_upload, "list": cmd_list}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())

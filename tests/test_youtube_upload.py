"""share-on-youtube: the tool explains the one-time setup when nothing is configured, refuses to upload before
the sign-in, keeps a pointer per upload, and reads the code out of the address the browser landed on. No test
touches the network or the user's real my_reels/youtube folder."""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import youtube_upload as yt  # noqa: E402

PY = Path(sys.executable)   # the interpreter running the tests, on any OS


def _run(tmp, *args):
    env = {**os.environ, "R8_YOUTUBE_DIR": str(tmp)}
    return subprocess.run([str(PY), str(ROOT / "tools" / "youtube_upload.py"), *map(str, args)],
                          capture_output=True, text=True, cwd=str(ROOT), env=env)


def test_help_names_the_three_commands():
    r = subprocess.run([str(PY), str(ROOT / "tools" / "youtube_upload.py"), "--help"],
                       capture_output=True, text=True, cwd=str(ROOT))
    assert r.returncode == 0
    for word in ("auth", "upload", "list"):
        assert word in r.stdout


def test_without_a_client_secret_auth_explains_the_setup(tmp_path):
    r = _run(tmp_path, "auth")
    assert r.returncode == 2
    assert "client_secret.json" in r.stdout and "YouTube Data API v3" in r.stdout and "Desktop app" in r.stdout


def test_upload_refuses_before_sign_in_and_touches_nothing(tmp_path):
    clip = ROOT / "assets" / "test_clip.mp4"
    r = _run(tmp_path, "upload", clip, "--title", "x")
    assert r.returncode == 2
    assert "client_secret.json" in r.stdout
    (tmp_path / "client_secret.json").write_text("{}", encoding="utf-8")
    r = _run(tmp_path, "upload", clip, "--title", "x")
    assert r.returncode == 2 and "auth" in r.stdout
    assert not (tmp_path / "uploads.json").exists()


def test_the_default_privacy_is_private():
    src = (ROOT / "tools" / "youtube_upload.py").read_text(encoding="utf-8")
    assert 'default="private"' in src


def test_parse_code_takes_the_landing_address_or_the_bare_code():
    addr = "http://localhost:1/?state=abc&code=4%2F0AbCdEf-ghi&scope=https://www.googleapis.com/auth/youtube.upload"
    assert yt.parse_code(addr) == "4/0AbCdEf-ghi"
    assert yt.parse_code('  "4/0AbCdEf-ghi" ') == "4/0AbCdEf-ghi"


def test_the_pointer_file_keeps_file_hash_and_link(tmp_path, monkeypatch):
    monkeypatch.setenv("R8_YOUTUBE_DIR", str(tmp_path))
    clip = ROOT / "assets" / "test_clip.mp4"
    yt.record_upload({"file": str(clip), "sha256": yt.sha_prefix(clip), "title": "t", "url": "https://youtu.be/x",
                      "privacy": "private", "date": "2026-12-06T07:00", "seconds": 1})
    rows = json.loads((tmp_path / "uploads.json").read_text(encoding="utf-8"))
    assert rows[0]["url"].startswith("https://youtu.be/") and len(rows[0]["sha256"]) == 16
    r = _run(tmp_path, "list")
    assert r.returncode == 0 and "https://youtu.be/x" in r.stdout


def test_secrets_and_tokens_are_git_ignored():
    ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "my_reels/*" in ignore
    assert "client_secret" in ignore and "token.json" in ignore

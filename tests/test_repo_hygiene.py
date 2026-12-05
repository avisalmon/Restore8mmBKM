"""Things that must never land in a public repo people clone, and a BKM that still has blanks in it."""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def tracked_files():
    done = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True)
    return [ROOT / line for line in done.stdout.splitlines() if line]


def text_files():
    for path in tracked_files():
        if path.exists() and path.suffix not in (".bin", ".png", ".jpg", ".pdf", ".zip"):
            yield path, path.read_text(encoding="utf-8", errors="ignore")


def test_virtualenv_secrets_and_user_work_are_ignored():
    ignore = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    for must in ("env/", ".env", "my_reels/*", "!my_reels/README.md"):
        assert must in ignore, must
    files = {p.relative_to(ROOT).as_posix() for p in tracked_files()}
    assert not any(f.startswith("env/") for f in files)
    assert {f for f in files if f.startswith("my_reels/")} <= {"my_reels/README.md"}


def test_no_passwords_or_keys_in_code_or_docs():
    pattern = re.compile(r"""(password|passwd|pswd|api_key|apikey|secret|token)\s*=\s*["'][^"'.{}<>]{6,}["']""", re.I)
    for path, text in text_files():
        assert not pattern.search(text), f"looks like a secret in {path.relative_to(ROOT)}"


def test_relative_links_in_docs_point_at_real_files():
    link = re.compile(r"\]\((?!https?:|mailto:|#)([^)#\s]+)")
    for md in [ROOT / "README.md", ROOT / "CLAUDE.md", *ROOT.glob("docs/*.md"), *ROOT.glob(".claude/skills/*/SKILL.md")]:
        for target in link.findall(md.read_text(encoding="utf-8")):
            assert (md.parent / target).resolve().exists(), f"{md.relative_to(ROOT)} -> {target}"


def test_no_template_blanks_left():
    """The scaffold marks every place that needs the domain's content with "BKM-TODO:" or {{ }}. A BKM is not ready
    to publish while any are left: this test lists them all, as a to-do list."""
    blanks = []
    for path, text in text_files():
        if path.name == "test_repo_hygiene.py":
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if "BKM-TODO:" in line or re.search(r"\{\{[A-Z_]+\}\}", line):
                blanks.append(f"{path.relative_to(ROOT)}:{number}: {line.strip()[:90]}")
    assert not blanks, "fill these in:\n" + "\n".join(blanks)

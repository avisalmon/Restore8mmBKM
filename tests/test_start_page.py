"""The start page is the link that goes to people: English only, hands over to the AI, explains the terminal
before any command, and shows real before/after examples without hosting any video in the repo."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "index.html").read_text(encoding="utf-8")
VISIBLE = re.sub(r"<!--.*?-->", "", HTML, flags=re.S)


def test_the_page_is_english_only():
    assert '<html lang="en" dir="ltr"' in HTML
    assert not re.search(r"[֐-׿]", HTML), "Hebrew text left on an English-only page"
    assert 'lang="he"' not in HTML


def test_the_page_hands_over_to_the_ai():
    for must in ("git clone https://github.com/avisalmon/Restore8mmBKM.git", "Git: Clone", "Tell me what to do",
                 "code.visualstudio.com", "git-scm.com"):  # fmt: skip
        assert must in HTML, must


def test_the_terminal_is_explained_before_it_is_used():
    """Most people have never seen a command line: clone with clicks first, and explain the terminal before any command."""
    assert HTML.index("What is a terminal?") < HTML.index("git clone https://")
    for must in ("New Terminal", "prompt", "Ctrl</kbd>+<kbd>V", "Red text"):
        assert must in HTML, must


def test_the_gpu_requirement_is_said_up_front():
    assert HTML.index("NVIDIA") < HTML.index('id="ai"'), "say the GPU requirement before the setup steps"
    assert "8 GB" in HTML


def test_examples_are_youtube_embeds_not_files_in_the_repo():
    embeds = re.findall(r'src="https://www\.youtube(?:-nocookie)?\.com/embed/[\w-]+', VISIBLE)
    assert len(embeds) >= 3, "show real before/after examples"
    assert not re.search(r'src="[^"]+\.(mp4|mkv|mov|webm)"', VISIBLE), "video files do not go in the repo"


def test_local_images_exist():
    for src in re.findall(r'src="(assets/[^"]+)"', VISIBLE):
        assert (ROOT / src).exists(), src


def test_the_scanning_chapter_is_linked():
    assert "docs/getting_a_good_scan.md" in HTML

"""Install everything the restoration needs that is not plain Python: AviSynth+ and its 5 plugins,
and the three GPU runners (Real-ESRGAN upscale, KEEP faces, RIFE interpolation), each in its own `env`.

    .\\env\\Scripts\\python.exe scripts\\setup_runners.py            # everything (about 10 GB download, 20-40 min)
    .\\env\\Scripts\\python.exe scripts\\setup_runners.py avisynth   # one part: avisynth | upscale | keep | rife
    .\\env\\Scripts\\python.exe scripts\\setup_runners.py --check    # only report what is installed, change nothing

Safe to run again: every step checks first and skips what is already done. Every download is pinned
and checked against a SHA-256; a mismatch stops with a clear message instead of using a bad file.
Needs: Python 3.12 (the `py -3.12` launcher), git, an NVIDIA GPU, internet.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNNERS = ROOT / "runners"

TORCH = ["torch==2.6.0", "torchvision==0.21.0", "--index-url", "https://download.pytorch.org/whl/cu124"]
AVISYNTH_WINGET = ["winget", "install", "--id", "AviSynth.AviSynthPlus", "--version", "3.7.5.4289", "--source",
                   "winget", "--silent", "--accept-package-agreements", "--accept-source-agreements"]

# name -> (release archive url, archive sha256, path of the x64 dll inside the archive, dll sha256)
PLUGINS = {
    "ffms2.dll": ("https://github.com/FFMS/ffms2/releases/download/5.0/ffms2-5.0-msvc.7z",
                  "e867a3df7262865107df40f230f5b8e1455905eba9b8852e6f35b1227537caeb",
                  "ffms2-5.0-msvc/x64/ffms2.dll",
                  "970d3f8d170fd13a2dd8a7e8a7f56b0ce5a1dc7eea79d1774bbb2c2cab47e3f0"),
    "mvtools2.dll": ("https://github.com/pinterf/mvtools/releases/download/2.7.47/mvtools-2.7.47-with-depans20260424.7z",
                     "651d01230b884866b1bf6058347021d63b696bd1ede80abfa6cedf965694b45c",
                     "x64/MSVC/mvtools2.dll",
                     "a02c180aae594f8b988ddfecb1746b837e91e78c214d8ff81817404f04b021c6"),
    "RgTools.dll": ("https://github.com/pinterf/RgTools/releases/download/1.2/RgTools-v1.2.7z",
                    "a8fb8a4a892b2215a377689ec2c207a00dec29297c2fb5eb7236751a4cece72c",
                    "x64/RgTools.dll",
                    "5727c20ab0e395f40604fb3ef3424e214f0d4e66975e6b51fd2b7c183c8e465c"),
    "RemoveDirt.dll": ("https://github.com/pinterf/RemoveDirt/releases/download/v1.1/RemoveDirt-1.1.7z",
                       "732eaa8425d42cbe3bc4ccd2bdab74ff58eb9d58e76ee8565c0a349c0dcbe083",
                       "x64/RemoveDirt.dll",
                       "fb8190a0252da5a44d01896367662973de442f02ad119dba66fbfa0363c044a1"),
    "DeScratch.dll": ("https://github.com/vapoursynth/descratch/releases/download/R3/descratch-r3.7z",
                      "29937c09b2a0a44c0ab6856be013fdeda33a5ddd7c159e36171466f61e197a9d",
                      "x64/DeScratch.dll",
                      "ba61b2a411f2ce1bbbc035ee7a71879527edb78dfc1731c94440ced0219bd84f"),
}

KEEP_COMMIT = "f382730e329d5924fcaf5344b392a6036ba59a4d"
RIFE_COMMIT = "17d8c7a1005b37f4c97bfee04e316aaec7fdc536"
RIFE_MODEL_GDRIVE = "1ZKjcbmt1hypiFprJPIKW0Tt0lr_2i7bg"   # Practical-RIFE model 4.25 (train_log.zip)
KEEP_REL = "https://github.com/jnjaby/KEEP/releases/download/v1.0.0/"

# runner -> list of (url or None, path under the runner folder, sha256)
WEIGHTS = {
    "upscale": [("https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth",
                 "weights/RealESRGAN_x4plus.pth",
                 "4fa0d38905f75ac06eb49a7951b426670021be3018265fd191d2125df9d682f1")],
    "keep": [(KEEP_REL + "KEEP-b76feb75.pth", "repo/weights/KEEP/KEEP-b76feb75.pth",
              "b76feb75f3ed782f4e91eda85c03018241827bba8693532dc10351bab5052c1a"),
             (KEEP_REL + "detection_Resnet50_Final.pth", "repo/weights/facelib/detection_Resnet50_Final.pth",
              "6d1de9c2944f2ccddca5f5e010ea5ae64a39845a86311af6fdf30841b0a5a16d"),
             (KEEP_REL + "parsing_parsenet.pth", "repo/weights/facelib/parsing_parsenet.pth",
              "3d558d8d0e42c20224f13cf5a29c79eba2d59913419f945545d8cf7b72920de2")],
    "rife": [(None, "repo/train_log/flownet.pkl",
              "6615790efd627772917205db291f51cd392528a157ecbb2ecaeec3bff8eb6de2")],
}


class SetupError(Exception):
    pass


def say(msg: str) -> None:
    print(msg, flush=True)


def run(cmd: list[str], cwd: Path | None = None) -> None:
    say("  $ " + " ".join(str(c) for c in cmd))
    if subprocess.run([str(c) for c in cmd], cwd=cwd).returncode != 0:
        raise SetupError(f"command failed: {' '.join(str(c) for c in cmd)}")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def download(url: str, dest: Path, digest: str) -> None:
    if dest.exists() and sha256(dest) == digest:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    say(f"  downloading {url}")
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(url) as r, tmp.open("wb") as f:
        shutil.copyfileobj(r, f, length=1 << 20)
    got = sha256(tmp)
    if got != digest:
        tmp.unlink()
        raise SetupError(f"{dest.name}: checksum mismatch (got {got[:12]}..., expected {digest[:12]}...). "
                         "The download changed upstream; do not use it. Report it with improve-this-guide.")
    tmp.replace(dest)


def runner_python(name: str) -> Path:
    return RUNNERS / name / "env" / "Scripts" / "python.exe"


# ---------- checks (also used by scripts/doctor.py) ----------

def avisynth_installed() -> bool:
    return (Path(r"C:\Windows\System32\AviSynth.dll")).exists()


def plugins_ok() -> list[str]:
    """Names of plugin DLLs that are missing or wrong."""
    folder = RUNNERS / "avisynth" / "plugins"
    return [n for n, (_, _, _, d) in PLUGINS.items() if not (folder / n).exists() or sha256(folder / n) != d]


def weights_ok(name: str) -> list[str]:
    """Weight files of one runner that are missing or wrong."""
    return [rel for _, rel, d in WEIGHTS.get(name, [])
            if not (RUNNERS / name / rel).exists() or sha256(RUNNERS / name / rel) != d]


def cuda_ok(name: str) -> str | None:
    """None if the runner's env has a CUDA torch that sees the GPU, else the reason."""
    py = runner_python(name)
    if not py.exists():
        return "env not created"
    r = subprocess.run([str(py), "-c", "import torch; assert torch.cuda.is_available(); "
                        "print(torch.__version__, torch.cuda.get_device_name(0))"], capture_output=True, text=True)
    return None if r.returncode == 0 else (r.stderr.strip().splitlines() or ["torch check failed"])[-1]


# ---------- installers ----------

def make_env(name: str) -> None:
    py = runner_python(name)
    if not py.exists():
        run(["py", "-3.12", "-m", "venv", str(py.parent.parent)])
    run([py, "-m", "pip", "install", "-q", "--upgrade", "pip"])
    run([py, "-m", "pip", "install", "-q", *TORCH])
    run([py, "-m", "pip", "install", "-q", "-r", RUNNERS / name / "requirements.txt"])


def setup_avisynth() -> None:
    say("\n== AviSynth+ (dust and denoise)")
    if not avisynth_installed():
        say("  Windows will ask for permission (a 'Yes' click) to install AviSynth+.")
        run(AVISYNTH_WINGET)
    import py7zr  # in the main env (requirements.txt)

    folder = RUNNERS / "avisynth" / "plugins"
    dl = RUNNERS / "avisynth" / "_dl"
    folder.mkdir(exist_ok=True)
    for name in plugins_ok():
        url, adigest, inner, ddigest = PLUGINS[name]
        archive = dl / url.rsplit("/", 1)[1]
        download(url, archive, adigest)
        out = dl / archive.stem
        with py7zr.SevenZipFile(archive) as z:
            z.extractall(out)
        src = out / inner
        if sha256(src) != ddigest:
            raise SetupError(f"{name}: the DLL inside {archive.name} is not the tested one")
        shutil.copy2(src, folder / name)
        say(f"  {name} installed")


def setup_upscale() -> None:
    say("\n== Real-ESRGAN upscale runner")
    make_env("upscale")
    deg = RUNNERS / "upscale" / "env" / "Lib" / "site-packages" / "basicsr" / "data" / "degradations.py"
    text = deg.read_text(encoding="utf-8")
    old = "from torchvision.transforms.functional_tensor import rgb_to_grayscale"
    if old in text:  # basicsr 1.4.2 imports an API torchvision removed in 0.17
        deg.write_text(text.replace(old, "from torchvision.transforms.functional import rgb_to_grayscale"),
                       encoding="utf-8")
        say("  patched basicsr for torchvision 0.21")
    for url, rel, digest in WEIGHTS["upscale"]:
        download(url, RUNNERS / "upscale" / rel, digest)


def setup_keep() -> None:
    say("\n== KEEP face restoration runner")
    repo = RUNNERS / "keep" / "repo"
    if not repo.exists():
        run(["git", "clone", "--recursive", "https://github.com/jnjaby/KEEP.git", repo])
    run(["git", "-C", repo, "checkout", "-q", KEEP_COMMIT])
    run(["git", "-C", repo, "submodule", "update", "--init", "--recursive"])
    patch = RUNNERS / "keep" / "patches" / "keep_8mm_faces.patch"
    already = subprocess.run(["git", "-C", str(repo), "apply", "--reverse", "--check", str(patch)],
                             capture_output=True).returncode == 0
    if not already:
        run(["git", "-C", repo, "apply", patch])
        say("  applied the 8mm face-detection patch")
    make_env("keep")
    run([runner_python("keep"), "setup.py", "develop"], cwd=repo)
    for url, rel, digest in WEIGHTS["keep"]:
        download(url, RUNNERS / "keep" / rel, digest)


def setup_rife() -> None:
    say("\n== RIFE frame interpolation runner")
    repo = RUNNERS / "rife" / "repo"
    if not repo.exists():
        run(["git", "clone", "https://github.com/hzwer/Practical-RIFE.git", repo])
    run(["git", "-C", repo, "checkout", "-q", RIFE_COMMIT])
    make_env("rife")
    if weights_ok("rife"):
        dl = RUNNERS / "rife" / "_dl"
        dl.mkdir(exist_ok=True)
        zpath = dl / "rife_4.25.zip"
        run([runner_python("rife"), "-m", "gdown", RIFE_MODEL_GDRIVE, "-O", zpath])
        with zipfile.ZipFile(zpath) as z:
            z.extractall(dl / "unzipped")
        found = next((p.parent for p in (dl / "unzipped").rglob("flownet.pkl")), None)
        if found is None:
            raise SetupError("the RIFE model zip has no flownet.pkl")
        shutil.copytree(found, repo / "train_log", dirs_exist_ok=True)
    if weights_ok("rife"):
        raise SetupError("RIFE flownet.pkl is not the tested model 4.25")


PARTS = {"avisynth": setup_avisynth, "upscale": setup_upscale, "keep": setup_keep, "rife": setup_rife}


def report() -> int:
    bad = 0
    say(f"AviSynth+ installed: {'OK' if avisynth_installed() else 'MISSING'}")
    missing = plugins_ok()
    say(f"AviSynth plugins: {'OK' if not missing else 'MISSING ' + ', '.join(missing)}")
    bad += (not avisynth_installed()) + bool(missing)
    for name in ("upscale", "keep", "rife"):
        cuda = cuda_ok(name)
        w = weights_ok(name)
        say(f"{name}: env/GPU {'OK' if cuda is None else 'FAIL (' + cuda + ')'}; "
            f"weights {'OK' if not w else 'MISSING ' + ', '.join(w)}")
        bad += (cuda is not None) + bool(w)
    return 1 if bad else 0


def main(argv: list[str]) -> int:
    if "--check" in argv:
        return report()
    chosen = [a for a in argv if not a.startswith("-")] or list(PARTS)
    unknown = [c for c in chosen if c not in PARTS]
    if unknown:
        say(f"unknown part(s): {unknown}; choose from {list(PARTS)}")
        return 2
    for tool in ("git", "py"):
        if not shutil.which(tool):
            say(f"FAIL: `{tool}` not found. Run the setup-restoration-pc skill's prerequisites first.")
            return 1
    try:
        for c in chosen:
            PARTS[c]()
    except SetupError as e:
        say(f"\nFAIL: {e}")
        return 1
    say("\nDone. Now checking:")
    return report()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""Build the B1 playtest build for Windows: a folder, a zip and an installer.

    python tools/build_b1.py [--godot PATH] [--iscc PATH] [--no-installer]

1. Downloads the official Windows embeddable Python and the official
   standalone Ollama into build-cache/ (once), checking their SHA-256 against
   the values pinned below, as published by python.org and the Ollama release.
2. Exports the Godot game with its "Windows Desktop" preset (needs the Godot
   export templates).
3. Assembles dist/NEBULA/: NEBULA.exe (the Godot engine), NEBULA.pck (the
   game's screens, kept apart so an update can replace it alone), app/ (the
   Python game), runtime/python, runtime/ollama, licenses/, HOW-TO-PLAY.txt
   and version.json (the version, the runtimes and a SHA-256 for every file).
4. Writes dist/NEBULA-<version>-windows.zip, and dist/NEBULA-Setup.exe with Inno
   Setup when it is installed.

The AI model is not included: the game downloads it on first launch into
%LOCALAPPDATA%\\NEBULA\\models. Nothing here is committed (build-cache/ and
dist/ are git-ignored), and the personal save in saves/ is never read.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from urllib.request import urlopen

REPO = Path(__file__).resolve().parent.parent
CACHE = REPO / "build-cache"
DIST = REPO / "dist"
BUILD = DIST / "NEBULA"
sys.path.insert(0, str(REPO))
from game.version import VERSION  # noqa: E402  (the one place the version is set)

ZIP_NAME = f"NEBULA-{VERSION}-windows.zip"
SETUP_NAME = "NEBULA-Setup.exe"

PYTHON = {
    "version": "3.14.10",
    "url": "https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip",
    # From python.org's release file list (sha256_sum).
    "sha256": "90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159",
}
OLLAMA = {
    "version": "0.40.22",
    "url": "https://github.com/ollama/ollama/releases/download/v0.40.22/ollama-windows-amd64.zip",
    # From the release's sha256sum.txt.
    "sha256": "8c07d3b7cdc20d8d5a5e129b44f2001e1bd55a06623c448ddcfa91673103f0a8",
}

# The Python game a build runs: everything server.py needs, nothing else.
APP_FILES = ("server.py", "main.py")
APP_FOLDERS = ("game", "config")
FEEDBACK_PLACEHOLDER = "[PUT YOUR GOOGLE FORM LINK / WHATSAPP / DISCORD HERE]"

DEFAULT_GODOT = Path.home() / "Downloads" / "Godot_v4.8-stable_win64.exe" / "Godot_v4.8-stable_win64_console.exe"
DEFAULT_ISCC = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe"


def say(text: str) -> None:
    print(text, flush=True)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def download(item: dict, name: str) -> Path:
    """The verified download, from build-cache/downloads/ when it is already there."""
    folder = CACHE / "downloads"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / Path(item["url"]).name
    if not target.exists():
        say(f"Downloading {name} {item['version']}...")
        partial = target.with_suffix(target.suffix + ".part")
        with urlopen(item["url"], timeout=60) as response, partial.open("wb") as out:
            total = int(response.headers.get("Content-Length", 0))
            done, shown = 0, 0.0
            for block in iter(lambda: response.read(1 << 20), b""):
                out.write(block)
                done += len(block)
                if total and time.monotonic() - shown > 5:
                    shown = time.monotonic()
                    say(f"  {done / 1e6:.0f} of {total / 1e6:.0f} MB")
        partial.replace(target)
    actual = sha256(target)
    if actual != item["sha256"]:
        raise SystemExit(f"{target.name}: SHA-256 {actual} does not match the published {item['sha256']}. "
                         "Delete it and build again.")
    say(f"{name} {item['version']}: checksum OK")
    return target


def unpack(archive: Path, into: Path) -> None:
    if into.exists():
        shutil.rmtree(into)
    into.mkdir(parents=True)
    with zipfile.ZipFile(archive) as bundle:
        for member in bundle.namelist():
            resolved = (into / member).resolve()
            if into.resolve() not in resolved.parents and resolved != into.resolve():
                raise SystemExit(f"{archive.name}: unsafe path {member}")
        bundle.extractall(into)


def export_game(godot: Path) -> None:
    if not godot.is_file():
        raise SystemExit(f"Godot was not found at {godot}. Pass --godot PATH (the console build).")
    templates = Path(os.environ.get("APPDATA", "")) / "Godot" / "export_templates"
    if not any(templates.glob("*/windows_release_x86_64.exe")):
        raise SystemExit(f"The Godot export templates are not installed (looked in {templates}). "
                         "Install them from the Godot editor: Editor > Manage Export Templates.")
    say("Exporting the Godot game...")
    target = BUILD / "NEBULA.exe"
    result = subprocess.run(
        [str(godot), "--headless", "--path", str(REPO / "godot"), "--export-release", "Windows Desktop", str(target)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    output = result.stdout + result.stderr
    problems = [line for line in output.splitlines() if "ERROR" in line]
    if result.returncode != 0 or problems or not target.is_file():
        raise SystemExit("The Godot export failed:\n" + output)
    if not target.with_suffix(".pck").is_file():
        raise SystemExit("The Godot export wrote no NEBULA.pck: the preset must not embed the pack.")


def godot_licenses(godot: Path) -> str:
    result = subprocess.run(
        [str(godot), "--headless", "--path", str(REPO / "godot"), "--script",
         str(REPO / "tools" / "godot_licenses.gd")],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    text = result.stdout
    if "GODOT-LICENSES-BEGIN" not in text or "GODOT-LICENSES-END" not in text:
        raise SystemExit("Could not read the Godot licenses:\n" + text + result.stderr)
    return text.split("GODOT-LICENSES-BEGIN", 1)[1].split("GODOT-LICENSES-END", 1)[0].strip() + "\n"


def copy_app(target: Path) -> None:
    target.mkdir(parents=True)
    for name in APP_FILES:
        shutil.copy2(REPO / name, target / name)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo")
    for name in APP_FOLDERS:
        shutil.copytree(REPO / name, target / name, ignore=ignore)


def set_up_python(target: Path) -> None:
    """The embeddable Python, told where the game is (its ._pth file lists every import path)."""
    pth_files = list(target.glob("python*._pth"))
    if len(pth_files) != 1:
        raise SystemExit(f"Expected one ._pth file in the embeddable Python, found {pth_files}")
    lines = pth_files[0].read_text(encoding="utf-8").splitlines()
    if "..\\..\\app" not in lines:
        lines.insert(lines.index(".") + 1 if "." in lines else 0, "..\\..\\app")
    pth_files[0].write_text("\n".join(lines) + "\n", encoding="utf-8")


def how_to_play() -> str:
    text = (REPO / "tools" / "HOW-TO-PLAY.txt").read_text(encoding="utf-8")
    return text.replace("{version}", VERSION).replace("{zip}", ZIP_NAME)


def assemble(godot: Path) -> None:
    python_zip = download(PYTHON, "Python (embeddable)")
    ollama_zip = download(OLLAMA, "Ollama (standalone)")
    if DIST.exists():
        shutil.rmtree(DIST)
    BUILD.mkdir(parents=True)
    export_game(godot)
    say("Assembling dist/NEBULA...")
    copy_app(BUILD / "app")
    unpack(python_zip, BUILD / "runtime" / "python")
    set_up_python(BUILD / "runtime" / "python")
    unpack(ollama_zip, BUILD / "runtime" / "ollama")
    if not (BUILD / "runtime" / "ollama" / "ollama.exe").is_file():
        raise SystemExit("ollama.exe is not at the top of the Ollama zip.")
    licenses = BUILD / "licenses"
    licenses.mkdir()
    for name in ("LLAMA-3.2-LICENSE.txt", "NOTICE.txt", "OLLAMA-LICENSE.txt"):
        shutil.copy2(REPO / "licenses" / name, licenses / name)
    shutil.copy2(BUILD / "runtime" / "python" / "LICENSE.txt", licenses / "PYTHON-LICENSE.txt")
    (licenses / "GODOT-LICENSE.txt").write_text(godot_licenses(godot), encoding="utf-8")
    (BUILD / "HOW-TO-PLAY.txt").write_text(how_to_play().replace("\n", "\r\n"), encoding="utf-8", newline="")
    check_build(BUILD)
    write_manifest(BUILD)


def check_build(build: Path) -> None:
    """The bundled Python runs the game's code, from the build alone, writing nothing into it."""
    result = subprocess.run(
        [str(build / "runtime" / "python" / "python.exe"), "-B", "-c",
         "import server, game.ai.runtime, sys; print(sys.version.split()[0])"],
        capture_output=True, text=True, cwd=str(build))
    if result.returncode != 0 or result.stdout.strip() != PYTHON["version"]:
        raise SystemExit("The bundled Python cannot run the game:\n" + result.stdout + result.stderr)
    say(f"Bundled Python {result.stdout.strip()} runs the game")
    caches = written_caches(build)
    if caches:
        raise SystemExit("Python caches were written into the build: " + ", ".join(map(str, caches[:5])))


MANIFEST = "version.json"


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def manifest_of(build: Path) -> dict:
    """What a build is: its version, its runtimes, and every file with its SHA-256."""
    files = {}
    for path in sorted(build.rglob("*")):
        relative = path.relative_to(build).as_posix()
        if path.is_file() and relative != MANIFEST:
            files[relative] = {"sha256": sha256_of(path), "size": path.stat().st_size}
    return {"version": VERSION, "python": PYTHON["version"], "ollama": OLLAMA["version"], "files": files}


def write_manifest(build: Path) -> dict:
    """version.json in the build: what an update compares against."""
    manifest = manifest_of(build)
    (build / MANIFEST).write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest


def archive_release(files: list[Path]) -> Path:
    """Keep this release's manifest, zip and installer for building later updates against."""
    folder = CACHE / "releases" / VERSION
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy2(BUILD / MANIFEST, folder / "manifest.json")
    for path in files:
        shutil.copy2(path, folder / path.name)
    return folder


def written_caches(build: Path) -> list[Path]:
    """Files no build may ship: they belong to one PC, and the uninstaller would not know them."""
    return sorted(p for p in build.rglob("*") if p.name == "__pycache__" or p.suffix in (".pyc", ".pyo"))


def make_zip() -> Path:
    archive = DIST / ZIP_NAME
    say(f"Writing dist/{ZIP_NAME}...")
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as bundle:
        for path in sorted(BUILD.rglob("*")):
            if path.is_file():
                bundle.write(path, Path("NEBULA") / path.relative_to(BUILD))
    return archive


def installer_licenses() -> Path:
    """Every shipped license in one text, for the installer's licenses page."""
    order = ("NOTICE.txt", "LLAMA-3.2-LICENSE.txt", "OLLAMA-LICENSE.txt", "PYTHON-LICENSE.txt", "GODOT-LICENSE.txt")
    parts = ["NEBULA: Lumen ships with the software below, each under its own license. "
             "The same files are in the licenses folder of the game.\n"]
    for name in order:
        text = (BUILD / "licenses" / name).read_text(encoding="utf-8", errors="replace")
        parts.append(f"===== {name} =====\n\n{text.strip()}\n")
    target = DIST / "installer-licenses.txt"
    target.write_text("\n".join(parts).replace("\n", "\r\n"), encoding="utf-8-sig", newline="")
    return target


def make_installer(iscc: Path) -> Path | None:
    script = REPO / "installer" / "nebula.iss"
    if not script.is_file():
        say("No installer/nebula.iss: skipping the installer.")
        return None
    if not iscc.is_file():
        say(f"Inno Setup was not found at {iscc}: skipping the installer. Pass --iscc PATH.")
        return None
    installer_licenses()
    say(f"Writing dist/{SETUP_NAME}...")
    result = subprocess.run(
        [str(iscc), "/Q", f"/DAppVersion={VERSION}", f"/DBuildDir={BUILD}", f"/DOutputDir={DIST}", str(script)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise SystemExit("Inno Setup failed:\n" + result.stdout + result.stderr)
    return DIST / SETUP_NAME


def folder_size(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="Build the NEBULA B1 playtest build for Windows.")
    parser.add_argument("--godot", type=Path, default=Path(os.environ.get("NEBULA_GODOT", DEFAULT_GODOT)),
                        help="the Godot 4.8 console executable")
    parser.add_argument("--iscc", type=Path, default=DEFAULT_ISCC, help="Inno Setup's ISCC.exe")
    parser.add_argument("--no-installer", action="store_true", help="only the folder and the zip")
    args = parser.parse_args(argv)
    if sys.platform != "win32":
        raise SystemExit("The B1 build is for Windows: run this on Windows.")
    started = time.monotonic()
    assemble(args.godot)
    archive = make_zip()
    setup = None if args.no_installer else make_installer(args.iscc)
    kept = archive_release([path for path in (archive, setup) if path])
    say("")
    say(f"Build folder: {BUILD} ({folder_size(BUILD) / 1e9:.2f} GB)")
    say(f"Zip:          {archive} ({archive.stat().st_size / 1e9:.2f} GB)")
    if setup:
        say(f"Installer:    {setup} ({setup.stat().st_size / 1e9:.2f} GB)")
    say(f"Release kept: {kept}")
    if FEEDBACK_PLACEHOLDER in how_to_play():
        say("NOTE: HOW-TO-PLAY.txt still has the feedback placeholder: fill in tools/HOW-TO-PLAY.txt.")
    say(f"Done in {(time.monotonic() - started) / 60:.1f} minutes.")


if __name__ == "__main__":
    main()

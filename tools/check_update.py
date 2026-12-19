"""End-to-end check of an update on this PC: install the old release, play, update, play on.

    python tools/check_update.py --from 0.1.0-b1

Uses the archived releases in build-cache/releases/: the old release's full
installer, and the update to the current version (made by build_update.py).
Steps:

1. back up %APPDATA%\\NEBULA (saves, settings, notebook);
2. install the old release silently and play a little through its server;
3. run the update silently: the install must then match the new release's
   manifest file for file, with one uninstall entry at the new version;
4. start the updated game: the title shows the new version, Continue loads
   the save from step 2, play goes on, and no AI model is downloaded;
5. uninstall silently: the game is gone, the saves stay;
6. put the PC back: reinstall what was installed before (the old release),
   and restore the backed-up files exactly.

The game is started and closed by this script only. Nothing it does reaches
the internet except what the game itself does (its update check).
"""

import argparse
import hashlib
import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import winreg
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from game.version import VERSION  # noqa: E402

RELEASES = REPO / "build-cache" / "releases"
APP_ID = "{6F1C2B3A-8E4D-4C1B-9A57-3D2E9B0C4A11}"
UNINSTALL_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}_is1"
KEPT = ("saves", "settings.cfg", "notebook.cfg")
SILENT = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def installed() -> dict | None:
    """The uninstall entry's version and folder, or None."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
            return {"version": winreg.QueryValueEx(key, "DisplayVersion")[0],
                    "dir": Path(winreg.QueryValueEx(key, "InstallLocation")[0])}
    except OSError:
        return None


def mismatches(install: Path, manifest: dict) -> list[str]:
    """Files that differ from the manifest, are missing, or shouldn't be there."""
    files = manifest["files"]
    wrong = [p for p, f in files.items()
             if not (install / p).is_file() or sha256(install / p) != f["sha256"]]
    for path in install.rglob("*"):
        name = path.relative_to(install).as_posix()
        if path.is_file() and name not in files and name != "version.json" and not name.startswith("unins"):
            wrong.append(name)
    return wrong


def run(command: list, what: str) -> None:
    print(f"- {what}")
    code = subprocess.run([str(c) for c in command]).returncode
    if code != 0:
        raise SystemExit(f"{what} failed (exit {code}).")


def _processes() -> list[dict]:
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId | ConvertTo-Json"],
                         capture_output=True, text=True).stdout
    return json.loads(out)


def descendants(pid: int) -> list[int]:
    rows, found, frontier = _processes(), [], [pid]
    while frontier:
        parent = frontier.pop()
        for row in rows:
            if row["ParentProcessId"] == parent and row["ProcessId"] not in found:
                found.append(row["ProcessId"])
                frontier.append(row["ProcessId"])
    return found


def listening_ports(pids: list[int]) -> list[int]:
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True).stdout
    ports = []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 5 and parts[3] == "LISTENING" and parts[1].startswith("127.0.0.1:") \
                and parts[4].isdigit() and int(parts[4]) in pids:
            ports.append(int(parts[1].rsplit(":", 1)[1]))
    return ports


def call(port: int, method: str, path: str, body=None) -> dict:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=300)
    data = json.dumps(body).encode("utf-8") if body is not None else None
    connection.request(method, path, body=data, headers={"Content-Type": "application/json"} if data else {})
    reply = connection.getresponse()
    payload = json.loads(reply.read().decode("utf-8"))
    if reply.status != 200:
        raise SystemExit(f"{method} {path} was refused: {payload}")
    return payload


def play(install: Path, steps) -> dict:
    """Start the installed game, run steps(port) against its server, close it."""
    game = subprocess.Popen([str(install / "NEBULA.exe")])
    try:
        port, started = None, time.time()
        while port is None and time.time() - started < 300:
            time.sleep(2)
            for candidate in listening_ports(descendants(game.pid)):
                try:
                    if call(candidate, "GET", "/hello").get("server") == "NEBULA":
                        port = candidate
                except (OSError, SystemExit, ValueError):
                    pass
        if port is None:
            raise SystemExit("The game's server never answered.")
        return steps(port)
    finally:
        children = descendants(game.pid)
        subprocess.run(["taskkill", "/PID", str(game.pid)], capture_output=True)
        try:
            game.wait(20)
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(game.pid)], capture_output=True)
            game.wait(10)
        time.sleep(3)
        for pid in children:
            if f" {pid} " in subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True).stdout:
                subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)


def wait_until_gone(path: Path, seconds: float = 60) -> bool:
    end = time.time() + seconds
    while path.exists() and time.time() < end:
        time.sleep(1)
    return not path.exists()


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--from", dest="old", required=True, help="the release players have, e.g. 0.1.0-b1")
    args = parser.parse_args(argv)
    old_setup = RELEASES / args.old / "NEBULA-Setup.exe"
    update = RELEASES / VERSION / f"NEBULA-Update-{args.old}-to-{VERSION}.exe"
    manifest = json.loads((RELEASES / VERSION / "manifest.json").read_text(encoding="utf-8"))
    for needed in (old_setup, update):
        if not needed.is_file():
            raise SystemExit(f"Missing {needed}. Build and archive the releases first.")
    if manifest["version"] != VERSION:
        raise SystemExit(f"The archived manifest is {manifest['version']}, not {VERSION}.")
    before = installed()
    if before is not None and before["version"] != args.old:
        raise SystemExit(f"NEBULA {before['version']} is installed; this check puts {args.old} back afterwards, "
                         "so it only runs when nothing or that release is installed.")
    data = Path(os.environ["APPDATA"]) / "NEBULA"
    models = Path(os.environ["LOCALAPPDATA"]) / "NEBULA"
    models_before = models.exists()
    backup = Path(tempfile.mkdtemp(prefix="nebula-check-"))
    digests = {}
    for name in KEPT:
        source = data / name
        if source.is_dir():
            shutil.copytree(source, backup / name)
        elif source.is_file():
            shutil.copy2(source, backup / name)
    for path in backup.rglob("*"):
        if path.is_file():
            digests[path.relative_to(backup).as_posix()] = sha256(path)
    print(f"Backed up {len(digests)} files from {data} to {backup}")
    failures = []

    def check(ok: bool, what: str) -> None:
        print(f"  {'ok  ' if ok else 'FAIL'} {what}")
        if not ok:
            failures.append(what)

    try:
        run([old_setup, *SILENT], f"install {args.old}")
        entry = installed()
        check(entry is not None and entry["version"] == args.old, f"{args.old} is installed")
        install = entry["dir"]

        def play_old(port: int) -> dict:
            title = call(port, "GET", "/title")
            if title["save_exists"]:
                call(port, "POST", "/continue", {})
            else:
                call(port, "GET", "/intro")
            call(port, "POST", "/say", {"text": "look around"})
            return call(port, "GET", "/title")
        played = play(install, play_old)
        save = data / "saves" / "game_state.json"
        check(save.is_file(), f"{args.old} saved a game")
        save_digest = sha256(save)

        run([update, *SILENT], f"update to {VERSION}")
        entry = installed()
        check(entry is not None and entry["version"] == VERSION, f"the uninstall entry says {VERSION}")
        wrong = mismatches(install, manifest)
        check(wrong == [], f"the install matches the {VERSION} manifest" + (f" (not: {wrong[:5]})" if wrong else ""))
        check(sha256(save) == save_digest, "the update left the save alone")
        files_before = {p: p.stat().st_mtime_ns for p in install.rglob("*") if p.is_file()}

        def play_new(port: int) -> dict:
            title = call(port, "GET", "/title")
            resumed = call(port, "POST", "/continue", {})
            moved = call(port, "POST", "/say", {"text": "look around"})
            return {"title": title, "resumed": resumed, "moved": moved}
        seen = play(install, play_new)
        check(seen["title"].get("version") == VERSION, f"the title shows {VERSION}")
        check(seen["title"]["save_exists"], "the title offers Continue")
        check(seen["resumed"]["state"]["location"]["id"] == played["state"]["location"]["id"],
              "Continue loads the game where it was left")
        check(seen["title"]["ai"], "the local AI is ready")
        check(models.exists() == models_before, "no AI model was downloaded")
        files_after = {p: p.stat().st_mtime_ns for p in install.rglob("*") if p.is_file()}
        check(files_after == files_before, "nothing was written into the install folder")

        run([install / "unins000.exe", *SILENT], "uninstall")
        check(wait_until_gone(install / "NEBULA.exe"), "the game is removed")
        check(installed() is None, "the uninstall entry is removed")
        check(save.is_file(), "the saves are kept")
    finally:
        print("Putting this PC back as it was:")
        if installed() is not None and installed()["version"] != args.old:
            uninstaller = installed()["dir"] / "unins000.exe"
            run([uninstaller, *SILENT], "uninstall the test install")
            wait_until_gone(uninstaller)
        if before is not None and installed() is None:
            run([old_setup, *SILENT], f"reinstall {args.old}")
        for name in KEPT:
            target = data / name
            if target.is_dir():
                shutil.rmtree(target)
            elif target.is_file():
                target.unlink()
            if (backup / name).is_dir():
                shutil.copytree(backup / name, target)
            elif (backup / name).is_file():
                shutil.copy2(backup / name, target)
        restored = all(sha256(data / p) == d for p, d in digests.items())
        print(f"  {'ok  ' if restored else 'FAIL'} your files are restored exactly")
        if restored:
            shutil.rmtree(backup)
        else:
            print(f"  The backup is kept at {backup}")
            failures.append("restore")
    if failures:
        raise SystemExit(f"{len(failures)} check(s) failed: {failures}")
    print("Update check passed.")


if __name__ == "__main__":
    main()

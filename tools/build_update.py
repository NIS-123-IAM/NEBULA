"""Build an update installer: only what changed since an earlier release.

    python tools/build_update.py --from 0.1.0-b1 [--iscc PATH]

Run tools/build_b1.py first: it builds dist/NEBULA with its version.json and
keeps every release's manifest in build-cache/releases/<version>/. This
compares that earlier manifest with the new build and writes
dist/NEBULA-Update-<from>-to-<to>.exe, holding the changed and new files and
removing the files the new version no longer has. Saves, settings and the AI
model live outside the game folder, so an update never touches them.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import build_b1  # noqa: E402  (shares the build's paths, version and Inno Setup location)

UPDATE_SCRIPT = REPO / "installer" / "nebula-update.iss"


def load_manifest(path: Path) -> dict:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(manifest.get("version"), str) or not isinstance(manifest.get("files"), dict):
        raise SystemExit(f"{path} is not a build manifest.")
    return manifest


def changes(old: dict, new: dict) -> tuple[list[str], list[str]]:
    """Files to ship (new or changed) and files to remove, as paths inside the game folder."""
    ship = sorted(path for path, entry in new["files"].items()
                  if old["files"].get(path, {}).get("sha256") != entry["sha256"])
    remove = sorted(path for path in old["files"] if path not in new["files"])
    return ship, remove


def update_files(old: dict, new: dict) -> tuple[list[str], list[str]]:
    """What the update installs and removes: the changes, plus version.json, which always
    describes what is installed now."""
    ship, remove = changes(old, new)
    return [*ship, build_b1.MANIFEST], remove


def _inno_path(path: str) -> str:
    if '"' in path or ".." in path.split("/"):
        raise SystemExit(f"Refusing an unsafe path in the manifest: {path}")
    return path.replace("/", "\\")


def files_list(ship: list[str]) -> str:
    """[Files] entries: each file from the build into the same place in the game folder."""
    lines = []
    for path in ship:
        windows = _inno_path(path)
        folder = windows.rsplit("\\", 1)[0] if "\\" in windows else ""
        destination = "{app}" + ("\\" + folder if folder else "")
        lines.append(f'Source: "{{#BuildDir}}\\{windows}"; DestDir: "{destination}"; Flags: ignoreversion')
    return "\n".join(lines) + "\n"


def delete_list(remove: list[str]) -> str:
    """[InstallDelete] entries: files the new version no longer has."""
    return "".join(f'Type: files; Name: "{{app}}\\{_inno_path(path)}"\n' for path in remove)


def write_lists(folder: Path, ship: list[str], remove: list[str]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "update-files.iss").write_text(files_list(ship), encoding="utf-8")
    (folder / "update-delete.iss").write_text(delete_list(remove), encoding="utf-8")


def update_name(old_version: str, new_version: str) -> str:
    return f"NEBULA-Update-{old_version}-to-{new_version}.exe"


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="Build a NEBULA update installer from an earlier release.")
    parser.add_argument("--from", dest="old", required=True, help="the installed version this update is for")
    parser.add_argument("--iscc", type=Path, default=build_b1.DEFAULT_ISCC, help="Inno Setup's ISCC.exe")
    args = parser.parse_args(argv)
    old_manifest = build_b1.CACHE / "releases" / args.old / "manifest.json"
    if not old_manifest.is_file():
        raise SystemExit(f"No manifest for {args.old} at {old_manifest}: that release was not archived.")
    new_manifest = build_b1.BUILD / build_b1.MANIFEST
    if not new_manifest.is_file():
        raise SystemExit("No dist/NEBULA/version.json: run tools/build_b1.py first.")
    old, new = load_manifest(old_manifest), load_manifest(new_manifest)
    if new["version"] != build_b1.VERSION:
        raise SystemExit(f"dist/NEBULA is {new['version']}, not {build_b1.VERSION}: rebuild it first.")
    if old["version"] == new["version"]:
        raise SystemExit(f"The build is already {old['version']}: an update needs a newer version.")
    ship, remove = update_files(old, new)
    if not args.iscc.is_file():
        raise SystemExit(f"Inno Setup was not found at {args.iscc}. Pass --iscc PATH.")
    lists = build_b1.DIST / "update-lists"
    write_lists(lists, ship, remove)
    size = sum(new["files"].get(path, {"size": 0})["size"] for path in ship)
    build_b1.say(f"Update {old['version']} -> {new['version']}: {len(ship)} files to ship "
                 f"({size / 1e6:.1f} MB before compression), {len(remove)} to remove.")
    for runtime in ("python", "ollama"):
        if old.get(runtime) != new.get(runtime):
            build_b1.say(f"  {runtime} changes: {old.get(runtime)} -> {new.get(runtime)}")
    result = subprocess.run(
        [str(args.iscc), "/Q", f"/DFromVersion={old['version']}", f"/DAppVersion={new['version']}",
         f"/DBuildDir={build_b1.BUILD}", f"/DOutputDir={build_b1.DIST}", f"/DListDir={lists}",
         str(UPDATE_SCRIPT)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise SystemExit("Inno Setup failed:\n" + result.stdout + result.stderr)
    target = build_b1.DIST / update_name(old["version"], new["version"])
    build_b1.say(f"Update installer: {target} ({target.stat().st_size / 1e6:.1f} MB)")
    kept = build_b1.CACHE / "releases" / new["version"]
    kept.mkdir(parents=True, exist_ok=True)
    (kept / target.name).write_bytes(target.read_bytes())
    build_b1.say(f"Kept in {kept}")


if __name__ == "__main__":
    main()

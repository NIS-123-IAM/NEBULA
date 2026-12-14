"""U1 Part C: building an update from two release manifests (tools/build_update.py)."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import build_update  # noqa: E402


def manifest(version: str, **files: str) -> dict:
    return {"version": version, "python": "3.14.10", "ollama": "0.40.22",
            "files": {path.replace("__", "/"): {"sha256": digest * 64, "size": 10} for path, digest in files.items()}}


class ChangesTests(unittest.TestCase):
    def test_only_new_and_changed_files_ship_and_gone_files_are_removed(self) -> None:
        old = manifest("0.1.0-b1", NEBULA_exe="a", app__server_py="b", app__game__old_py="c", licenses__x_txt="d")
        new = manifest("0.2.0-b2", NEBULA_exe="e", NEBULA_pck="f", app__server_py="b", licenses__x_txt="d")
        ship, remove = build_update.changes(old, new)
        self.assertEqual(ship, ["NEBULA_exe", "NEBULA_pck"])
        self.assertEqual(remove, ["app/game/old_py"])

    def test_the_update_always_carries_version_json(self) -> None:
        same = manifest("0.1.0-b1", NEBULA_exe="a")
        ship, remove = build_update.update_files(same, dict(same, version="0.2.0-b2"))
        self.assertEqual((ship, remove), (["version.json"], []))

    def test_the_runtimes_ship_only_when_they_change(self) -> None:
        old = manifest("0.1.0-b1", runtime__ollama__ollama_exe="a", runtime__python__python_exe="b", app__x_py="c")
        new = manifest("0.2.0-b2", runtime__ollama__ollama_exe="a", runtime__python__python_exe="b", app__x_py="d")
        ship, remove = build_update.changes(old, new)
        self.assertEqual(ship, ["app/x_py"])
        self.assertEqual(remove, [])


class ListTests(unittest.TestCase):
    def test_files_go_to_the_same_place_in_the_game_folder(self) -> None:
        text = build_update.files_list(["NEBULA.pck", "app/game/bridge.py"])
        self.assertEqual(text.splitlines(), [
            'Source: "{#BuildDir}\\NEBULA.pck"; DestDir: "{app}"; Flags: ignoreversion',
            'Source: "{#BuildDir}\\app\\game\\bridge.py"; DestDir: "{app}\\app\\game"; Flags: ignoreversion',
        ])

    def test_removed_files_are_deleted_one_by_one(self) -> None:
        self.assertEqual(build_update.delete_list(["app/game/old.py"]), 'Type: files; Name: "{app}\\app\\game\\old.py"\n')
        self.assertEqual(build_update.delete_list([]), "")

    def test_unsafe_paths_are_refused(self) -> None:
        for path in ("../outside.txt", 'app/"quoted".py', "app/../../x"):
            with self.subTest(path=path), self.assertRaises(SystemExit):
                build_update.files_list([path])

    def test_the_lists_are_written_for_inno_setup(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            build_update.write_lists(Path(folder), ["NEBULA.pck"], ["old.txt"])
            self.assertIn("NEBULA.pck", (Path(folder) / "update-files.iss").read_text(encoding="utf-8"))
            self.assertIn("old.txt", (Path(folder) / "update-delete.iss").read_text(encoding="utf-8"))

    def test_the_update_is_named_by_both_versions(self) -> None:
        self.assertEqual(build_update.update_name("0.1.0-b1", "0.2.0-b2"), "NEBULA-Update-0.1.0-b1-to-0.2.0-b2.exe")


class RefusalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cache = self.root / "cache"
        self.build = self.root / "dist" / "NEBULA"
        self.build.mkdir(parents=True)

    def run_main(self, *args: str) -> str:
        with patch.object(build_update.build_b1, "CACHE", self.cache), \
                patch.object(build_update.build_b1, "BUILD", self.build), \
                patch.object(build_update.build_b1, "DIST", self.build.parent), \
                self.assertRaises(SystemExit) as caught:
            build_update.main(list(args))
        return str(caught.exception)

    def keep(self, data: dict) -> None:
        folder = self.cache / "releases" / data["version"]
        folder.mkdir(parents=True)
        (folder / "manifest.json").write_text(json.dumps(data), encoding="utf-8")

    def test_an_unarchived_release_is_refused(self) -> None:
        self.assertIn("not archived", self.run_main("--from", "0.0.9"))

    def test_a_missing_new_build_is_refused(self) -> None:
        self.keep(manifest("0.1.0-b1", a="a"))
        self.assertIn("run tools/build_b1.py first", self.run_main("--from", "0.1.0-b1"))

    def test_an_update_to_the_same_version_is_refused(self) -> None:
        version = build_update.build_b1.VERSION
        self.keep(manifest(version, a="a"))
        (self.build / "version.json").write_text(json.dumps(manifest(version, a="b")), encoding="utf-8")
        self.assertIn("needs a newer version", self.run_main("--from", version))

    def test_a_stale_build_is_refused(self) -> None:
        self.keep(manifest("0.1.0-b1", a="a"))
        (self.build / "version.json").write_text(json.dumps(manifest("0.0.1", a="b")), encoding="utf-8")
        self.assertIn("rebuild it first", self.run_main("--from", "0.1.0-b1"))


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(sys.platform == "win32", "the end-to-end check runs on Windows only")
class EndToEndCheckTests(unittest.TestCase):
    """U1 Part F: tools/check_update.py compares an install with a release manifest."""

    def setUp(self) -> None:
        import hashlib
        import check_update
        self.check_update = check_update
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.install = Path(self.temp.name)
        files = {"NEBULA.exe": b"exe", "app/server.py": b"server"}
        for name, data in files.items():
            (self.install / name).parent.mkdir(parents=True, exist_ok=True)
            (self.install / name).write_bytes(data)
        (self.install / "version.json").write_text("{}", encoding="utf-8")
        (self.install / "unins000.exe").write_bytes(b"uninstaller")
        self.manifest = {"files": {name: {"sha256": hashlib.sha256(data).hexdigest()} for name, data in files.items()}}

    def test_a_matching_install_passes(self) -> None:
        self.assertEqual(self.check_update.mismatches(self.install, self.manifest), [])

    def test_changed_missing_and_extra_files_are_named(self) -> None:
        (self.install / "app" / "server.py").write_bytes(b"changed")
        (self.install / "NEBULA.exe").unlink()
        (self.install / "app" / "leftover.py").write_bytes(b"old")
        self.assertEqual(sorted(self.check_update.mismatches(self.install, self.manifest)),
                         ["NEBULA.exe", "app/leftover.py", "app/server.py"])

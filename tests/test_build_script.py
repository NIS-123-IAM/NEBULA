"""The B1 build script's helpers (tools/build_b1.py), without downloading or exporting."""

import hashlib
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import build_b1  # noqa: E402


class BuildScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_the_app_folder_holds_the_python_game_and_nothing_personal(self) -> None:
        build_b1.copy_app(self.root / "app")
        names = {p.relative_to(self.root / "app").as_posix() for p in (self.root / "app").rglob("*")}
        for needed in ("server.py", "main.py", "game/bridge.py", "game/ai/runtime.py", "config/ai.json"):
            self.assertIn(needed, names)
        self.assertFalse([n for n in names if n.startswith(("saves", "tests", "godot"))], names)
        self.assertFalse([n for n in names if "__pycache__" in n or n.endswith(".pyc")])

    def test_the_embeddable_python_is_pointed_at_the_game(self) -> None:
        folder = self.root / "python"
        folder.mkdir()
        pth = folder / "python314._pth"
        pth.write_text("python314.zip\n.\n\n#import site\n", encoding="utf-8")
        build_b1.set_up_python(folder)
        build_b1.set_up_python(folder)  # twice changes nothing
        lines = pth.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[:3], ["python314.zip", ".", "..\\..\\app"])
        self.assertEqual(lines.count("..\\..\\app"), 1)
        self.assertIn("#import site", lines)

    def test_python_caches_in_a_build_are_found(self) -> None:
        (self.root / "app" / "game" / "__pycache__").mkdir(parents=True)
        (self.root / "app" / "game" / "__pycache__" / "x.cpython-314.pyc").write_bytes(b"")
        (self.root / "app" / "server.py").write_text("")
        found = build_b1.written_caches(self.root)
        self.assertEqual([p.name for p in found], ["__pycache__", "x.cpython-314.pyc"])
        self.assertEqual(build_b1.written_caches(self.root / "app" / "server.py"), [])

    def test_a_download_with_the_wrong_checksum_is_refused(self) -> None:
        cache = self.root / "cache"
        (cache / "downloads").mkdir(parents=True)
        (cache / "downloads" / "thing.zip").write_bytes(b"not what was published")
        item = {"version": "1", "url": "https://example.invalid/thing.zip", "sha256": "0" * 64}
        with patch.object(build_b1, "CACHE", cache), self.assertRaises(SystemExit) as caught:
            build_b1.download(item, "Thing")
        self.assertIn("does not match", str(caught.exception))
        good = dict(item, sha256=hashlib.sha256(b"not what was published").hexdigest())
        with patch.object(build_b1, "CACHE", cache), patch("builtins.print"):
            self.assertEqual(build_b1.download(good, "Thing").name, "thing.zip")

    def test_an_archive_cannot_write_outside_its_folder(self) -> None:
        archive = self.root / "bad.zip"
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr("../escaped.txt", "x")
        with self.assertRaises(SystemExit):
            build_b1.unpack(archive, self.root / "out")
        self.assertFalse((self.root / "escaped.txt").exists())

    def test_pinned_downloads_are_the_official_ones(self) -> None:
        self.assertTrue(build_b1.PYTHON["url"].startswith("https://www.python.org/ftp/python/"))
        self.assertIn("embed-amd64.zip", build_b1.PYTHON["url"])
        self.assertTrue(build_b1.OLLAMA["url"].startswith("https://github.com/ollama/ollama/releases/download/"))
        self.assertTrue(build_b1.OLLAMA["url"].endswith("/ollama-windows-amd64.zip"))
        for item in (build_b1.PYTHON, build_b1.OLLAMA):
            self.assertRegex(item["sha256"], r"^[0-9a-f]{64}$")
            self.assertIn(item["version"], item["url"])

    def test_the_godot_pack_is_exported_beside_the_engine(self) -> None:
        # U1 Part B: NEBULA.pck apart from NEBULA.exe, so an update can replace the pack alone.
        preset = (REPO / "godot" / "export_presets.cfg").read_text(encoding="utf-8")
        self.assertIn("binary_format/embed_pck=false", preset)
        self.assertNotIn("binary_format/embed_pck=true", preset)

    def test_an_export_without_a_pack_is_refused(self) -> None:
        godot = self.root / "godot.exe"
        godot.write_bytes(b"")
        templates = self.root / "appdata" / "Godot" / "export_templates" / "4.8.stable"
        templates.mkdir(parents=True)
        (templates / "windows_release_x86_64.exe").write_bytes(b"")
        build = self.root / "NEBULA"
        build.mkdir()

        def export(*args, **kwargs):  # an export that embeds the pack: only the exe appears
            (build / "NEBULA.exe").write_bytes(b"exe")
            return subprocess.CompletedProcess(args, 0, "", "")

        with patch.object(build_b1, "BUILD", build), patch.dict("os.environ", {"APPDATA": str(self.root / "appdata")}), \
                patch.object(build_b1.subprocess, "run", export), patch("builtins.print"), \
                self.assertRaises(SystemExit) as caught:
            build_b1.export_game(godot)
        self.assertIn("NEBULA.pck", str(caught.exception))

    def test_the_manifest_lists_every_file_with_its_hash(self) -> None:
        build = self.root / "NEBULA"
        (build / "app" / "game").mkdir(parents=True)
        (build / "NEBULA.pck").write_bytes(b"pack")
        (build / "app" / "game" / "bridge.py").write_text("x = 1\n", encoding="utf-8")
        manifest = build_b1.write_manifest(build)
        self.assertEqual(manifest["version"], build_b1.VERSION)
        self.assertEqual(manifest["python"], build_b1.PYTHON["version"])
        self.assertEqual(manifest["ollama"], build_b1.OLLAMA["version"])
        self.assertEqual(set(manifest["files"]), {"NEBULA.pck", "app/game/bridge.py"})  # not version.json
        self.assertEqual(manifest["files"]["NEBULA.pck"],
                         {"sha256": hashlib.sha256(b"pack").hexdigest(), "size": 4})
        import json

        self.assertEqual(json.loads((build / "version.json").read_text(encoding="utf-8")), manifest)

    def test_a_release_is_archived_for_later_updates(self) -> None:
        build = self.root / "NEBULA"
        build.mkdir()
        (build / "version.json").write_text("{}", encoding="utf-8")
        zipped = self.root / "NEBULA-x-windows.zip"
        zipped.write_bytes(b"zip")
        with patch.object(build_b1, "BUILD", build), patch.object(build_b1, "CACHE", self.root / "cache"):
            folder = build_b1.archive_release([zipped])
        self.assertEqual(folder, self.root / "cache" / "releases" / build_b1.VERSION)
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["NEBULA-x-windows.zip", "manifest.json"])

    def test_build_output_is_never_committed(self) -> None:
        for path in ("build-cache/downloads/x.zip", "dist/NEBULA-b1-windows.zip", "dist/NEBULA/NEBULA.exe"):
            result = subprocess.run(["git", "check-ignore", "-q", path], cwd=REPO)
            self.assertEqual(result.returncode, 0, f"{path} is not ignored")


class HowToPlayTests(unittest.TestCase):
    text = (REPO / "tools" / "HOW-TO-PLAY.txt").read_text(encoding="utf-8")

    def test_covers_what_a_friend_needs(self) -> None:
        for needed in ("WHAT YOUR PC NEEDS", "8 GB of RAM", "THE FIRST LAUNCH TAKES A WHILE", "CONTROLS",
                       "FEEDBACK", "Built with Llama", "%APPDATA%\\NEBULA\\saves",
                       "%LOCALAPPDATA%\\NEBULA\\models"):
            self.assertIn(needed, self.text)

    def test_explains_the_smartscreen_warning(self) -> None:
        self.assertIn("SmartScreen", self.text)
        self.assertIn('"More info", then "Run anyway"', self.text)

    def test_fills_in_the_version(self) -> None:
        self.assertIn(build_b1.VERSION, build_b1.how_to_play())
        self.assertNotIn("{version}", build_b1.how_to_play())
        self.assertNotIn("{zip}", build_b1.how_to_play())
        self.assertIn(build_b1.ZIP_NAME, build_b1.how_to_play())

    def test_the_version_is_set_in_one_place(self) -> None:
        # U1 Part A: game/version.py is the only source; the build, the zip name and the
        # installer (passed /DAppVersion) all follow it.
        from game.version import VERSION

        self.assertEqual(build_b1.VERSION, VERSION)
        self.assertIn(VERSION, build_b1.ZIP_NAME)
        self.assertRegex(VERSION, r"^\d+\.\d+\.\d+(-b\d+)?$")
        source = Path(build_b1.__file__).read_text(encoding="utf-8")
        self.assertNotRegex(source, r"VERSION\s*=\s*\"")

    def test_is_plain_ascii_for_notepad(self) -> None:
        self.text.encode("ascii")


if __name__ == "__main__":
    unittest.main()

"""Godot G1 Part B: the Godot project loads cleanly and talks to the bridge.

Runs the Godot console build headless when it can be found: set NEBULA_GODOT to
its path, or keep it in D:/Tools/Godot or the Downloads folder. Otherwise skipped.
"""

import glob
import os
import socket
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from game.bridge import BridgeServer, GameBridge
from game.state import new_game_state

PROJECT = Path(__file__).resolve().parent.parent / "godot"
_PATTERNS = (
    "D:/Tools/Godot/**/Godot_v4*_console.exe",
    str(Path.home() / "Downloads" / "**" / "Godot_v4*_console.exe"),
)


def find_godot() -> str | None:
    configured = os.environ.get("NEBULA_GODOT")
    if configured:
        return configured if Path(configured).is_file() else None
    for pattern in _PATTERNS:
        found = sorted(glob.glob(pattern, recursive=True))
        if found:
            return found[-1]
    return None


GODOT = find_godot()


def run_godot(*args: str, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(
        [GODOT, "--headless", "--path", str(PROJECT), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
    )


def errors_in(output: str) -> list[str]:
    return [line for line in output.splitlines() if "ERROR" in line or "Parse Error" in line]


@unittest.skipIf(GODOT is None, "Godot console build not found; set NEBULA_GODOT to run")
class GodotSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        # Registers the scripts' class names in the (git-ignored) .godot cache.
        result = run_godot("--import", timeout=300)
        cls.import_output = result.stdout + result.stderr

    def test_project_imports_and_loads_without_errors(self) -> None:
        self.assertEqual(errors_in(self.import_output), [], self.import_output)
        result = run_godot("--quit")
        self.assertEqual(errors_in(result.stdout + result.stderr), [], result.stdout + result.stderr)

    def test_screen_follows_the_server(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            bridge = GameBridge(new_game_state(), Path(temp_dir) / "game_state.json")
            server = BridgeServer("127.0.0.1", 0, bridge)
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            thread.start()
            try:
                result = run_godot("--script", "res://tests/smoke.gd", "--", f"--port={server.server_address[1]}")
            finally:
                server.shutdown()
                server.server_close()
        output = result.stdout + result.stderr
        self.assertIn("SMOKE OK", output, output)
        self.assertEqual(result.returncode, 0, output)
        self.assertEqual(errors_in(output), [], output)
        # The clicks went through the bridge and were recorded as clicks.
        self.assertGreaterEqual(len(bridge.state.action_history), 1)
        self.assertTrue(all(r.raw_text.startswith("[click] ") for r in bridge.state.action_history))

    def test_screen_explains_when_the_server_is_not_running(self) -> None:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            free_port = probe.getsockname()[1]
        result = run_godot("--script", "res://tests/smoke.gd", "--", f"--port={free_port}", "--expect-offline")
        output = result.stdout + result.stderr
        self.assertIn("SMOKE OK", output, output)
        self.assertEqual(result.returncode, 0, output)


if __name__ == "__main__":
    unittest.main()

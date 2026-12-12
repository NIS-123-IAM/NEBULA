"""Godot G3 Part A: server.py options for the Godot launcher.

--save-path, the NEBULA-READY / NEBULA-ERROR status lines, --exit-with-stdin
and GET /hello. Nothing here touches the personal save in saves/.
"""

import contextlib
import http.client
import io
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import main
import server
from game.bridge import SERVER_NAME, BridgeServer, GameBridge
from game.engine import process_action
from game.save_lock import ALREADY_RUNNING, SaveLock
from game.state import new_game_state
from game.state_store import save_game

REPO = Path(__file__).resolve().parent.parent


def status_lines(text: str, tag: str) -> list[dict]:
    return [json.loads(line.split(" ", 1)[1]) for line in text.splitlines() if line.startswith(tag + " ")]


class ServerOptionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.temp_dir = Path(self.temp.name)
        # Stands in for saves/game_state.json: must never be used when --save-path is given.
        self.default_save = self.temp_dir / "default" / "game_state.json"
        self.save_path = self.temp_dir / "chosen" / "game_state.json"

    def run_server(self, argv, serve=None, ai=None) -> tuple[str, list]:
        bridges = []

        def fake_serve(self_server, *args, **kwargs):
            bridges.append(self_server.bridge)
            if serve is not None:
                serve(self_server)
            raise KeyboardInterrupt

        output = io.StringIO()
        with patch.object(main, "SAVE_PATH", self.default_save), \
                patch.object(main, "setup_ai", return_value=ai), \
                patch.object(BridgeServer, "serve_forever", fake_serve), \
                contextlib.redirect_stdout(output):
            server.run(argv)
        return output.getvalue(), bridges

    def test_save_path_option_uses_that_file_and_its_lock(self) -> None:
        state = new_game_state()
        process_action("go to clinic", state)
        save_game(state, self.save_path)
        text, bridges = self.run_server(["--port", "0", "--save-path", str(self.save_path)])
        self.assertEqual(bridges[0].save_path, self.save_path)
        self.assertTrue(bridges[0].resumed)
        self.assertEqual(bridges[0].state.player_location, "clinic")
        self.assertFalse(self.default_save.parent.exists())
        self.assertIn("Loaded your saved game.", text)

    def test_the_save_is_locked_while_serving(self) -> None:
        held = []

        def try_lock(_server) -> None:
            try:
                SaveLock(self.save_path).acquire()
                held.append(False)
            except Exception:
                held.append(True)

        self.run_server(["--port", "0", "--save-path", str(self.save_path)], serve=try_lock)
        self.assertEqual(held, [True])
        with SaveLock(self.save_path) as lock:
            self.assertTrue(lock.held)

    def test_default_save_path_is_unchanged(self) -> None:
        _, bridges = self.run_server(["--port", "0"])
        self.assertEqual(bridges[0].save_path, self.default_save)
        self.assertIsNone(server.parse_args([]).save_path)

    def test_ready_line_reports_the_real_port_and_ai(self) -> None:
        ports = []
        text, _ = self.run_server(["--port", "0", "--save-path", str(self.save_path)],
                                  serve=lambda s: ports.append(s.server_address[1]))
        ready = status_lines(text, server.READY)
        self.assertEqual(ready, [{"port": ports[0], "ai": False}])
        self.assertNotEqual(ports[0], 0)
        self.assertEqual(status_lines(text, server.ERROR), [])

    def test_a_locked_save_reports_an_error_line(self) -> None:
        output = io.StringIO()
        with SaveLock(self.save_path), \
                patch.object(main, "setup_ai", side_effect=AssertionError("must not start")), \
                contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit) as exit_info:
                server.run(["--port", "0", "--save-path", str(self.save_path)])
        self.assertEqual(exit_info.exception.code, 1)
        errors = status_lines(output.getvalue(), server.ERROR)
        self.assertEqual(errors, [{"kind": "save_locked", "message": ALREADY_RUNNING}])
        self.assertIn(ALREADY_RUNNING, output.getvalue().splitlines())
        self.assertFalse(self.save_path.exists())

    def test_an_unreadable_save_reports_an_error_line_and_is_kept(self) -> None:
        raw = b'{"schema_version": 99, "state": {}}'
        self.save_path.parent.mkdir(parents=True)
        self.save_path.write_bytes(raw)
        output = io.StringIO()
        with patch.object(main, "setup_ai", side_effect=AssertionError("must not start")), \
                contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit):
                server.run(["--port", "0", "--save-path", str(self.save_path)])
        errors = status_lines(output.getvalue(), server.ERROR)
        self.assertEqual([e["kind"] for e in errors], ["save_unreadable"])
        self.assertIn("It has not been changed", errors[0]["message"])
        self.assertEqual(self.save_path.read_bytes(), raw)

    def test_a_refused_host_reports_an_error_line(self) -> None:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit):
                server.run(["--host", "0.0.0.0", "--save-path", str(self.save_path)])
        self.assertEqual([e["kind"] for e in status_lines(output.getvalue(), server.ERROR)], ["host"])
        self.assertFalse(self.save_path.parent.exists())


class StdinWatchTests(unittest.TestCase):
    def test_server_shuts_down_when_stdin_ends(self) -> None:
        stopped = threading.Event()

        class FakeServer:
            def shutdown(self) -> None:
                stopped.set()

        thread = server.stop_when_stdin_closes(FakeServer(), io.BytesIO(b"ignored input"))
        thread.join(timeout=5)
        self.assertTrue(stopped.is_set())

    def test_the_real_server_exits_cleanly_when_its_stdin_closes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            save = Path(temp_dir) / "game_state.json"
            process = subprocess.Popen(
                [sys.executable, str(REPO / "server.py"), "--port", "0", "--exit-with-stdin",
                 "--save-path", str(save)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace",
            )
            try:
                ready = None
                for line in process.stdout:
                    if line.startswith(server.READY + " "):
                        ready = json.loads(line.split(" ", 1)[1])
                        break
                self.assertIsNotNone(ready, "no NEBULA-READY line")
                connection = http.client.HTTPConnection("127.0.0.1", ready["port"], timeout=5)
                connection.request("GET", "/hello")
                reply = json.loads(connection.getresponse().read())
                connection.close()
                self.assertEqual(reply, {"server": SERVER_NAME, "ai": ready["ai"]})
                process.stdin.close()
                self.assertEqual(process.wait(timeout=10), 0)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
                process.stdout.close()
            # The lock went with the process, and nothing was saved without an action.
            with SaveLock(save) as lock:
                self.assertTrue(lock.held)
            self.assertFalse(save.exists())


class HelloTests(unittest.TestCase):
    def test_hello_names_the_server_and_ai_status_only(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            bridge = GameBridge(new_game_state(), Path(temp_dir) / "game_state.json")
            self.assertEqual(bridge.hello(), {"server": "NEBULA", "ai": False})
            bridge.set_ai(object())
            self.assertEqual(bridge.hello(), {"server": "NEBULA", "ai": True})
            bridge.set_ai(None)
            httpd = BridgeServer("127.0.0.1", 0, bridge)
            threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
            try:
                connection = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=5)
                connection.request("GET", "/hello")
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                self.assertEqual(json.loads(response.read()), {"server": "NEBULA", "ai": False})
                connection.close()
            finally:
                httpd.shutdown()
                httpd.server_close()


if __name__ == "__main__":
    unittest.main()

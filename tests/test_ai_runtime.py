"""The required local AI of a playtest build (game/ai/runtime.py, server.py --require-ai).

No real Ollama runs here: a small fake Ollama answers on loopback, and the
"start Ollama" step starts that fake instead of a real process.
"""

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from argparse import Namespace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import server
from game.ai.model_manager import ModelConfig, ModelManagementError, ModelResourceError, OllamaModelManager
from game.ai.runtime import (
    CHECKING,
    DOWNLOADING,
    STARTING,
    AIRuntimeError,
    DownloadProgress,
    LocalAI,
    _Job,
    answers,
    default_models_dir,
)

MODEL = "llama3.2:3b"


class FakeOllama:
    """Answers /api/version and /api/tags on a loopback port, like Ollama."""

    def __init__(self, port: int = 0, models=()) -> None:
        self.models = list(models)
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                if self.path == "/api/version":
                    body = {"version": "0.0-test"}
                elif self.path == "/api/tags":
                    body = {"models": [{"name": m, "model": m, "digest": "sha256:feed"} for m in outer.models]}
                else:
                    self.send_error(404)
                    return
                data = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


class FakeProcess:
    """Stands in for the started ollama.exe: a fake Ollama on the port it was given."""

    def __init__(self, command, env, models=(MODEL,), serve=True, **kwargs) -> None:
        self.command = command
        self.env = env
        self.kwargs = kwargs
        self.returncode = None
        self.terminated = False
        port = int(env["OLLAMA_HOST"].rsplit(":", 1)[1])
        self.ollama = FakeOllama(port, models) if serve else None
        if not serve:
            self.returncode = 1

    def poll(self):
        return self.returncode

    def terminate(self) -> None:
        self.terminated = True
        self.returncode = 0
        if self.ollama:
            self.ollama.close()
            self.ollama = None

    kill = terminate

    def wait(self, timeout=None):
        return self.returncode


class FakeManager:
    """The model manager, without HTTP: records how it was used."""

    calls = []
    installed = None
    error = None

    def __init__(self, config, storage_path=None) -> None:
        self.config = config
        self.storage_path = storage_path

    def _find_installed_model(self):
        return self.installed

    def _digest_matches(self, digest) -> bool:
        return bool(digest)

    def ensure_model(self, progress=None):
        FakeManager.calls.append((self.config.base_url, self.storage_path))
        if FakeManager.error:
            raise FakeManager.error
        if progress:
            progress({"status": "pulling abc", "digest": "abc", "total": 100, "completed": 40})
            progress({"status": "verifying sha256 digest"})
        return type("Verified", (), {"name": self.config.model, "digest": "sha256:feed", "downloaded": True})()


def config(base_url: str) -> ModelConfig:
    return ModelConfig(model=MODEL, estimated_size_bytes=2_000, minimum_ram_bytes=8_000, base_url=base_url)


def unused_url() -> str:
    from game.ai.runtime import free_loopback_port
    return f"http://127.0.0.1:{free_loopback_port()}"


class LocalAITests(unittest.TestCase):
    def setUp(self) -> None:
        FakeManager.calls = []
        FakeManager.installed = None
        FakeManager.error = None
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.models = Path(self.temp.name) / "NEBULA" / "models"
        self.exe = Path(self.temp.name) / "build" / "runtime" / "ollama" / "ollama.exe"
        self.exe.parent.mkdir(parents=True)
        self.exe.write_text("")
        self.started = []

    def popen(self, *args, **kwargs):
        def start(command, env, **rest):
            process = FakeProcess(command, env, *args, **kwargs, **rest)
            self.started.append(process)
            return process
        return start

    def local_ai(self, base_url: str, popen=None, **options) -> LocalAI:
        progress = []
        ai = LocalAI(config(base_url), self.exe, self.models,
                     progress=lambda *update: progress.append(update),
                     manager_factory=FakeManager, popen=popen or self.popen(), use_job=False, **options)
        ai.updates = progress
        self.addCleanup(ai.stop)
        return ai

    def test_reuses_the_players_own_ollama_when_it_has_the_model(self) -> None:
        own = FakeOllama(models=[MODEL])
        self.addCleanup(own.close)
        FakeManager.installed = {"name": MODEL, "digest": "sha256:feed"}
        ai = self.local_ai(own.url)
        ai.start()
        self.assertTrue(ai.reused)
        self.assertFalse(ai.owned)
        self.assertEqual(self.started, [])
        self.assertEqual(ai.base_url, own.url)
        self.assertEqual(FakeManager.calls, [(own.url, self.models)])

    def test_never_downloads_into_the_players_ollama_without_the_model(self) -> None:
        own = FakeOllama(models=[])
        self.addCleanup(own.close)
        ai = self.local_ai(own.url)
        ai.start()
        self.assertFalse(ai.reused)
        self.assertTrue(ai.owned)
        self.assertNotEqual(ai.base_url, own.url)
        # The model is fetched only through the game's own Ollama.
        self.assertEqual([url for url, _ in FakeManager.calls], [ai.base_url])

    def test_starts_its_own_ollama_hidden_on_a_private_port_with_its_own_models(self) -> None:
        ai = self.local_ai(unused_url())
        ai.start()
        process = self.started[0]
        self.assertEqual(process.command, [str(self.exe), "serve"])
        host = process.env["OLLAMA_HOST"]
        self.assertTrue(host.startswith("127.0.0.1:"))
        self.assertEqual(ai.base_url, f"http://{host}")
        self.assertEqual(Path(process.env["OLLAMA_MODELS"]), self.models)
        self.assertTrue(self.models.is_dir())
        if os.name == "nt":
            self.assertTrue(process.kwargs["creationflags"] & subprocess.CREATE_NO_WINDOW)
        self.assertEqual(FakeManager.calls, [(ai.base_url, self.models)])
        self.assertTrue(answers(ai.base_url))

    def test_stops_only_the_ollama_it_started(self) -> None:
        own = FakeOllama(models=[])
        self.addCleanup(own.close)
        ai = self.local_ai(own.url)
        ai.start()
        ai.stop()
        self.assertTrue(self.started[0].terminated)
        self.assertFalse(ai.owned)
        self.assertTrue(answers(own.url), "the player's own Ollama was stopped")

    def test_stop_leaves_a_reused_ollama_running(self) -> None:
        own = FakeOllama(models=[MODEL])
        self.addCleanup(own.close)
        FakeManager.installed = {"name": MODEL, "digest": "sha256:feed"}
        ai = self.local_ai(own.url)
        ai.start()
        ai.stop()
        self.assertTrue(answers(own.url))

    def test_a_missing_ollama_is_an_ai_start_error(self) -> None:
        self.exe.unlink()
        ai = self.local_ai(unused_url())
        with self.assertRaises(AIRuntimeError) as caught:
            ai.start()
        self.assertEqual(caught.exception.kind, "ai_start")
        self.assertIn("Unzip or install NEBULA again", caught.exception.message)

    def test_an_ollama_that_exits_while_starting_is_an_ai_start_error(self) -> None:
        ai = self.local_ai(unused_url(), popen=self.popen(serve=False))
        (self.models.parent).mkdir(parents=True, exist_ok=True)
        with self.assertRaises(AIRuntimeError) as caught:
            ai.start()
        self.assertEqual(caught.exception.kind, "ai_start")
        self.assertIn("stopped while starting", caught.exception.message)

    def test_an_ollama_that_never_answers_is_stopped_and_reported(self) -> None:
        def silent(command, env, **rest):
            process = FakeProcess(command, env, serve=False)
            process.returncode = None
            self.started.append(process)
            return process
        ai = self.local_ai(unused_url(), popen=silent, start_timeout=0.5)
        with self.assertRaises(AIRuntimeError) as caught:
            ai.start()
        self.assertEqual(caught.exception.kind, "ai_start")
        self.assertTrue(self.started[0].terminated, "the silent Ollama was left running")

    def test_a_failed_download_is_an_ai_download_error_and_stops_its_ollama(self) -> None:
        FakeManager.error = ModelManagementError("Model pull interrupted; it can be resumed: offline")
        ai = self.local_ai(unused_url())
        with self.assertRaises(AIRuntimeError) as caught:
            ai.start()
        self.assertEqual(caught.exception.kind, "ai_download")
        self.assertIn("internet connection", caught.exception.message)
        self.assertTrue(self.started[0].terminated)
        self.assertFalse(ai.owned)

    def test_too_little_ram_or_disk_is_an_ai_resources_error(self) -> None:
        FakeManager.error = ModelResourceError("This model requires at least 8 GB RAM; detected 4 GB.")
        ai = self.local_ai(unused_url())
        with self.assertRaises(AIRuntimeError) as caught:
            ai.start()
        self.assertEqual(caught.exception.kind, "ai_resources")
        self.assertIn("8 GB RAM", caught.exception.message)
        self.assertTrue(self.started[0].terminated)

    def test_reports_starting_then_download_progress(self) -> None:
        ai = self.local_ai(unused_url())
        ai.start()
        self.assertEqual(ai.updates[0], (STARTING, 0, 0))
        self.assertIn((DOWNLOADING, 40, 100), ai.updates)
        self.assertEqual(ai.updates[-1], (CHECKING, 40, 100))

    def test_models_go_to_the_per_user_nebula_folder(self) -> None:
        with patch.dict(os.environ, {"LOCALAPPDATA": "C:/Users/someone/AppData/Local"}):
            self.assertEqual(default_models_dir(), Path("C:/Users/someone/AppData/Local/NEBULA/models"))


class RealManagerTests(unittest.TestCase):
    def test_resource_failures_are_resource_errors(self) -> None:
        from game.ai.model_manager import ResourceSnapshot
        manager = OllamaModelManager(
            ModelConfig(model=MODEL, estimated_size_bytes=2_000, minimum_ram_bytes=8_000,
                        minimum_available_ram_bytes=1, disk_reserve_bytes=0),
            storage_path=Path("."),
            resource_probe=lambda _path: ResourceSnapshot(4_000, 4_000, 10_000))
        with self.assertRaises(ModelResourceError):
            manager._check_resources()
        self.assertTrue(issubclass(ModelResourceError, ModelManagementError))


class DownloadProgressTests(unittest.TestCase):
    def test_adds_up_every_layer(self) -> None:
        updates = []
        progress = DownloadProgress(lambda *update: updates.append(update), every=0)
        progress({"status": "pulling manifest"})
        progress({"status": "pulling a", "digest": "a", "total": 1000, "completed": 500})
        progress({"status": "pulling b", "digest": "b", "total": 100, "completed": 100})
        progress({"status": "verifying sha256 digest"})
        self.assertEqual(updates[1], (DOWNLOADING, 500, 1000))
        self.assertEqual(updates[2], (DOWNLOADING, 600, 1100))
        self.assertEqual(updates[-1], (CHECKING, 600, 1100))

    def test_does_not_flood_the_screen(self) -> None:
        updates = []
        progress = DownloadProgress(lambda *update: updates.append(update), every=60)
        for done in range(0, 1000, 10):
            progress({"status": "pulling a", "digest": "a", "total": 1000, "completed": done})
        self.assertEqual(len(updates), 1)


@unittest.skipUnless(os.name == "nt", "Windows job objects")
class JobObjectTests(unittest.TestCase):
    def test_closing_the_job_ends_its_process(self) -> None:
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                   creationflags=subprocess.CREATE_NO_WINDOW)
        self.addCleanup(lambda: process.poll() is None and process.kill())
        job = _Job()
        job.add(process)
        job.close()
        process.wait(timeout=10)
        self.assertIsNotNone(process.returncode)


class ServerRequireAITests(unittest.TestCase):
    def args(self, **changes) -> Namespace:
        values = {"ollama": Path("ollama.exe"), "models_dir": Path("models")}
        values.update(changes)
        return Namespace(**values)

    def test_a_failure_prints_its_kind_for_the_launcher(self) -> None:
        class Failing:
            def __init__(self, *args, **kwargs) -> None:
                pass

            def start(self):
                raise AIRuntimeError("ai_download", "The AI model could not be downloaded.")

        with patch("builtins.print") as printed, self.assertRaises(SystemExit):
            server.require_ai(self.args(), local_ai=Failing)
        line = printed.call_args_list[-1].args[0]
        self.assertTrue(line.startswith(server.ERROR + " "))
        self.assertEqual(json.loads(line.split(" ", 1)[1])["kind"], "ai_download")

    def test_progress_is_reported_as_lines_and_the_ai_uses_the_started_ollama(self) -> None:
        seen = {}

        class Ready:
            reused = False

            def __init__(self, config, ollama, models_dir, progress) -> None:
                seen.update(ollama=ollama, models_dir=models_dir)
                self.progress = progress
                self.base_url = "http://127.0.0.1:40123"

            def start(self):
                self.progress(DOWNLOADING, 5, 10)
                return type("Verified", (), {"name": MODEL})()

        with patch("builtins.print") as printed:
            manager, runtime = server.require_ai(self.args(), local_ai=Ready)
        lines = [call.args[0] for call in printed.call_args_list]
        self.assertIn(server.PROGRESS + " " + json.dumps(
            {"status": DOWNLOADING, "completed": 5, "total": 10}, ensure_ascii=False), lines)
        self.assertEqual(manager._provider.base_url, "http://127.0.0.1:40123")
        self.assertEqual(seen, {"ollama": Path("ollama.exe"), "models_dir": Path("models")})

    def test_without_a_models_folder_the_per_user_one_is_used(self) -> None:
        seen = {}

        class Ready:
            reused = True
            base_url = "http://127.0.0.1:11434"

            def __init__(self, config, ollama, models_dir, progress) -> None:
                seen["models_dir"] = models_dir

            def start(self):
                return type("Verified", (), {"name": MODEL})()

        with patch("builtins.print"):
            server.require_ai(self.args(models_dir=None), local_ai=Ready)
        self.assertEqual(seen["models_dir"], default_models_dir())

    def test_require_ai_is_off_unless_asked(self) -> None:
        self.assertFalse(server.parse_args([]).require_ai)
        args = server.parse_args(["--require-ai", "--ollama", "x/ollama.exe", "--models-dir", "m"])
        self.assertTrue(args.require_ai)
        self.assertEqual(args.ollama, Path("x/ollama.exe"))
        self.assertEqual(args.models_dir, Path("m"))


if __name__ == "__main__":
    unittest.main()

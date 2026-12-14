"""The local AI for a playtest build, where it is required.

A build ships its own Ollama. On start:

1. An Ollama already answering at the configured address (the player's own)
   is reused, but only if it already has the model: nothing is ever downloaded
   into someone else's Ollama.
2. Otherwise the build's own Ollama is started hidden, on a free loopback
   port, with its models in NEBULA's own folder. On Windows it runs inside a
   job object, so it ends with this process even after a crash. Only that one
   process is ever stopped.
3. The existing model manager then checks RAM and disk, downloads the model
   with its checksum verified, and reports progress.

Any failure raises AIRuntimeError with a kind the Godot screen explains:
ai_start (Ollama can't start), ai_download (the model can't be downloaded) or
ai_resources (this PC lacks the RAM or disk). Nothing here touches game state.
"""

import json
import os
import socket
import subprocess
import time
from dataclasses import replace
from pathlib import Path
from typing import Callable
from urllib.error import URLError
from urllib.request import urlopen

from game.ai.model_manager import (
    ModelConfig,
    ModelManagementError,
    ModelResourceError,
    OllamaModelManager,
    VerifiedModel,
)

START_TIMEOUT = 90.0
PROBE_TIMEOUT = 2.0
LOG_LINES = 8

STARTING = "Starting the local AI…"
DOWNLOADING = "Downloading the AI model (first launch only)…"
CHECKING = "Checking the AI model…"


class AIRuntimeError(RuntimeError):
    """The required local AI is not available. kind says why."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message


def default_models_dir() -> Path:
    """NEBULA's own model folder, per user, outside the build folder."""
    base = os.environ.get("LOCALAPPDATA")
    root = Path(base) if base else Path.home() / ".local" / "share"
    return root / "NEBULA" / "models"


def free_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def answers(base_url: str, timeout: float = PROBE_TIMEOUT) -> bool:
    """Whether an Ollama answers at this loopback address."""
    try:
        with urlopen(f"{base_url}/api/version", timeout=timeout) as response:
            return "version" in json.loads(response.read().decode("utf-8"))
    except (URLError, TimeoutError, OSError, ValueError):
        return False


class DownloadProgress:
    """Turns Ollama's per-layer pull events into one overall figure."""

    def __init__(self, report: Callable[[str, int, int], None], every: float = 0.25) -> None:
        self._report = report
        self._every = every
        self._layers: dict[str, tuple[int, int]] = {}
        self._last = ""
        self._last_time = 0.0

    def __call__(self, event: dict) -> None:
        status = str(event.get("status", ""))
        digest = event.get("digest")
        if digest and event.get("total"):
            self._layers[digest] = (int(event.get("completed", 0)), int(event["total"]))
        if status.startswith("pulling") and digest:
            text = DOWNLOADING
        elif status.startswith(("verifying", "writing", "success")):
            text = CHECKING
        else:
            text = DOWNLOADING
        completed = sum(done for done, _ in self._layers.values())
        total = sum(size for _, size in self._layers.values())
        now = time.monotonic()
        if text != self._last or now - self._last_time >= self._every:
            self._last, self._last_time = text, now
            self._report(text, completed, total)


class _Job:
    """A Windows job object that ends its processes when NEBULA's server ends."""

    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes

        self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel.CreateJobObjectW.restype = wintypes.HANDLE
        self.handle = self._kernel.CreateJobObjectW(None, None)
        if not self.handle:
            raise OSError("could not create a job object")

        class Limits(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64),
                ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class Counters(ctypes.Structure):
            _fields_ = [(name, ctypes.c_uint64) for name in (
                "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

        class Extended(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", Limits),
                ("IoInfo", Counters),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        info = Extended()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self._kernel.SetInformationJobObject(
                wintypes.HANDLE(self.handle), 9, ctypes.byref(info), ctypes.sizeof(info)):
            self.close()
            raise OSError("could not set up the job object")

    def add(self, process: subprocess.Popen) -> None:
        from ctypes import wintypes

        if not self._kernel.AssignProcessToJobObject(
                wintypes.HANDLE(self.handle), wintypes.HANDLE(int(process._handle))):
            raise OSError("could not add the AI process to the job object")

    def close(self) -> None:
        if self.handle:
            from ctypes import wintypes

            self._kernel.CloseHandle(wintypes.HANDLE(self.handle))
            self.handle = None


class LocalAI:
    """The Ollama this game uses: reused, or started (and owned) here."""

    def __init__(
        self,
        config: ModelConfig,
        ollama_exe: Path | None,
        models_dir: Path,
        progress: Callable[[str, int, int], None] = lambda status, done, total: None,
        manager_factory: Callable[..., OllamaModelManager] = OllamaModelManager,
        popen: Callable[..., subprocess.Popen] = subprocess.Popen,
        start_timeout: float = START_TIMEOUT,
        use_job: bool = os.name == "nt",
    ) -> None:
        self.config = config
        self.ollama_exe = ollama_exe
        self.models_dir = Path(models_dir)
        self.progress = progress
        self._manager_factory = manager_factory
        self._popen = popen
        self._start_timeout = start_timeout
        self._use_job = use_job
        self.base_url = config.base_url
        self.process: subprocess.Popen | None = None
        self.reused = False
        self._job: _Job | None = None
        self._log_path = self.models_dir.parent / "ollama.log"

    @property
    def owned(self) -> bool:
        return self.process is not None

    def start(self) -> VerifiedModel:
        """Make the required AI ready. Raises AIRuntimeError, leaving nothing running."""
        try:
            if self._existing_has_model():
                self.reused = True
                return self._ensure_model(self.config.base_url)
            self._start_own()
            return self._ensure_model(self.base_url)
        except BaseException:
            self.stop()
            raise

    def _existing_has_model(self) -> bool:
        if not answers(self.config.base_url):
            return False
        try:
            manager = self._manager_factory(self.config, storage_path=self.models_dir)
            installed = manager._find_installed_model()
            return bool(installed) and manager._digest_matches(installed.get("digest", ""))
        except ModelManagementError:
            return False

    def _start_own(self) -> None:
        if self.ollama_exe is None or not Path(self.ollama_exe).is_file():
            raise AIRuntimeError("ai_start", (
                "The game's local AI (Ollama) is missing from its folder"
                + (f": {self.ollama_exe}" if self.ollama_exe else "") + ".\n"
                "Unzip or install NEBULA again, then start it."))
        self.progress(STARTING, 0, 0)
        self.models_dir.mkdir(parents=True, exist_ok=True)
        port = free_loopback_port()
        self.base_url = f"http://127.0.0.1:{port}"
        env = dict(os.environ)
        env.update({"OLLAMA_HOST": f"127.0.0.1:{port}", "OLLAMA_MODELS": str(self.models_dir)})
        flags = 0
        if os.name == "nt":
            flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        with open(self._log_path, "wb") as log:
            try:
                self.process = self._popen(
                    [str(self.ollama_exe), "serve"], env=env, stdin=subprocess.DEVNULL,
                    stdout=log, stderr=subprocess.STDOUT, creationflags=flags,
                    cwd=str(Path(self.ollama_exe).parent))
            except OSError as exc:
                raise AIRuntimeError("ai_start", f"The local AI (Ollama) could not be started: {exc}") from exc
        if self._use_job:
            try:
                self._job = _Job()
                self._job.add(self.process)
            except OSError:
                # Still stopped on a normal exit; only a crash could leave it running.
                if self._job is not None:
                    self._job.close()
                self._job = None
        deadline = time.monotonic() + self._start_timeout
        while not answers(self.base_url, timeout=1.0):
            if self.process.poll() is not None:
                raise AIRuntimeError("ai_start", (
                    f"The local AI (Ollama) stopped while starting (code {self.process.returncode}).\n"
                    + self.log_tail()))
            if time.monotonic() > deadline:
                raise AIRuntimeError("ai_start", (
                    "The local AI (Ollama) did not answer in time.\n" + self.log_tail()))
            time.sleep(0.25)

    def _ensure_model(self, base_url: str) -> VerifiedModel:
        config = replace(self.config, base_url=base_url)
        manager = self._manager_factory(config, storage_path=self.models_dir)
        try:
            return manager.ensure_model(progress=DownloadProgress(self.progress))
        except ModelResourceError as exc:
            raise AIRuntimeError("ai_resources", str(exc)) from exc
        except ModelManagementError as exc:
            raise AIRuntimeError("ai_download", (
                f"The AI model ({self.config.model}) could not be downloaded: {exc}\n"
                "Check the internet connection, then press Retry: the download continues "
                "where it stopped.")) from exc

    def log_tail(self) -> str:
        try:
            text = self._log_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""
        return "\n".join(line for line in text.splitlines()[-LOG_LINES:] if line.strip())

    def stop(self) -> None:
        """Stop the Ollama started here, and only that one."""
        process, self.process = self.process, None
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        if self._job is not None:
            # Closing the job ends anything Ollama itself started (its model runners).
            self._job.close()
            self._job = None

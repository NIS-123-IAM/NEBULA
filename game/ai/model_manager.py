"""Ollama model discovery, download progress, resource checks, and verification."""

import ctypes
import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.error import URLError
from urllib.request import Request, urlopen

from game.ai.contracts import require_loopback_url


class ModelManagementError(RuntimeError):
    """Raised when a model cannot be installed or verified."""


class ModelResourceError(ModelManagementError):
    """Raised when this computer lacks the RAM or disk space the model needs."""


@dataclass(frozen=True)
class ModelConfig:
    model: str
    estimated_size_bytes: int
    minimum_ram_bytes: int
    minimum_available_ram_bytes: int = 4_294_967_296
    disk_reserve_bytes: int = 1_073_741_824
    expected_digest: str | None = None
    base_url: str = "http://127.0.0.1:11434"
    timeout_seconds: float = 60.0

    @classmethod
    def load(cls, path: str | Path) -> "ModelConfig":
        values = json.loads(Path(path).read_text(encoding="utf-8"))
        if values.get("provider") != "ollama":
            raise ValueError("The first local provider must be configured as 'ollama'.")
        return cls(
            model=values["model"],
            estimated_size_bytes=int(values["estimated_size_bytes"]),
            minimum_ram_bytes=int(values["minimum_ram_bytes"]),
            minimum_available_ram_bytes=int(
                values.get("minimum_available_ram_bytes", 4_294_967_296)
            ),
            disk_reserve_bytes=int(values.get("disk_reserve_bytes", 1_073_741_824)),
            expected_digest=values.get("expected_digest"),
            base_url=values.get("base_url", "http://127.0.0.1:11434"),
            timeout_seconds=float(values.get("timeout_seconds", 60)),
        )


@dataclass(frozen=True)
class ResourceSnapshot:
    total_ram_bytes: int
    available_ram_bytes: int
    free_disk_bytes: int


@dataclass(frozen=True)
class VerifiedModel:
    name: str
    digest: str
    downloaded: bool


def model_storage_path() -> Path:
    configured = os.environ.get("OLLAMA_MODELS")
    return Path(configured).expanduser() if configured else Path.home() / ".ollama" / "models"


def _physical_memory() -> tuple[int, int]:
    if os.name == "nt":
        fields = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]
        memory_status = type("MemoryStatus", (ctypes.Structure,), {"_fields_": fields})()
        memory_status.dwLength = ctypes.sizeof(memory_status)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory_status)):
            raise OSError("Windows did not report physical memory.")
        return int(memory_status.ullTotalPhys), int(memory_status.ullAvailPhys)

    page_size = os.sysconf("SC_PAGE_SIZE")
    total_pages = os.sysconf("SC_PHYS_PAGES")
    available_pages = os.sysconf("SC_AVPHYS_PAGES")
    return int(page_size * total_pages), int(page_size * available_pages)


def probe_resources(storage_path: Path | None = None) -> ResourceSnapshot:
    path = storage_path or model_storage_path()
    existing = path
    while not existing.exists() and existing != existing.parent:
        existing = existing.parent
    if not existing.exists():
        raise OSError(f"Cannot locate a disk for model storage at {path}.")
    total_ram, available_ram = _physical_memory()
    return ResourceSnapshot(total_ram, available_ram, shutil.disk_usage(existing).free)


class OllamaModelManager:
    """Manages one configured model through Ollama's local HTTP API."""

    def __init__(
        self,
        config: ModelConfig,
        storage_path: Path | None = None,
        resource_probe: Callable[[Path | None], ResourceSnapshot] = probe_resources,
    ) -> None:
        self.config = config
        self.storage_path = storage_path or model_storage_path()
        self._resource_probe = resource_probe
        self.base_url = require_loopback_url(config.base_url)

    def ensure_model(self, progress: Callable[[dict], None] | None = None) -> VerifiedModel:
        installed = self._find_installed_model()
        if installed and self._digest_matches(installed["digest"]):
            return VerifiedModel(self.config.model, installed["digest"], downloaded=False)

        self._check_resources()
        pull_succeeded, digest_verified = self._pull_model(progress)
        if not pull_succeeded or not digest_verified:
            raise ModelManagementError(
                "Ollama did not report both SHA-256 verification and a successful model pull."
            )

        installed = self._find_installed_model()
        if not installed:
            raise ModelManagementError("The model pull succeeded but the model is missing locally.")
        if not installed["digest"]:
            raise ModelManagementError("Ollama did not provide a digest for the installed model.")
        if not self._digest_matches(installed["digest"]):
            raise ModelManagementError(
                f"Installed digest {installed['digest']} does not match configured digest "
                f"{self.config.expected_digest}."
            )
        return VerifiedModel(self.config.model, installed["digest"], downloaded=True)

    def _request_json(self, path: str, payload: dict | None = None) -> dict:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = Request(
            f"{self.base_url}{path}",
            data=data,
            headers={"Content-Type": "application/json"} if data is not None else {},
            method="POST" if data is not None else "GET",
        )
        try:
            with urlopen(request, timeout=self.config.timeout_seconds) as response:
                return json.loads(response.read().decode("utf-8"))
        except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise ModelManagementError(f"Ollama model API is unavailable: {exc}") from exc

    def _find_installed_model(self) -> dict | None:
        payload = self._request_json("/api/tags")
        for model in payload.get("models", []):
            if model.get("name") == self.config.model or model.get("model") == self.config.model:
                return model
        return None

    def _digest_matches(self, installed_digest: str) -> bool:
        expected = self.config.expected_digest
        if not expected:
            return bool(installed_digest)
        return installed_digest == expected

    def _check_resources(self) -> None:
        try:
            snapshot = self._resource_probe(self.storage_path)
        except (OSError, ValueError) as exc:
            raise ModelManagementError(f"Could not check model download resources: {exc}") from exc
        if snapshot.total_ram_bytes < self.config.minimum_ram_bytes:
            raise ModelResourceError(
                f"This model requires at least {self.config.minimum_ram_bytes // (1024 ** 3)} GB RAM; "
                f"detected {snapshot.total_ram_bytes // (1024 ** 3)} GB."
            )
        if snapshot.available_ram_bytes < self.config.minimum_available_ram_bytes:
            required_gb = self.config.minimum_available_ram_bytes / (1024 ** 3)
            available_gb = snapshot.available_ram_bytes / (1024 ** 3)
            raise ModelResourceError(
                f"Model setup needs {required_gb:.1f} GB available RAM; "
                f"only {available_gb:.1f} GB is currently available."
            )
        required_disk = self.config.estimated_size_bytes + self.config.disk_reserve_bytes
        if snapshot.free_disk_bytes < required_disk:
            required_gb = required_disk / (1024 ** 3)
            free_gb = snapshot.free_disk_bytes / (1024 ** 3)
            raise ModelResourceError(
                f"Model storage needs {required_gb:.1f} GB free; only {free_gb:.1f} GB is available."
            )

    def _pull_model(self, progress: Callable[[dict], None] | None) -> tuple[bool, bool]:
        request = Request(
            f"{self.base_url}/api/pull",
            data=json.dumps({"model": self.config.model, "stream": True}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        success = False
        digest_verified = False
        try:
            with urlopen(request, timeout=self.config.timeout_seconds) as response:
                for line in response:
                    if not line.strip():
                        continue
                    event = json.loads(line.decode("utf-8"))
                    if progress:
                        progress(event)
                    if event.get("error"):
                        raise ModelManagementError(str(event["error"]))
                    if event.get("status") == "verifying sha256 digest":
                        digest_verified = True
                    if event.get("status") == "success":
                        success = True
        except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            # A subsequent identical /api/pull request resumes Ollama's partial download.
            raise ModelManagementError(f"Model pull interrupted; it can be resumed: {exc}") from exc
        return success, digest_verified

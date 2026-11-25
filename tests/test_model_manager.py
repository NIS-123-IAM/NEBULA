"""Mocked tests for Ollama model setup, progress, verification, and recovery."""

import io
import json
import unittest
from unittest.mock import patch

from game.ai.model_manager import (
    ModelConfig,
    ModelManagementError,
    OllamaModelManager,
    ResourceSnapshot,
)


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()


def json_response(payload: dict) -> FakeResponse:
    return FakeResponse(json.dumps(payload).encode())


def pull_response(digest: str = "sha256:abc123") -> FakeResponse:
    events = [
        {"status": "pulling manifest"},
        {"status": "downloading", "digest": digest, "total": 100, "completed": 50},
        {"status": "verifying sha256 digest"},
        {"status": "success"},
    ]
    return FakeResponse(b"".join(json.dumps(event).encode() + b"\n" for event in events))


def tags_response(models: list[dict]) -> FakeResponse:
    return json_response({"models": models})


def config(**changes) -> ModelConfig:
    values = {
        "model": "llama3.2:3b",
        "estimated_size_bytes": 2_000,
        "minimum_ram_bytes": 8_000,
        "minimum_available_ram_bytes": 4_000,
        "disk_reserve_bytes": 1_000,
    }
    values.update(changes)
    return ModelConfig(**values)


def sufficient_resources(_path) -> ResourceSnapshot:
    return ResourceSnapshot(
        total_ram_bytes=16_000, available_ram_bytes=8_000, free_disk_bytes=10_000
    )


class ModelManagerTests(unittest.TestCase):
    @patch("game.ai.model_manager.urlopen")
    def test_download_reports_progress_and_verifies_digest(self, mocked_urlopen) -> None:
        digest = "sha256:abc123"
        mocked_urlopen.side_effect = [
            tags_response([]),
            pull_response(digest),
            tags_response([{"name": "llama3.2:3b", "digest": digest}]),
        ]
        progress = []
        manager = OllamaModelManager(config(), resource_probe=sufficient_resources)
        installed = manager.ensure_model(progress.append)

        self.assertEqual(installed.digest, digest)
        self.assertTrue(installed.downloaded)
        self.assertTrue(any(event["status"] == "verifying sha256 digest" for event in progress))
        self.assertEqual(len(mocked_urlopen.call_args_list), 3)

    @patch("game.ai.model_manager.urlopen")
    def test_existing_model_skips_download(self, mocked_urlopen) -> None:
        mocked_urlopen.return_value = tags_response([
            {"name": "llama3.2:3b", "digest": "sha256:existing"}
        ])
        manager = OllamaModelManager(config(), resource_probe=sufficient_resources)
        installed = manager.ensure_model()
        self.assertFalse(installed.downloaded)
        self.assertEqual(installed.digest, "sha256:existing")
        self.assertEqual(mocked_urlopen.call_count, 1)

    @patch("game.ai.model_manager.urlopen")
    def test_expected_digest_mismatch_is_rejected(self, mocked_urlopen) -> None:
        mocked_urlopen.side_effect = [
            tags_response([]),
            pull_response("sha256:unexpected"),
            tags_response([{"name": "llama3.2:3b", "digest": "sha256:unexpected"}]),
        ]
        manager = OllamaModelManager(
            config(expected_digest="sha256:expected"), resource_probe=sufficient_resources
        )
        with self.assertRaises(ModelManagementError):
            manager.ensure_model()

    @patch("game.ai.model_manager.urlopen")
    def test_success_without_digest_verification_is_rejected(self, mocked_urlopen) -> None:
        mocked_urlopen.side_effect = [
            tags_response([]),
            FakeResponse(b'{"status":"success"}\n'),
        ]
        manager = OllamaModelManager(config(), resource_probe=sufficient_resources)
        with self.assertRaisesRegex(ModelManagementError, "SHA-256 verification"):
            manager.ensure_model()

    @patch("game.ai.model_manager.urlopen")
    def test_low_storage_blocks_download(self, mocked_urlopen) -> None:
        mocked_urlopen.return_value = tags_response([])
        low_resources = lambda _path: ResourceSnapshot(16_000, 8_000, 2_999)
        manager = OllamaModelManager(config(), resource_probe=low_resources)
        with self.assertRaisesRegex(ModelManagementError, "needs"):
            manager.ensure_model()
        self.assertEqual(mocked_urlopen.call_count, 1)

    @patch("game.ai.model_manager.urlopen")
    def test_low_ram_blocks_download(self, mocked_urlopen) -> None:
        mocked_urlopen.return_value = tags_response([])
        low_resources = lambda _path: ResourceSnapshot(7_999, 6_000, 10_000)
        manager = OllamaModelManager(config(), resource_probe=low_resources)
        with self.assertRaisesRegex(ModelManagementError, "requires at least"):
            manager.ensure_model()
        self.assertEqual(mocked_urlopen.call_count, 1)

    @patch("game.ai.model_manager.urlopen")
    def test_low_available_ram_blocks_download(self, mocked_urlopen) -> None:
        mocked_urlopen.return_value = tags_response([])
        low_resources = lambda _path: ResourceSnapshot(16_000, 3_999, 10_000)
        manager = OllamaModelManager(config(), resource_probe=low_resources)
        with self.assertRaisesRegex(ModelManagementError, "available RAM"):
            manager.ensure_model()
        self.assertEqual(mocked_urlopen.call_count, 1)

    @patch("game.ai.model_manager.urlopen")
    def test_local_api_failure_is_reported(self, mocked_urlopen) -> None:
        from urllib.error import URLError

        mocked_urlopen.side_effect = URLError("offline")
        manager = OllamaModelManager(config(), resource_probe=sufficient_resources)
        with self.assertRaisesRegex(ModelManagementError, "unavailable"):
            manager.ensure_model()

    @patch("game.ai.model_manager.urlopen")
    def test_interrupted_pull_can_resume_with_next_identical_request(self, mocked_urlopen) -> None:
        class InterruptedResponse(FakeResponse):
            def __iter__(self):
                yield b'{"status":"downloading","total":100,"completed":30}\n'
                raise OSError("connection dropped")

        mocked_urlopen.side_effect = [
            tags_response([]),
            InterruptedResponse(b""),
            tags_response([]),
            pull_response(),
            tags_response([{"name": "llama3.2:3b", "digest": "sha256:abc123"}]),
        ]
        manager = OllamaModelManager(config(), resource_probe=sufficient_resources)
        with self.assertRaisesRegex(ModelManagementError, "resumed"):
            manager.ensure_model()
        installed = manager.ensure_model()
        self.assertTrue(installed.downloaded)
        pull_requests = [
            call.args[0] for call in mocked_urlopen.call_args_list
            if getattr(call.args[0], "full_url", "").endswith("/api/pull")
        ]
        self.assertEqual(len(pull_requests), 2)
        self.assertEqual(json.loads(pull_requests[0].data), json.loads(pull_requests[1].data))


if __name__ == "__main__":
    unittest.main()

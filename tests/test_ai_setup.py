"""Startup behavior when the local model or Ollama runtime is unavailable."""

import contextlib
import io
import unittest
from unittest.mock import patch

import main
from game.ai.model_manager import ModelManagementError


class AISetupTests(unittest.TestCase):
    @patch("main.OllamaModelManager.ensure_model", side_effect=ModelManagementError("offline"))
    def test_ai_setup_returns_deterministic_fallback_when_ollama_is_offline(self, _mocked):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = main.setup_ai()
        self.assertIsNone(result)
        self.assertIn("Continuing with deterministic commands", output.getvalue())


if __name__ == "__main__":
    unittest.main()

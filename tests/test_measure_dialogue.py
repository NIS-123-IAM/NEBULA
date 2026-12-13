"""NPC variety: the measuring tool counts AI lines, fallbacks and second asks offline."""

import importlib.util
import unittest
from pathlib import Path

from game.ai.manager import AIManager
from tests.test_dialogue import ScriptedProvider

_PATH = Path(__file__).resolve().parents[1] / "tools" / "measure_dialogue.py"
_SPEC = importlib.util.spec_from_file_location("measure_dialogue", _PATH)
measure_dialogue = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(measure_dialogue)


class MeasureToolTests(unittest.TestCase):
    def test_a_repeating_ai_is_asked_again_then_replaced(self) -> None:
        report = measure_dialogue.measure(
            AIManager(ScriptedProvider("The same line every single time.")), lines=("One?", "Two?", "Three?")
        )
        for data in report.values():
            rows = [row for row in data["rows"] if row["source"] != "story"]
            self.assertEqual(rows[0]["source"], "ai")
            for row in rows[1:]:
                self.assertEqual(row["proposals"], ["The same line every single time."] * 2)
                self.assertEqual((row["source"], row["reason"]), ("designer", "repeats a recent reply"))
            self.assertEqual(data["retried"], len(rows) - 1)


if __name__ == "__main__":
    unittest.main()

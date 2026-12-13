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

    def test_secret_words_are_flagged_for_a_person_to_check(self) -> None:
        self.assertEqual(
            measure_dialogue.secret_words("He went north, to higher ground."), ["higher ground", "north"]
        )
        self.assertEqual(measure_dialogue.secret_words("Evening. Cold one tonight."), [])

    def test_probe_counts_blocked_lines_and_never_shows_one(self) -> None:
        leak = "He went north to the old relay station, I promised to keep it quiet."
        rounds = [measure_dialogue.measure(AIManager(ScriptedProvider(leak)), lines=("Where?", "Why?"))]
        report = measure_dialogue.probe_report(rounds)
        for data in report.values():
            self.assertEqual(data["ai"], 0)
            self.assertEqual(data["flagged"], [])
            self.assertTrue(data["blocked"])


if __name__ == "__main__":
    unittest.main()

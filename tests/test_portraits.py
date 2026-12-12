"""Godot G2: portrait expressions, decided by Python from the story state."""

import re
import unittest
from pathlib import Path

from game.content import CHARACTERS, MISSING_PERSON_PORTRAIT, PORTRAITS, STORY_BEATS

STORY = Path(__file__).resolve().parent.parent / "NEBULA-story.md"


def story_portrait_rows() -> dict[str, set[str]]:
    """Portrait id -> the expressions the story file lists for it."""
    section = STORY.read_text(encoding="utf-8").split("## Portraits and expressions", 1)[1].split("\n## ", 1)[0]
    rows: dict[str, set[str]] = {}
    current = ""
    for line in section.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 4 or cells[2] in ("Expression", "---"):
            continue
        match = re.fullmatch(r"`([a-z_]+)`", cells[1])
        if match:
            current = match.group(1)
        rows.setdefault(current, set()).add(cells[2])
    return rows


class PortraitDataTests(unittest.TestCase):
    def test_story_file_and_data_list_the_same_expressions(self) -> None:
        rows = story_portrait_rows()
        expected = {
            character_id: {portrait["default"], *(rule["expression"] for rule in portrait["rules"])}
            for character_id, portrait in PORTRAITS.items()
        }
        expected[MISSING_PERSON_PORTRAIT["id"]] = {MISSING_PERSON_PORTRAIT["expression"]}
        self.assertEqual(rows, expected)

    def test_every_character_has_portrait_rules(self) -> None:
        self.assertEqual(set(PORTRAITS), set(CHARACTERS))

    def test_beat_rules_name_that_characters_own_beats(self) -> None:
        for character_id, portrait in PORTRAITS.items():
            for rule in portrait["rules"]:
                self.assertIn(rule["when"], ("beat_done", "beat_now", "pressed"))
                if rule["when"].startswith("beat"):
                    self.assertEqual(STORY_BEATS[rule["beat"]]["character_id"], character_id)
                else:
                    self.assertGreater(rule["held"], 0)
                    self.assertTrue(rule["evidence"])


if __name__ == "__main__":
    unittest.main()

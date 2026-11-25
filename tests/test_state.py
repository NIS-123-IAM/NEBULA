"""Basic game-state, action validation, and persistence tests."""

import json
import tempfile
import unittest
from pathlib import Path

from game.engine import process_action
from game.state import new_game_state
from game.state_store import SCHEMA_VERSION, load_game, save_game


class GameStateTests(unittest.TestCase):
    def test_valid_move_changes_location_and_records_action(self) -> None:
        state = new_game_state()
        result = process_action("go to the clinic", state)
        self.assertTrue(result.accepted)
        self.assertEqual(state.player_location, "clinic")
        self.assertEqual(state.action_history, [result])

    def test_invalid_move_does_not_change_world_but_is_recorded(self) -> None:
        state = new_game_state()
        result = process_action("go to the observatory", state)
        self.assertFalse(result.accepted)
        self.assertEqual(state.player_location, "town_square")
        self.assertEqual(state.discovered_clues, [])
        self.assertEqual(state.action_history, [result])

    def test_valid_investigation_discovers_clue(self) -> None:
        state = new_game_state()
        result = process_action("investigate", state)
        self.assertTrue(result.accepted)
        self.assertEqual(state.discovered_clues, ["square_notice"])

    def test_repeated_investigation_is_rejected_and_recorded(self) -> None:
        state = new_game_state()
        process_action("investigate", state)
        result = process_action("investigate", state)
        self.assertFalse(result.accepted)
        self.assertEqual(len(state.action_history), 2)
        self.assertEqual(state.discovered_clues, ["square_notice"])

    def test_save_and_load_round_trip_includes_schema_version(self) -> None:
        state = new_game_state()
        process_action("investigate", state)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "nested" / "save.json"
            save_game(state, path)
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(payload["schema_version"], SCHEMA_VERSION)
            self.assertEqual(load_game(path).to_dict(), state.to_dict())

    def test_load_rejects_unsupported_schema_version(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "save.json"
            path.write_text(json.dumps({"schema_version": 999, "state": {}}), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_game(path)


if __name__ == "__main__":
    unittest.main()

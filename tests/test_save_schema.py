"""Strict schema 3 loading, clean migration, and read-only loading (Part F)."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import main
from game.engine import process_action
from game.state import new_game_state
from game.state_store import V3_ONLY_FIELDS, V3_REQUIRED_FIELDS, load_game, save_game


def played_state():
    """A state with events, knowledge and memories for every kind of record."""
    state = new_game_state()
    process_action("investigate", state)
    process_action("talk to Mara", state)
    process_action("tell Mara about the square notice", state)
    return state


class SchemaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self.temp_dir.name) / "save.json"

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _write(self, payload) -> bytes:
        raw = json.dumps(payload, indent=2).encode("utf-8")
        self.path.write_bytes(raw)
        return raw

    def test_v3_save_missing_any_required_field_fails_clearly(self) -> None:
        for field in V3_REQUIRED_FIELDS:
            with self.subTest(field=field):
                data = played_state().to_dict()
                data.pop(field)
                raw = self._write({"schema_version": 3, "state": data})
                with self.assertRaisesRegex(ValueError, f"missing required field.*{field}"):
                    load_game(self.path)
                self.assertEqual(self.path.read_bytes(), raw)

    def test_v3_save_with_wrongly_typed_field_fails_clearly(self) -> None:
        data = played_state().to_dict()
        data["character_memories"] = []
        self._write({"schema_version": 3, "state": data})
        with self.assertRaisesRegex(ValueError, "character_memories \\(expected dict\\)"):
            load_game(self.path)

    def test_older_saves_ignore_v3_only_fields(self) -> None:
        donor = played_state().to_dict()
        for version in (1, 2):
            with self.subTest(version=version):
                state = new_game_state()
                process_action("go to the clinic", state)
                data = state.to_dict()
                if version == 1:
                    data.pop("event_history")
                for field in V3_ONLY_FIELDS:
                    data[field] = donor[field]
                raw = self._write({"schema_version": version, "state": data})
                loaded = load_game(self.path)
                self.assertEqual(loaded.knowledge_items, ())
                self.assertEqual(loaded.player_knowledge_ids, [])
                self.assertEqual(loaded.character_memories.to_dict(),
                                 new_game_state().character_memories.to_dict())
                self.assertEqual(loaded.player_location, "clinic")
                self.assertEqual(self.path.read_bytes(), raw)

    def test_loading_never_rewrites_the_save(self) -> None:
        for version in (1, 2, 3):
            with self.subTest(version=version):
                data = played_state().to_dict()
                if version < 3:
                    for field in V3_ONLY_FIELDS:
                        data.pop(field)
                if version == 1:
                    data.pop("event_history")
                raw = self._write({"schema_version": version, "state": data})
                mtime = self.path.stat().st_mtime_ns
                load_game(self.path)
                self.assertEqual(self.path.read_bytes(), raw)
                self.assertEqual(self.path.stat().st_mtime_ns, mtime)
                self.assertEqual(sorted(p.name for p in Path(self.temp_dir.name).iterdir()), ["save.json"])

    def test_duplicate_memories_are_rejected_on_load(self) -> None:
        data = played_state().to_dict()
        memory = data["character_memories"]["mara_vale"][0]
        cases = {
            "same memory twice": dict(memory),
            "same knowledge twice": {**memory, "memory_id": "another-memory-id"},
        }
        for name, duplicate in cases.items():
            with self.subTest(case=name):
                tampered = json.loads(json.dumps(data))
                tampered["character_memories"]["mara_vale"].append(duplicate)
                self._write({"schema_version": 3, "state": tampered})
                with self.assertRaisesRegex(ValueError, "Duplicate memory"):
                    load_game(self.path)

    def test_dangling_memory_references_are_rejected_on_load(self) -> None:
        for field in ("knowledge_id", "event_id", "source_event_id"):
            with self.subTest(field=field):
                data = played_state().to_dict()
                data["character_memories"]["mara_vale"][0][field] = "does-not-exist"
                self._write({"schema_version": 3, "state": data})
                with self.assertRaises(ValueError):
                    load_game(self.path)

    def test_valid_v3_save_round_trips(self) -> None:
        state = played_state()
        save_game(state, self.path)
        self.assertEqual(load_game(self.path).to_dict(), state.to_dict())


class UnreadableSaveTests(unittest.TestCase):
    def test_main_exits_without_touching_an_unreadable_save(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "game_state.json"
            data = played_state().to_dict()
            data.pop("character_memories")
            raw = json.dumps({"schema_version": 3, "state": data}).encode("utf-8")
            path.write_bytes(raw)
            output = io.StringIO()
            with patch.object(main, "SAVE_PATH", path), \
                    patch.object(main, "setup_ai", side_effect=AssertionError("must not start")), \
                    patch("builtins.input", side_effect=AssertionError("must not prompt")), \
                    contextlib.redirect_stdout(output):
                with self.assertRaises(SystemExit) as exit_info:
                    main.main()
            self.assertEqual(exit_info.exception.code, 1)
            self.assertIn("missing required field(s): character_memories", output.getvalue())
            self.assertIn("It has not been changed", output.getvalue())
            self.assertEqual(path.read_bytes(), raw)
            # Only the save and the process lock file (which holds no game data) are there.
            self.assertEqual(
                sorted(p.name for p in Path(temp_dir).iterdir()),
                ["game_state.json", "game_state.json.lock"],
            )


if __name__ == "__main__":
    unittest.main()

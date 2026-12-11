"""Persistent event history, validation, immutability, and engine integration tests."""

import json
import tempfile
import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from game.ai.contracts import ActionProposal, Interpretation
from game.engine import apply_action, process_action
from game.models import Action, DuplicateEventError, EventHistory, GameEvent, GameState
from game.state import complete_event, create_event, new_game_state, record_event
from game.state_store import SCHEMA_VERSION, load_game, save_game


def make_event(
    event_id: str = "event-1",
    sequence_number: int = 1,
    **overrides,
) -> GameEvent:
    fields = {
        "event_id": event_id,
        "sequence_number": sequence_number,
        "event_type": "player_moved",
        "description": "The player moved to the clinic.",
        "occurred_at": datetime(2025, 1, 1, tzinfo=timezone.utc),
        "location_id": "clinic",
        "details": {"from_location_id": "town_square", "to_location_id": "clinic"},
    }
    fields.update(overrides)
    return GameEvent(**fields)


class EventModelTests(unittest.TestCase):
    def test_game_state_event_history_cannot_be_replaced_through_public_field(self) -> None:
        state = new_game_state()
        with self.assertRaises(AttributeError):
            state.event_history = EventHistory()

    def test_event_history_has_no_public_mutation_or_removal_api(self) -> None:
        history = EventHistory([make_event()])
        self.assertFalse(hasattr(history, "clear"))
        self.assertFalse(hasattr(history, "remove"))
        with self.assertRaises(AttributeError):
            history.events
        with self.assertRaises(AttributeError):
            history.snapshot().append(make_event("e2", 2))

    def test_event_validation_requires_utc_aware_timestamp_and_valid_sequence(self) -> None:
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            make_event(occurred_at=datetime(2025, 1, 1))
        with self.assertRaisesRegex(ValueError, "positive integer"):
            make_event(sequence_number=True)
        event = make_event(occurred_at=datetime(2025, 1, 1, tzinfo=timezone(timedelta(hours=2))))
        self.assertEqual(event.occurred_at.utcoffset(), timedelta(0))

    def test_details_are_deeply_defensive_and_immutable(self) -> None:
        source = {"nested": {"items": ["first", {"key": "original"}]}}
        event = make_event(details=source)
        source["nested"]["items"][1]["key"] = "changed"
        source["nested"]["items"].append("extra")
        self.assertEqual(event.details["nested"]["items"][1]["key"], "original")
        self.assertEqual(len(event.details["nested"]["items"]), 2)
        with self.assertRaises(TypeError):
            event.details["nested"]["new"] = "blocked"
        with self.assertRaises(TypeError):
            event.details["nested"]["items"][1]["key"] = "blocked"
        with self.assertRaises(FrozenInstanceError):
            event.description = "rewritten"
        exported = event.to_dict()
        exported["details"]["nested"]["items"][1]["key"] = "changed export"
        self.assertEqual(event.details["nested"]["items"][1]["key"], "original")

    def test_event_history_rejects_duplicate_ids_sequences_and_dedupe_keys(self) -> None:
        history = EventHistory([make_event(dedupe_key="clue_discovered:clinic_log")])
        with self.assertRaises(DuplicateEventError):
            history.append(make_event(event_id="event-1", sequence_number=2))
        with self.assertRaises(DuplicateEventError):
            history.append(make_event(event_id="event-2", sequence_number=1))
        with self.assertRaises(DuplicateEventError):
            history.append(make_event(
                event_id="event-3", sequence_number=2, dedupe_key="clue_discovered:clinic_log"
            ))
        self.assertEqual(len(history.snapshot()), 1)

    def test_event_history_is_chronological_by_sequence_and_snapshots_are_immutable(self) -> None:
        later = make_event(event_id="e2", sequence_number=2,
                           occurred_at=datetime(2024, 1, 1, tzinfo=timezone.utc))
        earlier = make_event(event_id="e1", sequence_number=1,
                             occurred_at=datetime(2025, 1, 1, tzinfo=timezone.utc))
        history = EventHistory([earlier, later])
        snapshot = history.snapshot()
        self.assertEqual([event.sequence_number for event in snapshot], [1, 2])
        # Sequence numbers define order even if wall-clock metadata moves backward.
        self.assertGreater(snapshot[0].occurred_at, snapshot[1].occurred_at)
        with self.assertRaises(AttributeError):
            snapshot.append(make_event("e3", 3))
        with self.assertRaises(ValueError):
            EventHistory([later, earlier])

    def test_event_history_filters_are_read_only(self) -> None:
        start = datetime(2025, 1, 1, tzinfo=timezone.utc)
        first = make_event(
            "e1", 1, event_type="character_conversation", character_ids=("sami_reed",),
            witness_ids=("sami_reed",), knowledge_recipients=("sami_reed",),
            occurred_at=start, location_id="clinic",
        )
        second = make_event("e2", 2, occurred_at=start + timedelta(days=1), location_id="observatory")
        history = EventHistory([first, second])
        matches = history.filter(
            event_type="character_conversation",
            character_id="sami_reed",
            location_id="clinic",
            since=start,
            until=start + timedelta(hours=1),
        )
        self.assertEqual(matches, (first,))
        self.assertEqual(first.witness_ids, ("sami_reed",))
        self.assertEqual(first.knowledge_recipients, ("sami_reed",))
        self.assertEqual(len(history.snapshot()), 2)
        with self.assertRaises(ValueError):
            history.filter(since=datetime(2025, 1, 1))

    def test_history_rejects_unknown_world_references(self) -> None:
        history = EventHistory()
        with self.assertRaisesRegex(ValueError, "location"):
            history.append(make_event(location_id="not_a_location"))
        with self.assertRaisesRegex(ValueError, "character"):
            history.append(make_event(character_ids=("not_a_character",)))
        self.assertEqual(history.snapshot(), ())


class EventPersistenceTests(unittest.TestCase):
    def test_event_history_save_load_round_trip_and_schema_three(self) -> None:
        state = new_game_state()
        process_action("go to the clinic", state)
        process_action("talk to Sami", state)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "save.json"
            save_game(state, path)
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["schema_version"], SCHEMA_VERSION)
            self.assertEqual(SCHEMA_VERSION, 4)  # Milestone 3.3 story events
            loaded = load_game(path)
            self.assertEqual(loaded.to_dict(), state.to_dict())
            self.assertEqual(
                [event.event_type for event in loaded.event_history.snapshot()],
                ["player_moved", "character_conversation"],
            )

    def test_version_one_migrates_in_memory_without_rewriting_file(self) -> None:
        legacy = {
            "schema_version": 1,
            "state": {
                "player_location": "clinic",
                "discovered_clues": ["square_notice"],
                "completed_events": ["old_event_id"],
                "action_history": [{
                    "raw_text": "go to clinic", "kind": "move", "target": "clinic",
                    "accepted": True, "reason": "ok", "response": "moved",
                }],
            },
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "legacy.json"
            original_bytes = json.dumps(legacy, indent=2).encode("utf-8")
            path.write_bytes(original_bytes)
            loaded = load_game(path)
            self.assertEqual(path.read_bytes(), original_bytes)
            self.assertEqual(loaded.player_location, "clinic")
            self.assertEqual(loaded.discovered_clues, ["square_notice"])
            self.assertEqual(loaded.completed_events, ["old_event_id"])
            self.assertEqual(len(loaded.action_history), 1)
            self.assertEqual(loaded.event_history.snapshot(), ())
            save_game(loaded, path)
            migrated = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(migrated["schema_version"], 4)
            self.assertEqual(migrated["state"]["completed_events"], ["old_event_id"])
            self.assertEqual(migrated["state"]["event_history"], [])

    def test_failed_atomic_replace_preserves_existing_save(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "save.json"
            path.write_text('{"previous":"save"}', encoding="utf-8")
            with patch("game.state_store.os.replace", side_effect=OSError("replace failed")):
                with self.assertRaisesRegex(OSError, "replace failed"):
                    save_game(new_game_state(), path)
            self.assertEqual(path.read_text(encoding="utf-8"), '{"previous":"save"}')
            self.assertEqual(list(Path(temp_dir).glob("*.tmp")), [])

    def test_schema_versions_require_exact_integer_type(self) -> None:
        for invalid_version in (True, False, 1.0, 2.0, "1", None):
            with self.subTest(schema_version=invalid_version), tempfile.TemporaryDirectory() as temp_dir:
                path = Path(temp_dir) / "bad-version.json"
                path.write_text(
                    json.dumps({"schema_version": invalid_version, "state": {}}),
                    encoding="utf-8",
                )
                with self.assertRaisesRegex(ValueError, "Unsupported save schema"):
                    load_game(path)

    def test_schema_versions_one_and_two_are_accepted(self) -> None:
        for version in (1, 2):
            with self.subTest(schema_version=version), tempfile.TemporaryDirectory() as temp_dir:
                path = Path(temp_dir) / "valid-version.json"
                path.write_text(
                    json.dumps({"schema_version": version, "state": {"player_location": "clinic"}}),
                    encoding="utf-8",
                )
                self.assertEqual(load_game(path).player_location, "clinic")


class EventEngineTests(unittest.TestCase):
    def test_direct_movement_is_transactional_when_event_creation_fails(self) -> None:
        state = new_game_state()
        action = Action("go to the clinic", "move", "clinic")
        with patch("game.engine.create_event", side_effect=RuntimeError("creation failed")):
            with self.assertRaisesRegex(RuntimeError, "creation failed"):
                apply_action(action, state)
        self.assertEqual(state.player_location, "town_square")
        self.assertEqual(state.event_history.snapshot(), ())

    def test_direct_clue_discovery_is_transactional_when_recording_fails(self) -> None:
        state = new_game_state()
        action = Action("investigate", "investigate")
        with patch("game.engine.record_event", side_effect=RuntimeError("recording failed")):
            with self.assertRaisesRegex(RuntimeError, "recording failed"):
                apply_action(action, state)
        self.assertEqual(state.discovered_clues, [])
        self.assertEqual(state.event_history.snapshot(), ())

    def test_valid_actions_create_events_with_limited_knowledge(self) -> None:
        state = new_game_state()
        move = process_action("go to the clinic", state)
        talk = process_action("talk to Sami", state)
        clue = process_action("investigate", state)
        self.assertTrue(move.accepted and talk.accepted and clue.accepted)
        events = state.event_history.snapshot()
        self.assertEqual(
            [event.event_type for event in events],
            ["player_moved", "character_conversation", "clue_discovered"],
        )
        self.assertEqual([event.sequence_number for event in events], [1, 2, 3])
        self.assertEqual(events[0].location_id, "clinic")
        self.assertEqual(events[0].knowledge_recipients, ())
        self.assertEqual(events[1].character_ids, ("sami_reed",))
        self.assertEqual(events[1].knowledge_recipients, ("sami_reed",))
        self.assertEqual(events[1].witness_ids, ())
        self.assertEqual(events[2].details["clue_id"], "clinic_log")
        self.assertEqual(events[2].knowledge_recipients, ())

    def test_one_time_events_are_not_duplicated(self) -> None:
        state = new_game_state()
        process_action("investigate", state)
        first_history = state.event_history.snapshot()
        duplicate = create_event(
            state,
            event_type="clue_discovered",
            description="Duplicate clue.",
            location_id="town_square",
            details={"clue_id": "square_notice"},
            dedupe_key="clue_discovered:square_notice",
        )
        with self.assertRaises(DuplicateEventError):
            record_event(state, duplicate)
        complete_event(state, "fixed_event")
        complete_event(state, "fixed_event")
        self.assertEqual(len(state.event_history.snapshot()), len(first_history) + 1)
        self.assertEqual(state.completed_events, ["fixed_event"])

    def test_completed_event_preserves_explicit_participants_and_recipients(self) -> None:
        state = new_game_state()
        complete_event(
            state,
            "power_restored",
            description="The clinic's generator was restored.",
            character_ids=("sami_reed",),
            location_id="clinic",
            witness_ids=(),
            knowledge_recipients=("sami_reed",),
            details={"method": "manual_restart"},
        )
        event = state.event_history.snapshot()[0]
        self.assertEqual(event.event_type, "event_completed")
        self.assertEqual(event.character_ids, ("sami_reed",))
        self.assertEqual(event.location_id, "clinic")
        self.assertEqual(event.knowledge_recipients, ("sami_reed",))
        self.assertEqual(event.details["completed_event_id"], "power_restored")
        self.assertEqual(event.details["method"], "manual_restart")

    def test_invalid_compound_action_commits_no_world_changes_or_events(self) -> None:
        class Manager:
            def interpret(self, request):
                return Interpretation("action", "unknown", actions=(
                    ActionProposal("move", "clinic"),
                    ActionProposal("talk", "orin_bell"),
                ))

        state = new_game_state()
        record = process_action("Enter clinic then talk to Orin", state, Manager())
        self.assertFalse(record.accepted)
        self.assertEqual(state.player_location, "town_square")
        self.assertEqual(state.discovered_clues, [])
        self.assertEqual(state.event_history.snapshot(), ())
        self.assertEqual(state.action_history, [record])

    def test_valid_compound_action_records_events_in_step_order(self) -> None:
        class Manager:
            def interpret(self, request):
                return Interpretation("action", "unknown", actions=(
                    ActionProposal("move", "clinic"),
                    ActionProposal("investigate"),
                ))

        state = new_game_state()
        record = process_action("Enter clinic and investigate", state, Manager())
        self.assertTrue(record.accepted)
        self.assertEqual(state.player_location, "clinic")
        self.assertEqual(state.discovered_clues, ["clinic_log"])
        events = state.event_history.snapshot()
        self.assertEqual([event.sequence_number for event in events], [1, 2])
        self.assertEqual([event.event_type for event in events], ["player_moved", "clue_discovered"])


if __name__ == "__main__":
    unittest.main()

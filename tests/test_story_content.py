"""Milestone 3.3 Part A: story content as data, recorded through validated events."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from game.content import CHARACTERS, LOCATIONS, STORY_BEATS
from game.engine import _ai_request, process_action, record_story_beat, shortest_route
from game.knowledge import KnowledgeItem, check_knowledge_source
from game.state import new_game_state
from game.state_store import SCHEMA_VERSION, load_game, save_game
from game.story import beat_happened, is_location_open, open_connections, unlock_path

LOCKED = {location_id for location_id, location in LOCATIONS.items() if location.get("locked")}
DETAILS = {
    location_id: location["details"]
    for location_id, location in LOCATIONS.items()
    if location["details"]
}
UNLOCKING_BEATS = {beat_id: beat for beat_id, beat in STORY_BEATS.items() if beat.get("unlocks")}


def state_at(location_id: str):
    state = new_game_state()
    state.player_location = location_id
    return state


def neighbours_of(location_id: str) -> list[str]:
    return [other for other, location in LOCATIONS.items() if location_id in location["connections"]]


def ai_context(state) -> dict:
    return json.loads(_ai_request("look around", state).context_json)


def event_by_id(state, event_id: str):
    return next(event for event in state.event_history.snapshot() if event.event_id == event_id)


def detail_facts(state, detail_id: str) -> list:
    return [item for item in state.knowledge_items if item.kind == "fact" and item.label == detail_id]


class LockedLocationTests(unittest.TestCase):
    def test_story_defines_a_locked_location_with_a_message(self) -> None:
        self.assertTrue(LOCKED)
        for location_id in LOCKED:
            self.assertTrue(LOCATIONS[location_id]["locked_message"])

    def test_moving_to_a_locked_location_gives_its_message_and_changes_nothing(self) -> None:
        for location_id in LOCKED:
            for origin in neighbours_of(location_id):
                state = state_at(origin)
                events = len(state.event_history.snapshot())
                record = process_action(f"go to {LOCATIONS[location_id]['name']}", state)
                self.assertFalse(record.accepted)
                self.assertEqual(record.response, LOCATIONS[location_id]["locked_message"])
                self.assertEqual(state.player_location, origin)
                self.assertEqual(len(state.event_history.snapshot()), events)

    def test_locked_location_is_hidden_from_routes_connections_and_ai_context(self) -> None:
        for location_id in LOCKED:
            state = new_game_state()
            self.assertFalse(is_location_open(state, location_id))
            for origin in LOCATIONS:
                self.assertNotIn(location_id, open_connections(state, origin))
                if origin != location_id:
                    self.assertIsNone(shortest_route(origin, location_id, state))
            listed = [entry["id"] for entry in ai_context(state)["locations"]]
            self.assertNotIn(location_id, listed)

    def test_every_unlocking_beat_opens_its_location_once_with_its_path(self) -> None:
        for beat_id, beat in UNLOCKING_BEATS.items():
            location_id = beat["unlocks"]
            origin = neighbours_of(location_id)[0]
            state = state_at(origin)
            record_story_beat(state, beat_id)
            record_story_beat(state, beat_id)
            unlocks = [
                event for event in state.event_history.snapshot()
                if event.event_type == "location_unlocked"
            ]
            self.assertEqual(len(unlocks), 1)
            self.assertEqual(unlocks[0].details["location_id"], location_id)
            self.assertEqual(unlock_path(state, location_id), beat["path"])
            self.assertIn(location_id, open_connections(state, origin))
            listed = [entry["id"] for entry in ai_context(state)["locations"]]
            self.assertIn(location_id, listed)
            record = process_action(f"go to {LOCATIONS[location_id]['name']}", state)
            self.assertTrue(record.accepted)
            self.assertEqual(state.player_location, location_id)

    def test_second_unlocking_beat_keeps_the_first_path(self) -> None:
        by_location: dict[str, list[str]] = {}
        for beat_id, beat in UNLOCKING_BEATS.items():
            by_location.setdefault(beat["unlocks"], []).append(beat_id)
        for location_id, beat_ids in by_location.items():
            for first in beat_ids:
                state = new_game_state()
                record_story_beat(state, first)
                for other in beat_ids:
                    record_story_beat(state, other)
                self.assertEqual(unlock_path(state, location_id), STORY_BEATS[first]["path"])
                self.assertTrue(all(beat_happened(state, beat_id) for beat_id in beat_ids))

    def test_investigating_a_location_without_a_clue_finds_nothing(self) -> None:
        for location_id, location in LOCATIONS.items():
            if location["clue_id"] is not None:
                continue
            state = state_at(location_id)
            record = process_action("investigate", state)
            self.assertFalse(record.accepted)
            self.assertEqual(record.response, "There's nothing more to find here.")
            self.assertEqual(tuple(state.knowledge_items), ())


class LookDetailTests(unittest.TestCase):
    def test_look_around_discovers_each_detail_once(self) -> None:
        for location_id, details in DETAILS.items():
            state = state_at(location_id)
            first = process_action("look around", state)
            for detail in details:
                self.assertIn(detail["text"], first.response)
            process_action("look around", state)
            for detail in details:
                facts = detail_facts(state, detail["id"])
                self.assertEqual(len(facts), 1)
                self.assertTrue(state.player_knows(facts[0].knowledge_id))
                self.assertIn(detail["id"], state.discovered_clues)
                event = event_by_id(state, facts[0].event_id)
                self.assertEqual(event.event_type, "clue_discovered")
                self.assertEqual(event.details["clue_id"], detail["id"])

    def test_question_form_look_shows_the_place_without_discovering_details(self) -> None:
        for location_id, details in DETAILS.items():
            state = state_at(location_id)
            events = len(state.event_history.snapshot())
            record = process_action("where am I?", state)
            self.assertIn(LOCATIONS[location_id]["description"], record.response)
            for detail in details:
                self.assertNotIn(detail["text"], record.response)
                self.assertEqual(detail_facts(state, detail["id"]), [])
            self.assertEqual(len(state.event_history.snapshot()), events)

    def test_known_details_reach_the_ai_context(self) -> None:
        for location_id, details in DETAILS.items():
            state = state_at(location_id)
            process_action("look around", state)
            known = ai_context(state)["discovered_clues"]
            for detail in details:
                self.assertIn(detail["id"], known)


class TestimonyProvenanceTests(unittest.TestCase):
    def test_each_beat_becomes_a_claim_by_its_speaker_with_provenance(self) -> None:
        for beat_id, beat in STORY_BEATS.items():
            state = new_game_state()
            knowledge_id = record_story_beat(state, beat_id)
            item = state._knowledge_base.get(knowledge_id)
            self.assertEqual(item.kind, "claim")
            self.assertEqual(item.label, beat["label"])
            self.assertEqual(item.content, beat["text"])
            self.assertEqual(item.source_character_id, beat["character_id"])
            self.assertTrue(state.player_knows(knowledge_id))
            event = event_by_id(state, item.event_id)
            self.assertEqual(event.event_type, "story_beat")
            self.assertEqual(event.character_ids, (beat["character_id"],))
            self.assertEqual(event.details["beat_id"], beat_id)
            memories = state.character_memories.for_character(beat["character_id"])
            self.assertEqual([memory.knowledge_id for memory in memories], [knowledge_id])
            self.assertEqual(memories[0].learning_method, "participated")
            for other in CHARACTERS:
                if other != beat["character_id"]:
                    self.assertEqual(state.character_memories.for_character(other), ())

    def test_repeated_beat_records_nothing_new(self) -> None:
        for beat_id in STORY_BEATS:
            state = new_game_state()
            record_story_beat(state, beat_id)
            snapshot = state.to_dict()
            self.assertIsNone(record_story_beat(state, beat_id))
            self.assertEqual(state.to_dict(), snapshot)

    def test_story_beat_supports_only_its_speakers_claim(self) -> None:
        for beat_id, beat in STORY_BEATS.items():
            state = new_game_state()
            knowledge_id = record_story_beat(state, beat_id)
            item = state._knowledge_base.get(knowledge_id)
            event = event_by_id(state, item.event_id)
            check_knowledge_source(item, event)
            for other in CHARACTERS:
                if other == beat["character_id"]:
                    continue
                forged = KnowledgeItem(**{**item.to_dict(), "source_character_id": other})
                with self.assertRaisesRegex(ValueError, "story beat"):
                    check_knowledge_source(forged, event)
            as_fact = KnowledgeItem(**{**item.to_dict(), "kind": "fact"})
            with self.assertRaisesRegex(ValueError, "story beat"):
                check_knowledge_source(as_fact, event)

    def test_unlock_events_cannot_be_a_knowledge_source(self) -> None:
        for beat_id in UNLOCKING_BEATS:
            state = new_game_state()
            knowledge_id = record_story_beat(state, beat_id)
            item = state._knowledge_base.get(knowledge_id)
            unlock = next(
                event for event in state.event_history.snapshot()
                if event.event_type == "location_unlocked"
            )
            forged = KnowledgeItem(**{**item.to_dict(), "event_id": unlock.event_id})
            with self.assertRaisesRegex(ValueError, "cannot be the source"):
                check_knowledge_source(forged, unlock)

    def test_talk_reuses_a_statement_recorded_with_older_wording(self) -> None:
        for character_id, character in CHARACTERS.items():
            state = state_at(character["location"])
            with patch.dict(character, {"dialogue": "Older wording from an earlier version."}):
                process_action(f"talk to {character['name']}", state)
            process_action(f"talk to {character['name']}", state)
            statements = [
                item for item in state.knowledge_items
                if item.label == f"{character['name']}'s statement"
            ]
            self.assertEqual(len(statements), 1)
            statement_memories = [
                memory for memory in state.character_memories.for_character(character_id)
                if memory.knowledge_id == statements[0].knowledge_id
            ]
            self.assertEqual(len(statement_memories), 1)


class SaveVersionTests(unittest.TestCase):
    def test_schema_version_is_four_and_story_progress_round_trips(self) -> None:
        self.assertEqual(SCHEMA_VERSION, 4)
        state = new_game_state()
        for beat_id in STORY_BEATS:
            record_story_beat(state, beat_id)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(state, path)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["schema_version"], 4)
            loaded = load_game(path)
        self.assertEqual(loaded.to_dict(), state.to_dict())
        for beat_id, beat in UNLOCKING_BEATS.items():
            self.assertTrue(beat_happened(loaded, beat_id))
            self.assertTrue(is_location_open(loaded, beat["unlocks"]))

    def test_version_three_save_loads_without_rewriting_the_file(self) -> None:
        state = state_at("clinic")
        process_action("investigate", state)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "old.json"
            save_game(state, path)
            payload = json.loads(path.read_text(encoding="utf-8"))
            payload["schema_version"] = 3
            path.write_text(json.dumps(payload), encoding="utf-8")
            before = hashlib.sha256(path.read_bytes()).hexdigest()
            loaded = load_game(path)
            after = hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertEqual(before, after)
        self.assertEqual(loaded.to_dict(), state.to_dict())
        for location_id in LOCKED:
            self.assertFalse(is_location_open(loaded, location_id))

    def test_version_three_and_four_saves_are_loaded_strictly(self) -> None:
        for version in (3, 4):
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "bad.json"
                save_game(new_game_state(), path)
                payload = json.loads(path.read_text(encoding="utf-8"))
                payload["schema_version"] = version
                del payload["state"]["knowledge_items"]
                path.write_text(json.dumps(payload), encoding="utf-8")
                with self.assertRaises(ValueError) as caught:
                    load_game(path)
                self.assertIn(str(version), str(caught.exception))

    def test_unknown_future_version_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "future.json"
            save_game(new_game_state(), path)
            payload = json.loads(path.read_text(encoding="utf-8"))
            payload["schema_version"] = 5
            path.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "expected 1, 2, 3 or 4"):
                load_game(path)


if __name__ == "__main__":
    unittest.main()

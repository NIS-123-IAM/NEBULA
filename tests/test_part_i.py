"""Legacy discovered clues can still be learned (I1); shares name the item (I2)."""

import json
import tempfile
import unittest
from pathlib import Path

from game.content import CHARACTERS
from tests.content_sets import SEARCHABLE
from game.engine import _ai_request, process_action
from game.state import new_game_state
from game.state_store import load_game, save_game

SEARCHED = "You have already searched this location thoroughly."


def legacy_state(location_id: str):
    """Like a pre-3.2 save: every clue listed as discovered, none known."""
    state = new_game_state()
    state.discovered_clues = [location["clue_id"] for location in SEARCHABLE.values()]
    state.player_location = location_id
    return state


def clue_items(state, clue_id: str) -> list:
    return [item for item in state.knowledge_items if item.label == clue_id]


def discovery_events(state, clue_id: str) -> list:
    return [
        event for event in state.event_history.snapshot()
        if event.event_type == "clue_discovered" and event.details.get("clue_id") == clue_id
    ]


def short_name(clue_id: str) -> str:
    return clue_id.split("_")[-1]


class LegacyClueTests(unittest.TestCase):
    def test_investigating_teaches_a_legacy_clue_exactly_once(self) -> None:
        for location_id, location in SEARCHABLE.items():
            clue_id = location["clue_id"]
            with self.subTest(location=location_id):
                state = legacy_state(location_id)
                record = process_action("investigate", state)
                self.assertTrue(record.accepted, record.reason)
                self.assertEqual(record.response, location["clue_text"])
                items = clue_items(state, clue_id)
                self.assertEqual(len(items), 1)
                self.assertTrue(state.player_knows(items[0].knowledge_id))
                events = discovery_events(state, clue_id)
                self.assertEqual(len(events), 1)
                self.assertEqual(items[0].event_id, events[0].event_id)
                self.assertEqual(state.discovered_clues.count(clue_id), 1)

                again = process_action("investigate", state)
                self.assertFalse(again.accepted)
                self.assertEqual(again.response, SEARCHED)
                self.assertEqual(len(clue_items(state, clue_id)), 1)
                self.assertEqual(len(discovery_events(state, clue_id)), 1)

    def test_learned_legacy_clue_can_be_shared_by_short_name(self) -> None:
        for location_id, location in SEARCHABLE.items():
            clue_id = location["clue_id"]
            for character_id, character in CHARACTERS.items():
                with self.subTest(clue=clue_id, character=character_id):
                    state = legacy_state(location_id)
                    first = character["name"].split()[0]
                    state.player_location = character["location"]
                    before = process_action(f"tell {first} about the {short_name(clue_id)}", state)
                    self.assertFalse(before.accepted)

                    state.player_location = location_id
                    process_action("investigate", state)
                    state.player_location = character["location"]
                    record = process_action(f"tell {first} about the {short_name(clue_id)}", state)
                    self.assertTrue(record.accepted, record.reason)
                    # Milestone 3.3: a story beat may add the speaker's own claim.
                    memories = [
                        m for m in state.character_memories.for_character(character_id)
                        if m.learning_method == "informed"
                    ]
                    self.assertEqual([m.knowledge_id for m in memories],
                                     [clue_items(state, clue_id)[0].knowledge_id])

    def test_learned_legacy_clue_survives_save_and_load(self) -> None:
        state = legacy_state("town_square")
        process_action("investigate", state)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "save.json"
            save_game(state, path)
            self.assertEqual(load_game(path).to_dict(), state.to_dict())


class AIContextTests(unittest.TestCase):
    def test_ai_context_lists_only_clues_the_player_knows(self) -> None:
        for location_id, location in SEARCHABLE.items():
            with self.subTest(learned=location_id):
                state = legacy_state(location_id)
                process_action("investigate", state)
                context = json.loads(_ai_request("hello there", state).context_json)
                self.assertEqual(context["discovered_clues"], [location["clue_id"]])
                for other in SEARCHABLE.values():
                    if other["clue_id"] != location["clue_id"]:
                        self.assertNotIn(other["clue_id"], context["discovered_clues"])
                        self.assertNotIn(other["clue_id"], [k["label"] for k in context["player_knowledge"]])

    def test_ai_context_is_empty_for_a_legacy_state_with_nothing_learned(self) -> None:
        context = json.loads(_ai_request("hello there", legacy_state("town_square")).context_json)
        self.assertEqual(context["discovered_clues"], [])
        self.assertEqual(context["player_knowledge"], [])


class LegacySaveTests(unittest.TestCase):
    def _legacy_payload(self, version: int, with_discovery_events: bool) -> dict:
        source = new_game_state()
        for location_id in SEARCHABLE:
            source.player_location = location_id
            process_action("investigate", source)
        source.player_location = "town_square"
        data = source.to_dict()
        for field in ("knowledge_items", "player_knowledge_ids", "character_memories"):
            data.pop(field)
        if version == 1 or not with_discovery_events:
            data.pop("event_history")
        return {"schema_version": version, "state": data}

    def test_old_saves_with_discovered_clues_can_learn_them(self) -> None:
        cases = ((1, False), (2, False), (2, True))
        for version, with_events in cases:
            with self.subTest(version=version, with_discovery_events=with_events), \
                    tempfile.TemporaryDirectory() as temp_dir:
                path = Path(temp_dir) / "legacy.json"
                raw = json.dumps(self._legacy_payload(version, with_events)).encode("utf-8")
                path.write_bytes(raw)
                state = load_game(path)
                self.assertEqual(path.read_bytes(), raw)
                old_events = state.event_history.snapshot()
                self.assertEqual(state.player_knowledge_ids, [])

                for location_id, location in SEARCHABLE.items():
                    state.player_location = location_id
                    record = process_action("investigate", state)
                    self.assertTrue(record.accepted, record.reason)
                    self.assertEqual(len(clue_items(state, location["clue_id"])), 1)
                    self.assertEqual(process_action("investigate", state).response, SEARCHED)

                # Old history is kept as it was; learning only appends.
                self.assertEqual(state.event_history.snapshot()[:len(old_events)], old_events)
                self.assertEqual(len(state.player_knowledge_ids), len(SEARCHABLE))
                self.assertEqual(path.read_bytes(), raw)

                save_path = Path(temp_dir) / "resaved.json"
                save_game(state, save_path)
                self.assertEqual(load_game(save_path).to_dict(), state.to_dict())


class ShareConfirmationTests(unittest.TestCase):
    def test_confirmation_names_every_clue(self) -> None:
        for location_id, location in SEARCHABLE.items():
            clue_id = location["clue_id"]
            for character_id, character in CHARACTERS.items():
                with self.subTest(clue=clue_id, character=character_id):
                    state = new_game_state()
                    state.player_location = location_id
                    process_action("investigate", state)
                    state.player_location = character["location"]
                    record = process_action(
                        f"tell {character['name'].split()[0]} about the {clue_id.replace('_', ' ')}", state
                    )
                    # Milestone 3.3: story lines (a reaction, a confession) may follow.
                    self.assertEqual(
                        record.response.split("\n")[0],
                        f"You told {character['name']} about the {clue_id.replace('_', ' ')}.",
                    )

    def test_confirmation_names_a_claim_by_its_claimant(self) -> None:
        for claimant_id, claimant in CHARACTERS.items():
            for listener_id, listener in CHARACTERS.items():
                if listener_id == claimant_id:
                    continue
                with self.subTest(claimant=claimant_id, listener=listener_id):
                    state = new_game_state()
                    state.player_location = claimant["location"]
                    process_action(f"talk to {claimant['name']}", state)
                    state.player_location = listener["location"]
                    record = process_action(
                        f"tell {listener['name'].split()[0]} about the statement", state
                    )
                    self.assertTrue(record.accepted, record.reason)
                    self.assertEqual(
                        record.response,
                        f"You told {listener['name']} about {claimant['name']}'s statement.",
                    )


if __name__ == "__main__":
    unittest.main()

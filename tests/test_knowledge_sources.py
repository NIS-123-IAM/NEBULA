"""A knowledge item's source event must actually support it (Part E)."""

import json
import tempfile
import unittest
from pathlib import Path

from tests.content_sets import SEARCHABLE
from game.content import LOCATIONS
from game.engine import process_action, record_knowledge_event
from game.state import create_event, new_game_state
from game.state_store import load_game, save_game

CLUE_IDS = [location["clue_id"] for location in SEARCHABLE.values()]


def state_with_every_clue():
    state = new_game_state()
    for location_id in SEARCHABLE:
        state.player_location = location_id
        process_action("investigate", state)
    return state


class CreationTests(unittest.TestCase):
    def _assert_rejected(self, state, event, message, **item) -> None:
        before = state.to_dict()
        with self.assertRaisesRegex(ValueError, message):
            record_knowledge_event(state, event, **item)
        self.assertEqual(state.to_dict(), before)

    def test_movement_and_sharing_events_cannot_source_knowledge(self) -> None:
        for event_type in ("player_moved", "information_shared"):
            with self.subTest(event_type=event_type):
                state = new_game_state()
                event = create_event(state, event_type=event_type, description="Not a source.",
                                     location_id="town_square")
                self._assert_rejected(state, event, "cannot be the source",
                                      content="Invented fact.", kind="fact")

    def test_clue_item_must_come_from_its_own_discovery_event(self) -> None:
        for clue_id in CLUE_IDS:
            for other in CLUE_IDS:
                with self.subTest(clue=clue_id, labelled_as=other):
                    state = new_game_state()
                    event = create_event(state, event_type="clue_discovered",
                                         description="A clue was found.",
                                         details={"clue_id": clue_id})
                    if other == clue_id:
                        record_knowledge_event(state, event, content="Clue.", kind="fact", label=other)
                    else:
                        self._assert_rejected(state, event, "Clue|clue discovery",
                                              content="Clue.", kind="fact", label=other)
            with self.subTest(clue=clue_id, source="event_completed"):
                state = new_game_state()
                event = create_event(state, event_type="event_completed", description="Generic.")
                self._assert_rejected(state, event, "must come from its discovery event",
                                      content="Clue.", kind="fact", label=clue_id)

    def test_conversation_supports_only_a_claim_by_a_participant(self) -> None:
        state = new_game_state()
        event = create_event(state, event_type="character_conversation", description="Talk.",
                             character_ids=("mara_vale",), location_id="town_square")
        self._assert_rejected(state, event, "conversation", content="Hearsay.", kind="claim",
                              source_character_id="sami_reed")
        self._assert_rejected(state, event, "conversation", content="Fact.", kind="fact",
                              source_character_id="mara_vale")

    def test_correction_requires_an_information_corrected_event(self) -> None:
        state = new_game_state()
        process_action("go to the clinic", state)
        process_action("talk to Sami", state)
        original = state.player_knowledge_ids[0]
        wrong = create_event(state, event_type="event_completed", description="Not a correction.")
        self._assert_rejected(state, wrong, "information_corrected", content="Corrected.",
                              kind="fact", corrects_knowledge_id=original)

        right = create_event(state, event_type="information_corrected", description="Correction.")
        record_knowledge_event(state, right, content="Corrected.", kind="fact",
                               corrects_knowledge_id=original)

    def test_contradiction_may_come_from_other_events(self) -> None:
        state = new_game_state()
        process_action("talk to Mara", state)
        original = state.player_knowledge_ids[0]
        event = create_event(state, event_type="event_completed", description="Another account.")
        record_knowledge_event(state, event, content="Someone disagrees.", kind="claim",
                               contradicts_knowledge_id=original)


class LoadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _load_tampered(self, state, mutate, message: str) -> None:
        data = {"schema_version": 3, "state": state.to_dict()}
        mutate(data["state"])
        path = Path(self.temp_dir.name) / "tampered.json"
        original = json.dumps(data).encode("utf-8")
        path.write_bytes(original)
        with self.assertRaisesRegex(ValueError, message):
            load_game(path)
        self.assertEqual(path.read_bytes(), original)

    def test_clue_items_pointing_at_unsupporting_events_are_rejected(self) -> None:
        for index, clue_id in enumerate(CLUE_IDS):
            with self.subTest(clue=clue_id, tamper="moved to a movement event"):
                state = state_with_every_clue()
                state.player_location = "town_square"
                process_action("go to the clinic", state)

                def to_move_event(data, index=index):
                    move = next(e for e in data["event_history"] if e["event_type"] == "player_moved")
                    data["knowledge_items"][index]["event_id"] = move["event_id"]

                self._load_tampered(state, to_move_event, "cannot be the source")

            with self.subTest(clue=clue_id, tamper="relabelled"):
                state = state_with_every_clue()
                other = CLUE_IDS[(index + 1) % len(CLUE_IDS)]

                def relabel(data, index=index, other=other):
                    data["knowledge_items"][index]["label"] = other

                self._load_tampered(state, relabel, "clue")

    def test_correction_with_wrong_event_type_is_rejected_on_load(self) -> None:
        state = new_game_state()
        process_action("talk to Mara", state)
        original = state.player_knowledge_ids[0]
        event = create_event(state, event_type="information_corrected", description="Correction.")
        record_knowledge_event(state, event, content="Corrected.", kind="fact",
                               corrects_knowledge_id=original)

        def retype(data):
            correction = next(e for e in data["event_history"] if e["event_type"] == "information_corrected")
            correction["event_type"] = "event_completed"

        self._load_tampered(state, retype, "information_corrected")

    def test_valid_sources_round_trip(self) -> None:
        state = state_with_every_clue()
        state.player_location = "town_square"
        process_action("talk to Mara", state)
        path = Path(self.temp_dir.name) / "save.json"
        save_game(state, path)
        self.assertEqual(load_game(path).to_dict(), state.to_dict())


if __name__ == "__main__":
    unittest.main()

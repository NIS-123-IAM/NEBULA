"""No memory can be added without evidence in the actual event record (Part C)."""

import json
import tempfile
import unittest
from pathlib import Path

from game.content import CHARACTERS
from game.engine import process_action, record_knowledge_event
from game.knowledge import CharacterMemory, CharacterMemoryStore
from game.state import create_event, learn_character, new_game_state
from game.state_store import load_game, save_game

METHODS = ("witnessed", "participated", "informed", "independently_discovered")


def events_of(state) -> dict:
    return {event.event_id: event for event in state.event_history.snapshot()}


def witnessed_by(state, witness_id: str):
    """Record one fact that only ``witness_id`` witnessed; return (event, knowledge_id)."""
    event = create_event(
        state,
        event_type="event_completed",
        description=f"Only {witness_id} saw this.",
        location_id=CHARACTERS[witness_id]["location"],
        witness_ids=(witness_id,),
    )
    knowledge_id = record_knowledge_event(state, event, content=f"Seen by {witness_id}.", kind="fact")
    return event, knowledge_id


def forged(character_id: str, knowledge_id: str, event_id: str, source_event_id: str, method: str):
    return CharacterMemory.create(
        character_id=character_id,
        knowledge_id=knowledge_id,
        event_id=event_id,
        source_event_id=source_event_id,
        learning_method=method,
        source_actor_id="player" if method == "informed" else None,
    )


class DirectAppendTests(unittest.TestCase):
    def test_direct_append_for_a_non_witness_is_rejected_for_every_method(self) -> None:
        for witness_id in CHARACTERS:
            for other_id in CHARACTERS:
                if other_id == witness_id:
                    continue
                for method in METHODS:
                    with self.subTest(witness=witness_id, claimed_by=other_id, method=method):
                        state = new_game_state()
                        event, knowledge_id = witnessed_by(state, witness_id)
                        before = state.character_memories.to_dict()
                        memory = forged(other_id, knowledge_id, event.event_id, event.event_id, method)
                        with self.assertRaises(ValueError):
                            state.character_memories.append(
                                memory, knowledge=state._knowledge_base, events=events_of(state)
                            )
                        self.assertEqual(state.character_memories.to_dict(), before)

    def test_learn_character_rejects_a_non_witness(self) -> None:
        state = new_game_state()
        event, knowledge_id = witnessed_by(state, "mara_vale")
        with self.assertRaisesRegex(ValueError, "explicit witness"):
            learn_character(
                state, character_id="sami_reed", knowledge_id=knowledge_id,
                event_id=event.event_id, learning_method="witnessed",
            )
        self.assertEqual(state.character_memories.for_character("sami_reed"), ())

    def test_witnessing_an_unrelated_event_does_not_teach_another_item(self) -> None:
        state = new_game_state()
        _, mara_item = witnessed_by(state, "mara_vale")
        sami_event, _ = witnessed_by(state, "sami_reed")
        memory = forged("sami_reed", mara_item, sami_event.event_id,
                        state._knowledge_base.get(mara_item).event_id, "witnessed")
        with self.assertRaisesRegex(ValueError, "not the knowledge item's source event"):
            state.character_memories.append(
                memory, knowledge=state._knowledge_base, events=events_of(state)
            )
        self.assertNotIn(
            mara_item, [m.knowledge_id for m in state.character_memories.for_character("sami_reed")]
        )

    def test_unknown_or_dangling_references_are_rejected(self) -> None:
        state = new_game_state()
        event, knowledge_id = witnessed_by(state, "mara_vale")
        for memory in (
            forged("mara_vale", "missing-item", event.event_id, event.event_id, "witnessed"),
            forged("mara_vale", knowledge_id, "missing-event", event.event_id, "witnessed"),
            forged("mara_vale", knowledge_id, event.event_id, "wrong-source", "witnessed"),
        ):
            with self.subTest(memory=memory):
                with self.assertRaises(ValueError):
                    CharacterMemoryStore().append(
                        memory, knowledge=state._knowledge_base, events=events_of(state)
                    )

    def test_informed_memory_needs_a_matching_sharing_event(self) -> None:
        state = new_game_state()
        process_action("investigate", state)
        knowledge_id = state.player_knowledge_ids[0]
        discovery = state.event_history.snapshot()[0]
        memory = forged("mara_vale", knowledge_id, discovery.event_id, discovery.event_id, "informed")
        with self.assertRaisesRegex(ValueError, "information-sharing event"):
            state.character_memories.append(
                memory, knowledge=state._knowledge_base, events=events_of(state)
            )

    def test_store_cannot_be_seeded_with_unchecked_memories(self) -> None:
        state = new_game_state()
        event, knowledge_id = witnessed_by(state, "mara_vale")
        memory = forged("sami_reed", knowledge_id, event.event_id, event.event_id, "witnessed")
        with self.assertRaises(TypeError):
            CharacterMemoryStore({"sami_reed": [memory]})
        copy = state.character_memories.copy()
        with self.assertRaises(ValueError):
            copy.append(memory, knowledge=state._knowledge_base, events=events_of(state))


class LoadProvenanceTests(unittest.TestCase):
    def _save_with_memory(self, mutate) -> Path:
        state = new_game_state()
        witnessed_by(state, "mara_vale")
        data = {"schema_version": 3, "state": state.to_dict()}
        mutate(data["state"])
        path = Path(self.temp_dir.name) / "save.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_saved_memory_moved_to_a_non_witness_is_rejected_on_load(self) -> None:
        def move_to_sami(state):
            memory = state["character_memories"]["mara_vale"].pop()
            memory["character_id"] = "sami_reed"
            state["character_memories"]["sami_reed"].append(memory)

        path = self._save_with_memory(move_to_sami)
        original = path.read_bytes()
        with self.assertRaisesRegex(ValueError, "explicit witness"):
            load_game(path)
        self.assertEqual(path.read_bytes(), original)

    def test_valid_memories_still_round_trip(self) -> None:
        state = new_game_state()
        witnessed_by(state, "mara_vale")
        process_action("talk to Mara", state)
        process_action("investigate", state)
        process_action("tell Mara about the square notice", state)
        path = Path(self.temp_dir.name) / "save.json"
        save_game(state, path)
        self.assertEqual(load_game(path).to_dict(), state.to_dict())


if __name__ == "__main__":
    unittest.main()

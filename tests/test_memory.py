"""Character-specific knowledge, sharing, persistence, and isolation tests."""

import json
import tempfile
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path
from unittest.mock import patch

from game.ai.contracts import ActionProposal, Interpretation
from game.content import CHARACTERS
from game.engine import (
    _ai_request,
    apply_action,
    process_action,
    record_independent_discovery,
    record_knowledge_event,
)
from game.knowledge import CharacterMemory
from game.models import Action
from game.state import create_event, new_game_state
from game.state_store import load_game, save_game


class CharacterKnowledgeTests(unittest.TestCase):
    def test_separate_ledgers_and_information_sharing_are_isolated(self) -> None:
        state = new_game_state()
        discovery = process_action("investigate", state)
        self.assertTrue(discovery.accepted)
        knowledge_id = state.player_knowledge_ids[0]

        for character_id in CHARACTERS:
            self.assertEqual(state.character_memories.for_character(character_id), ())

        result = process_action("Tell Mara about square notice", state)
        self.assertTrue(result.accepted, result.reason)
        mara_memories = state.character_memories.for_character("mara_vale")
        self.assertEqual(len(mara_memories), 1)
        self.assertEqual(mara_memories[0].knowledge_id, knowledge_id)
        self.assertEqual(mara_memories[0].learning_method, "informed")
        self.assertEqual(mara_memories[0].source_actor_id, "player")
        self.assertEqual(state.character_memories.for_character("sami_reed"), ())
        self.assertEqual(state.character_memories.for_character("orin_bell"), ())
        self.assertEqual(mara_memories[0].source_event_id, state.knowledge_items[0].event_id)

    def test_partial_information_sharing_adds_only_the_selected_item(self) -> None:
        state = new_game_state()
        process_action("investigate", state)
        square_knowledge = state.player_knowledge_ids[0]
        process_action("go to the clinic", state)
        process_action("investigate", state)
        clinic_knowledge = state.player_knowledge_ids[1]
        process_action("go to the town square", state)

        result = process_action("Tell Mara about square notice", state)
        self.assertTrue(result.accepted, result.reason)
        memories = state.character_memories.for_character("mara_vale")
        self.assertEqual([memory.knowledge_id for memory in memories], [square_knowledge])
        self.assertNotIn(clinic_knowledge, [memory.knowledge_id for memory in memories])

    def test_repeated_conversation_does_not_duplicate_the_same_memory(self) -> None:
        state = new_game_state()
        self.assertTrue(process_action("talk to Mara", state).accepted)
        self.assertTrue(process_action("talk to Mara", state).accepted)
        self.assertEqual(len(state.event_history.snapshot()), 2)
        self.assertEqual(len(state.knowledge_items), 1)
        self.assertEqual(len(state.character_memories.for_character("mara_vale")), 1)

    def test_player_cannot_share_unknown_or_restricted_information(self) -> None:
        state = new_game_state()
        original_events = state.event_history.snapshot()
        result = process_action("Tell Mara about square notice", state)
        self.assertFalse(result.accepted)
        self.assertEqual(state.event_history.snapshot(), original_events)
        self.assertEqual(state.character_memories.for_character("mara_vale"), ())

        event = create_event(
            state,
            event_type="event_completed",
            description="A confidential record was found.",
            location_id="town_square",
        )
        knowledge_id = record_knowledge_event(
            state,
            event,
            content="Confidential record contents.",
            kind="fact",
            label="confidential record",
            permitted_to_share=False,
            player_knows=True,
        )
        before_events = state.event_history.snapshot()
        before_knowledge = state.to_dict()["knowledge_items"]
        apply_action(Action("tell Mara", "inform", "mara_vale", knowledge_id), state)
        self.assertEqual(state.event_history.snapshot(), before_events)
        self.assertEqual(state.to_dict()["knowledge_items"], before_knowledge)
        self.assertEqual(state.character_memories.for_character("mara_vale"), ())

    def test_witnessing_and_independent_discovery_create_provenanced_memories(self) -> None:
        state = new_game_state()
        observed_event = create_event(
            state,
            event_type="event_completed",
            description="A power surge happened in the square.",
            location_id="town_square",
            witness_ids=("mara_vale",),
        )
        witnessed_id = record_knowledge_event(
            state,
            observed_event,
            content="The square power failed during the surge.",
            kind="fact",
        )
        mara_memory = state.character_memories.for_character("mara_vale")[0]
        self.assertEqual(mara_memory.knowledge_id, witnessed_id)
        self.assertEqual(mara_memory.learning_method, "witnessed")
        self.assertEqual(mara_memory.event_id, observed_event.event_id)
        self.assertEqual(state.character_memories.for_character("sami_reed"), ())

        independent_id = record_independent_discovery(
            state,
            character_id="orin_bell",
            location_id="observatory",
            clue_id="signal_archive",
            content="Orin found a signal archive entry.",
        )
        orin_memory = state.character_memories.for_character("orin_bell")[0]
        self.assertEqual(orin_memory.knowledge_id, independent_id)
        self.assertEqual(orin_memory.learning_method, "independently_discovered")
        self.assertFalse(state.player_knows(independent_id))

    def test_duplicate_memory_is_rejected_and_records_are_frozen(self) -> None:
        state = new_game_state()
        event = create_event(
            state,
            event_type="event_completed",
            description="Mara witnessed a clue being found.",
            location_id="town_square",
            witness_ids=("mara_vale",),
        )
        knowledge_id = record_knowledge_event(
            state, event, content="A clue was uncovered.", kind="fact"
        )
        memory = state.character_memories.for_character("mara_vale")[0]
        with self.assertRaises(FrozenInstanceError):
            memory.learning_method = "informed"
        duplicate = CharacterMemory.create(
            character_id="mara_vale",
            knowledge_id=knowledge_id,
            event_id=event.event_id,
            source_event_id=event.event_id,
            learning_method="witnessed",
        )
        with self.assertRaisesRegex(ValueError, "Duplicate memory"):
            state.character_memories.append(
                duplicate,
                knowledge=state._knowledge_base,
                events={event.event_id: event for event in state.event_history.snapshot()},
            )

    def test_corrections_are_appended_and_context_marks_the_relation(self) -> None:
        state = new_game_state()
        process_action("go to the clinic", state)
        process_action("talk to Sami", state)
        original_id = state.player_knowledge_ids[0]
        original = state._knowledge_base.get(original_id)

        correction_event = create_event(
            state,
            event_type="information_corrected",
            description="The visitor log corrects the earlier statement.",
            location_id="clinic",
        )
        corrected_id = record_knowledge_event(
            state,
            correction_event,
            content="The log confirms Dr. Voss arrived before dusk.",
            kind="fact",
            label="corrected clinic log",
            player_knows=True,
            corrects_knowledge_id=original_id,
        )
        apply_action(Action("tell Sami", "inform", "sami_reed", corrected_id), state)
        self.assertEqual(state._knowledge_base.get(original_id), original)
        memories = state.character_memories.for_character("sami_reed")
        self.assertEqual(len(memories), 2)
        context = _ai_request("I want to speak with Sami", state)
        serialized = json.loads(context.context_json)["character_memory"]["memories"]
        corrected = next(memory for memory in serialized if memory["knowledge_id"] == corrected_id)
        self.assertEqual(corrected["corrects_knowledge_id"], original_id)

    def test_ai_context_contains_only_the_mentioned_characters_memory(self) -> None:
        state = new_game_state()
        for character_id, location_id in (
            ("mara_vale", "town_square"),
            ("sami_reed", "clinic"),
            ("orin_bell", "observatory"),
        ):
            event = create_event(
                state,
                event_type="event_completed",
                description=f"Private observation for {character_id}.",
                location_id=location_id,
                witness_ids=(character_id,),
            )
            record_knowledge_event(
                state,
                event,
                content=f"Private fact known only to {character_id}.",
                kind="fact",
            )

        context = json.loads(_ai_request("I would like to speak with Mara", state).context_json)
        self.assertEqual(context["character_memory"]["character_id"], "mara_vale")
        memory_text = json.dumps(context["character_memory"])
        self.assertIn("Private fact known only to mara_vale", memory_text)
        self.assertNotIn("Private fact known only to sami_reed", memory_text)
        self.assertNotIn("Private fact known only to orin_bell", memory_text)

    def test_ai_has_no_state_handle_or_memory_mutation_contract(self) -> None:
        state = new_game_state()
        request = _ai_request("I want to talk with Mara", state)
        self.assertFalse(hasattr(request, "state"))
        with self.assertRaises(FrozenInstanceError):
            request.context_json = "{}"

        test_case = self

        class Provider:
            def interpret(self, ai_request):
                test_case.assertFalse(hasattr(ai_request, "state"))
                return Interpretation(
                    "action",
                    "unknown",
                    actions=(ActionProposal("inform", "mara_vale", "fabricated-id"),),
                )

        before = state.to_dict()
        result = process_action("Please tell Mara about a secret", state, Provider())
        self.assertFalse(result.accepted)
        self.assertEqual(state.event_history.snapshot(), ())
        self.assertEqual(state.character_memories.to_dict(), before["character_memories"])

    def test_compound_move_and_partial_knowledge_share_commit_together(self) -> None:
        state = new_game_state()
        process_action("investigate", state)
        knowledge_id = state.player_knowledge_ids[0]

        class Manager:
            def interpret(self, request):
                return Interpretation(
                    "action",
                    "unknown",
                    actions=(
                        ActionProposal("move", "clinic"),
                        ActionProposal("inform", "sami_reed", knowledge_id),
                    ),
                )

        result = process_action(
            "Go to the clinic and tell Sami about square notice", state, Manager()
        )
        self.assertTrue(result.accepted, result.reason)
        self.assertEqual(state.player_location, "clinic")
        self.assertEqual(
            [event.event_type for event in state.event_history.snapshot()],
            ["clue_discovered", "player_moved", "information_shared"],
        )
        self.assertEqual(
            [memory.knowledge_id for memory in state.character_memories.for_character("sami_reed")],
            [knowledge_id],
        )

    def test_incomplete_compound_share_proposal_commits_nothing(self) -> None:
        state = new_game_state()
        process_action("investigate", state)
        before = state.to_dict()

        class Manager:
            def interpret(self, request):
                return Interpretation(
                    "action", "move", "clinic",
                    actions=(ActionProposal("move", "clinic"),),
                )

        result = process_action(
            "Go to the clinic and tell Sami about square notice", state, Manager()
        )
        self.assertFalse(result.accepted)
        self.assertEqual(state.player_location, before["player_location"])
        self.assertEqual(state.event_history.to_list(), before["event_history"])
        self.assertEqual(state.character_memories.to_dict(), before["character_memories"])

    def test_event_and_memory_failures_roll_back_all_staged_changes(self) -> None:
        state = new_game_state()
        before = state.to_dict()
        with patch("game.engine.create_knowledge_item", side_effect=RuntimeError("knowledge failed")):
            with self.assertRaisesRegex(RuntimeError, "knowledge failed"):
                apply_action(Action("investigate", "investigate"), state)
        self.assertEqual(state.to_dict(), before)

        process_action("investigate", state)
        process_action("go to the clinic", state)
        before = state.to_dict()
        with patch("game.engine.record_event", side_effect=RuntimeError("event failed")):
            with self.assertRaisesRegex(RuntimeError, "event failed"):
                apply_action(
                    Action("tell Sami", "inform", "sami_reed", state.player_knowledge_ids[0]),
                    state,
                )
        self.assertEqual(state.to_dict(), before)

        with patch("game.engine.learn_character", side_effect=RuntimeError("memory failed")):
            with self.assertRaisesRegex(RuntimeError, "memory failed"):
                apply_action(
                    Action("tell Sami", "inform", "sami_reed", state.player_knowledge_ids[0]),
                    state,
                )
        self.assertEqual(state.to_dict(), before)


class CharacterMemoryPersistenceTests(unittest.TestCase):
    def test_save_load_preserves_character_memories_and_player_knowledge(self) -> None:
        state = new_game_state()
        process_action("investigate", state)
        process_action("Tell Mara about square notice", state)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "save.json"
            save_game(state, path)
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["schema_version"], 3)
            loaded = load_game(path)
            self.assertEqual(loaded.to_dict(), state.to_dict())

    def test_version_two_migrates_in_memory_without_fabricated_memories(self) -> None:
        state = new_game_state()
        process_action("investigate", state)
        state_data = state.to_dict()
        state_data.pop("knowledge_items")
        state_data.pop("player_knowledge_ids")
        state_data.pop("character_memories")
        legacy = {"schema_version": 2, "state": state_data}
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "v2.json"
            original = json.dumps(legacy, indent=2).encode("utf-8")
            path.write_bytes(original)
            loaded = load_game(path)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(loaded.player_location, state.player_location)
            self.assertEqual(loaded.discovered_clues, state.discovered_clues)
            self.assertEqual(loaded.completed_events, state.completed_events)
            self.assertEqual(loaded.action_history, state.action_history)
            self.assertEqual(loaded.event_history.snapshot(), state.event_history.snapshot())
            self.assertEqual(loaded.knowledge_items, ())
            self.assertEqual(loaded.player_knowledge_ids, [])
            self.assertEqual(loaded.character_memories.for_character("mara_vale"), ())


if __name__ == "__main__":
    unittest.main()

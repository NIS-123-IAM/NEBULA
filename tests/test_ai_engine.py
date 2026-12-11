"""Tests that AI proposals remain subject to the deterministic game engine."""

import json
import unittest

from game.ai.contracts import AIRequest, AIUnavailableError, ActionProposal, Interpretation
from game.engine import process_action
from game.state import new_game_state


class FakeManager:
    def __init__(self, result=None, error: Exception | None = None) -> None:
        self.result = result
        self.error = error
        self.requests: list[AIRequest] = []

    def interpret(self, request: AIRequest) -> Interpretation:
        self.requests.append(request)
        if self.error:
            raise self.error
        return self.result


class AIEngineTests(unittest.TestCase):
    def test_free_form_proposal_is_validated_and_applied_by_engine(self) -> None:
        state = new_game_state()
        manager = FakeManager(Interpretation("action", "move", "clinic"))
        record = process_action("I want to visit the medical center", state, manager)
        self.assertTrue(record.accepted)
        self.assertEqual(state.player_location, "clinic")
        self.assertEqual(len(state.action_history), 1)
        context = json.loads(manager.requests[0].context_json)
        self.assertEqual(context["current_location"]["id"], "town_square")
        town_square = next(location for location in context["locations"] if location["id"] == "town_square")
        self.assertEqual(town_square["name"], "Town Square")
        self.assertIn("town square", town_square["aliases"])
        self.assertEqual(context["objective"], "Find Dr. Elian Voss, the scientist who vanished from the town.")

    def test_impossible_ai_proposal_is_rejected_without_world_changes(self) -> None:
        state = new_game_state()
        before = (state.player_location, list(state.discovered_clues), list(state.completed_events))
        manager = FakeManager(Interpretation("action", "move", "observatory"))
        record = process_action("Take me straight to the hilltop", state, manager)
        self.assertFalse(record.accepted)
        self.assertEqual(
            (state.player_location, state.discovered_clues, state.completed_events), before
        )
        self.assertEqual(state.action_history, [record])

    def test_unknown_entity_proposal_cannot_change_world(self) -> None:
        state = new_game_state()
        manager = FakeManager(Interpretation("action", "talk", "invented_scientist"))
        record = process_action("Talk to the scientist", state, manager)
        self.assertFalse(record.accepted)
        self.assertEqual(state.player_location, "town_square")
        self.assertEqual(state.discovered_clues, [])

    def test_ambiguous_proposal_is_recorded_and_does_not_change_world(self) -> None:
        state = new_game_state()
        manager = FakeManager(
            Interpretation("clarification", "unknown", question="Which place do you mean?")
        )
        record = process_action("Take me there", state, manager)
        self.assertEqual(record.kind, "clarification")
        self.assertFalse(record.accepted)
        self.assertEqual(record.response, "Which place do you mean?")
        self.assertEqual(state.player_location, "town_square")
        self.assertEqual(state.discovered_clues, [])
        self.assertEqual(state.action_history, [record])

    def test_clarified_action_is_reinterpreted_then_validated(self) -> None:
        state = new_game_state()
        manager = FakeManager(Interpretation("action", "move", "clinic"))
        record = process_action("Take me there", state, manager, clarification="the clinic")
        self.assertTrue(record.accepted)
        self.assertEqual(state.player_location, "clinic")
        self.assertIn("Original request: Take me there", manager.requests[0].player_text)
        self.assertIn("Player clarification: the clinic", manager.requests[0].player_text)

    def test_compound_action_moves_then_searches_clinic(self) -> None:
        state = new_game_state()
        manager = FakeManager(Interpretation(
            "action",
            "unknown",
            actions=(
                ActionProposal("move", "clinic"),
                ActionProposal("investigate"),
            ),
        ))
        record = process_action(
            "I want to secretly enter the North Clinic and search for clues.", state, manager
        )
        self.assertTrue(record.accepted)
        self.assertEqual(record.kind, "sequence")
        self.assertEqual(state.player_location, "clinic")
        self.assertEqual(state.discovered_clues, ["clinic_log"])
        self.assertIn("visitor log", record.response)

    def test_compound_movement_synonyms_are_kept_complete(self) -> None:
        phrases = ("enter", "get into", "go inside", "move to")
        for phrase in phrases:
            with self.subTest(phrase=phrase):
                state = new_game_state()
                manager = FakeManager(Interpretation(
                    "action",
                    "unknown",
                    actions=(ActionProposal("move", "clinic"), ActionProposal("investigate")),
                ))
                record = process_action(
                    f"I want to {phrase} the North Clinic and search for clues.",
                    state,
                    manager,
                )
                self.assertTrue(record.accepted)
                self.assertEqual(state.player_location, "clinic")
                self.assertEqual(state.discovered_clues, ["clinic_log"])

    def test_positive_negation_idioms_are_not_mistaken_for_negative_intent(self) -> None:
        cases = (
            (
                "Not only enter the North Clinic but also search for clues.",
                (ActionProposal("move", "clinic"), ActionProposal("investigate")),
                "clinic",
                ["clinic_log"],
            ),
            (
                "I don't mind entering the North Clinic.",
                (ActionProposal("move", "clinic"),),
                "clinic",
                [],
            ),
        )
        for raw_text, proposals, expected_location, expected_clues in cases:
            with self.subTest(raw_text=raw_text):
                state = new_game_state()
                manager = FakeManager(Interpretation("action", "unknown", actions=proposals))
                record = process_action(raw_text, state, manager)
                self.assertTrue(record.accepted)
                self.assertEqual(state.player_location, expected_location)
                self.assertEqual(state.discovered_clues, expected_clues)

    def test_explicit_known_actions_recover_from_model_question(self) -> None:
        state = new_game_state()
        manager = FakeManager(Interpretation(
            "clarification",
            "unknown",
            question="What is the North Clinic?",
            actions=(
                ActionProposal("move", "clinic"),
                ActionProposal("investigate"),
            ),
        ))
        record = process_action(
            "I want to secretly enter the North Clinic and search for clues.", state, manager
        )
        self.assertTrue(record.accepted)
        self.assertEqual(record.kind, "sequence")
        self.assertEqual(state.player_location, "clinic")
        self.assertEqual(state.discovered_clues, ["clinic_log"])

    def test_negated_actions_are_clarified_without_world_changes(self) -> None:
        cases = (
            "Do not enter the North Clinic.",
            "Don't investigate the clinic.",
            "I don't want to talk to Mara.",
            "I don't want to be entering the North Clinic.",
            "Never go to the observatory.",
        )
        for raw_text in cases:
            with self.subTest(raw_text=raw_text):
                state = new_game_state()
                before = (state.player_location, list(state.discovered_clues), list(state.completed_events))
                manager = FakeManager(Interpretation("action", "investigate"))
                record = process_action(raw_text, state, manager)
                self.assertFalse(record.accepted)
                self.assertEqual(record.kind, "clarification")
                self.assertEqual(
                    (state.player_location, state.discovered_clues, state.completed_events), before
                )
                self.assertEqual(state.action_history, [record])
                self.assertEqual(manager.requests, [])

    def test_negated_compound_request_does_not_execute_any_step(self) -> None:
        state = new_game_state()
        manager = FakeManager(Interpretation(
            "action",
            "unknown",
            actions=(ActionProposal("move", "clinic"), ActionProposal("investigate")),
        ))
        record = process_action(
            "Do not enter the North Clinic and search for clues.", state, manager
        )
        self.assertFalse(record.accepted)
        self.assertEqual(record.kind, "clarification")
        self.assertEqual(state.player_location, "town_square")
        self.assertEqual(state.discovered_clues, [])
        self.assertEqual(len(state.action_history), 1)
        self.assertEqual(manager.requests, [])

    def test_partial_compound_proposal_with_question_is_clarified(self) -> None:
        state = new_game_state()
        manager = FakeManager(Interpretation(
            "clarification",
            "unknown",
            question="Who would you like to speak with?",
            actions=(ActionProposal("move", "clinic"),),
        ))
        record = process_action(
            "Enter the North Clinic and talk to someone.", state, manager
        )
        self.assertFalse(record.accepted)
        self.assertEqual(record.kind, "clarification")
        self.assertEqual(record.response, "Who would you like to speak with?")
        self.assertEqual(state.player_location, "town_square")
        self.assertEqual(state.discovered_clues, [])
        self.assertEqual(len(state.action_history), 1)

    def test_partial_action_status_cannot_execute_compound_prefix(self) -> None:
        state = new_game_state()
        manager = FakeManager(Interpretation(
            "action", "move", "clinic", actions=(ActionProposal("move", "clinic"),)
        ))
        record = process_action(
            "Enter the North Clinic and search for clues.", state, manager
        )
        self.assertFalse(record.accepted)
        self.assertEqual(record.kind, "clarification")
        self.assertEqual(state.player_location, "town_square")
        self.assertEqual(state.discovered_clues, [])

    def test_complete_ai_proposal_can_use_fallback_unrecognized_wording(self) -> None:
        state = new_game_state()
        manager = FakeManager(Interpretation(
            "action",
            "unknown",
            actions=(ActionProposal("move", "clinic"), ActionProposal("investigate")),
        ))
        record = process_action(
            "Make your way into the North Clinic and search for clues.", state, manager
        )
        self.assertTrue(record.accepted)
        self.assertEqual(state.player_location, "clinic")
        self.assertEqual(state.discovered_clues, ["clinic_log"])

    def test_unrecognized_movement_wording_still_rejects_partial_sequence(self) -> None:
        state = new_game_state()
        manager = FakeManager(Interpretation(
            "action", "move", "clinic", actions=(ActionProposal("move", "clinic"),)
        ))
        record = process_action(
            "Make your way into the North Clinic and search for clues.", state, manager
        )
        self.assertFalse(record.accepted)
        self.assertEqual(record.kind, "clarification")
        self.assertEqual(state.player_location, "town_square")
        self.assertEqual(state.discovered_clues, [])

    def test_invalid_route_in_compound_proposal_is_atomic(self) -> None:
        state = new_game_state()
        manager = FakeManager(Interpretation(
            "action",
            "unknown",
            actions=(ActionProposal("move", "observatory"), ActionProposal("investigate")),
        ))
        record = process_action(
            "Enter the Hilltop Observatory and search for clues.", state, manager
        )
        self.assertFalse(record.accepted)
        self.assertEqual(state.player_location, "town_square")
        self.assertEqual(state.discovered_clues, [])
        self.assertEqual(len(state.action_history), 1)

    def test_invalid_compound_action_rejects_without_partial_changes(self) -> None:
        state = new_game_state()
        manager = FakeManager(Interpretation(
            "action",
            "unknown",
            actions=(
                ActionProposal("move", "clinic"),
                ActionProposal("talk", "orin_bell"),
            ),
        ))
        record = process_action("Enter the clinic and talk to Orin", state, manager)
        self.assertFalse(record.accepted)
        self.assertEqual(state.player_location, "town_square")
        self.assertEqual(state.discovered_clues, [])
        self.assertEqual(len(state.action_history), 1)

    def test_unknown_response_with_question_becomes_clarification(self) -> None:
        state = new_game_state()
        manager = FakeManager(Interpretation(
            "unknown", "move", "clinic", "Can you enter secretly?"
        ))
        # Part H3: input ending in "?" never acts, so the request is phrased as an instruction.
        record = process_action("Do it", state, manager)
        self.assertEqual(record.kind, "clarification")
        self.assertEqual(record.response, "Can you enter secretly?")
        self.assertEqual(state.player_location, "town_square")

    def test_deterministic_command_bypasses_ai(self) -> None:
        state = new_game_state()
        manager = FakeManager(error=AIUnavailableError("offline"))
        record = process_action("go to the clinic", state, manager)
        self.assertTrue(record.accepted)
        self.assertEqual(state.player_location, "clinic")
        self.assertEqual(manager.requests, [])

    def test_town_square_name_variations_move_from_another_location(self) -> None:
        for phrase in (
            "go to town square",
            "move to Town Square",
            "go to the town square",
        ):
            with self.subTest(phrase=phrase):
                state = new_game_state()
                self.assertTrue(process_action("go to the clinic", state).accepted)
                record = process_action(phrase, state)
                self.assertTrue(record.accepted, record.reason)
                self.assertEqual(state.player_location, "town_square")

    def test_town_square_recognition_is_case_insensitive(self) -> None:
        for phrase in ("GO TO TOWN SQUARE", "Move to tOwN sQuArE", "Go To The Town Square"):
            with self.subTest(phrase=phrase):
                state = new_game_state()
                process_action("go to the clinic", state)
                record = process_action(phrase, state)
                self.assertTrue(record.accepted, record.reason)
                self.assertEqual(state.player_location, "town_square")

    def test_move_to_current_location_reports_already_there_without_ai(self) -> None:
        state = new_game_state()
        manager = FakeManager(error=AIUnavailableError("AI should not be called"))
        events_before = state.event_history.snapshot()
        record = process_action("go to town square", state, manager)
        self.assertFalse(record.accepted)
        self.assertEqual(record.response, "You're already at Town Square.")
        self.assertEqual(state.player_location, "town_square")
        self.assertEqual(state.event_history.snapshot(), events_before)
        self.assertEqual(manager.requests, [])

    def test_nonexistent_destination_is_rejected_without_ai_inventing_a_place(self) -> None:
        state = new_game_state()
        manager = FakeManager(Interpretation("action", "move", "clinic"))
        record = process_action("go to Atlantis", state, manager)
        self.assertFalse(record.accepted)
        self.assertIn("couldn't identify a destination", record.reason)
        self.assertEqual(state.player_location, "town_square")
        self.assertEqual(manager.requests, [])

    def test_ai_location_name_is_canonicalized_before_python_validation(self) -> None:
        state = new_game_state()
        process_action("go to the clinic", state)
        manager = FakeManager(Interpretation("action", "move", "Town Square"))
        # Part H3: "Could you ...?" is a question and never acts; ask as an instruction.
        record = process_action("Take me back to Town Square, please", state, manager)
        self.assertTrue(record.accepted, record.reason)
        self.assertEqual(state.player_location, "town_square")

    def test_ai_unknown_location_alias_is_still_rejected(self) -> None:
        state = new_game_state()
        process_action("go to the clinic", state)
        manager = FakeManager(Interpretation("action", "move", "Somewhere New"))
        record = process_action("Take me somewhere new", state, manager)
        self.assertFalse(record.accepted)
        self.assertEqual(state.player_location, "clinic")

    def test_ai_failure_falls_back_to_deterministic_unknown_action(self) -> None:
        state = new_game_state()
        manager = FakeManager(error=AIUnavailableError("offline"))
        record = process_action("attempt an impossible spell", state, manager)
        self.assertFalse(record.accepted)
        self.assertEqual(record.kind, "unknown")
        self.assertEqual(state.player_location, "town_square")
        self.assertEqual(len(state.action_history), 1)


if __name__ == "__main__":
    unittest.main()

"""World changes and the action record commit together or not at all (Part D)."""

import unittest
from unittest.mock import patch

from game.ai.contracts import ActionProposal, Interpretation
from game.engine import process_action
from game.state import complete_event, new_game_state


class Manager:
    def __init__(self, result: Interpretation) -> None:
        self.result = result

    def interpret(self, request) -> Interpretation:
        return self.result


def prepared_state():
    """Player at the clinic knowing the square notice, with some history."""
    state = new_game_state()
    process_action("investigate", state)
    process_action("go to the clinic", state)
    return state


CASES = (
    ("move", "go to the observatory", None),
    ("talk", "talk to Sami", None),
    ("investigate", "investigate", None),
    ("inform", "tell Sami about the square notice", None),
    ("compound", "Enter the observatory and search for clues", Interpretation(
        "action", "unknown",
        actions=(ActionProposal("move", "observatory"), ActionProposal("investigate")),
    )),
    ("rejected", "go to the clinic", None),
    ("clarification", "take me somewhere", Interpretation(
        "clarification", "unknown", question="Where to?"
    )),
    ("route", "how do I get to Town Square", None),
)


class ActionHistoryTransactionTests(unittest.TestCase):
    def test_failed_history_write_leaves_the_entire_state_unchanged(self) -> None:
        for name, text, result in CASES:
            with self.subTest(case=name):
                state = prepared_state()
                before = state.to_dict()
                manager = Manager(result) if result else None
                with patch("game.engine.record_action", side_effect=RuntimeError("history failed")):
                    with self.assertRaisesRegex(RuntimeError, "history failed"):
                        process_action(text, state, manager)
                self.assertEqual(state.to_dict(), before)

    def test_successful_actions_commit_world_and_record_together(self) -> None:
        for name, text, result in CASES:
            with self.subTest(case=name):
                state = prepared_state()
                history_before = len(state.action_history)
                manager = Manager(result) if result else None
                record = process_action(text, state, manager)
                self.assertEqual(len(state.action_history), history_before + 1)
                self.assertIs(state.action_history[-1], record)

    def test_world_changes_are_visible_only_after_the_record_is_staged(self) -> None:
        state = prepared_state()
        seen = {}

        from game.state import record_action as real_record_action

        def spy(draft, record):
            seen["live_location_during_record"] = state.player_location
            real_record_action(draft, record)

        with patch("game.engine.record_action", side_effect=spy):
            process_action("go to the observatory", state)
        self.assertEqual(seen["live_location_during_record"], "clinic")
        self.assertEqual(state.player_location, "observatory")

    def test_completing_an_event_keeps_the_action_history(self) -> None:
        state = prepared_state()
        history = list(state.action_history)
        complete_event(state, "generator_checked", location_id="clinic")
        self.assertEqual(state.action_history, history)
        self.assertEqual(state.completed_events, ["generator_checked"])


if __name__ == "__main__":
    unittest.main()

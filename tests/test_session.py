"""Input loop, control words, clarification limits, and route questions (Part A)."""

import json
import tempfile
import unittest
from pathlib import Path

from tests.content_sets import OPEN_AT_START
from game.ai.contracts import AIRequest, Interpretation
from game.content import LOCATIONS
from game.engine import (
    classify_control_word,
    is_route_question,
    process_action,
    shortest_route,
)
from game.session import (
    CANCELLED,
    HELP_TEXT,
    NOTHING_TO_CANCEL,
    UNRESOLVED,
    InputSession,
)
from game.state import new_game_state
from game.state_store import load_game, save_game

CONTROL_WORDS = ("cancel", "stop", "never mind", "nevermind", "back")
TYPOS = ("cancle", "cancell", "cancl", "cnacel", "nevermnd", "never mnid", "Cancel!", "  STOP  ")


class RecordingManager:
    """Fake AI that records every request and always asks a question."""

    def __init__(self, result: Interpretation | None = None) -> None:
        self.requests: list[AIRequest] = []
        self.result = result or Interpretation(
            "clarification", "unknown", question="What do you mean?"
        )

    def interpret(self, request: AIRequest) -> Interpretation:
        self.requests.append(request)
        return self.result


def state_at(location_id: str):
    state = new_game_state()
    state.player_location = location_id
    return state


def world_snapshot(state) -> dict:
    data = state.to_dict()
    data.pop("action_history")
    return data


def expected_route(origin: str, target: str) -> str:
    return "Go to " + ", then ".join(
        LOCATIONS[place]["name"] for place in shortest_route(origin, target)
    ) + "."


class TranscriptTests(unittest.TestCase):
    def test_observatory_transcript(self) -> None:
        state = state_at("observatory")
        manager = RecordingManager()
        session = InputSession(state, manager)
        before = world_snapshot(state)

        output = session.handle("go to Town Square")
        self.assertEqual(
            output.text,
            # Part H1: the shortest route is added.
            "There is no direct route to Town Square from Hilltop Observatory. "
            "To reach the Town Square, go to North Clinic.",
        )
        self.assertIsNone(session.pending)

        output = session.handle("then how should i go there")
        self.assertEqual(output.text, "Go to North Clinic, then Town Square.")
        self.assertIsNone(session.pending)

        self.assertIsNone(session.handle("").text)
        self.assertEqual(session.handle("cancle").text, NOTHING_TO_CANCEL)
        self.assertEqual(session.handle("cancel").text, NOTHING_TO_CANCEL)
        self.assertEqual(session.handle("cancel").text, NOTHING_TO_CANCEL)
        self.assertEqual(session.handle("stop").text, NOTHING_TO_CANCEL)

        self.assertEqual(manager.requests, [])
        self.assertEqual(world_snapshot(state), before)
        self.assertEqual([record.kind for record in state.action_history], ["move", "route"])

    def test_town_square_transcript(self) -> None:
        state = new_game_state()
        manager = RecordingManager()
        session = InputSession(state, manager)
        before = world_snapshot(state)

        output = session.handle("how do I get there")
        self.assertIn("I don't know which place you mean", output.text)
        self.assertIsNone(session.pending)
        for word in ("cancel", "cancel", "cancle"):
            self.assertEqual(session.handle(word).text, NOTHING_TO_CANCEL)

        self.assertEqual(manager.requests, [])
        self.assertEqual(world_snapshot(state), before)


class ControlWordTests(unittest.TestCase):
    def test_control_words_and_typos_without_pending_clarification(self) -> None:
        for word in (*CONTROL_WORDS, *TYPOS):
            with self.subTest(word=word):
                state = new_game_state()
                manager = RecordingManager()
                session = InputSession(state, manager)
                output = session.handle(word)
                self.assertEqual(output.text, NOTHING_TO_CANCEL)
                self.assertFalse(output.save)
                self.assertEqual(manager.requests, [])
                self.assertEqual(state.action_history, [])

    def test_control_words_and_typos_cancel_a_pending_clarification(self) -> None:
        for word in (*CONTROL_WORDS, *TYPOS):
            with self.subTest(word=word):
                state = new_game_state()
                manager = RecordingManager()
                session = InputSession(state, manager)
                session.handle("take me somewhere")
                self.assertEqual(session.pending, "take me somewhere")
                before = state.to_dict()
                output = session.handle(word)
                self.assertEqual(output.text, CANCELLED)
                self.assertIsNone(session.pending)
                self.assertEqual(len(manager.requests), 1)
                self.assertEqual(state.to_dict(), before)
                # A second control word has nothing left to cancel.
                self.assertEqual(session.handle(word).text, NOTHING_TO_CANCEL)

    def test_quit_words(self) -> None:
        for word in ("q", "Q", "quit", "exit"):
            with self.subTest(word=word):
                session = InputSession(new_game_state(), RecordingManager())
                self.assertTrue(session.handle(word).quit)
                self.assertEqual(session.state.action_history, [])

    def test_ordinary_input_is_not_mistaken_for_a_control_word(self) -> None:
        for text in ("go back to the clinic", "stop by the clinic", "can", "bac", "cancel it all now", "talk"):
            with self.subTest(text=text):
                self.assertIsNone(classify_control_word(text))

    def test_engine_never_sends_blank_input_or_control_words_to_the_ai(self) -> None:
        for text in ("", "   ", *CONTROL_WORDS, *TYPOS, "q"):
            with self.subTest(text=text):
                state = new_game_state()
                manager = RecordingManager()
                before = world_snapshot(state)
                record = process_action(text, state, manager)
                self.assertFalse(record.accepted)
                self.assertEqual(manager.requests, [])
                self.assertEqual(world_snapshot(state), before)


class EmptyInputTests(unittest.TestCase):
    def test_empty_input_is_ignored_with_or_without_pending_clarification(self) -> None:
        for text in ("", "   ", "\t"):
            with self.subTest(text=repr(text)):
                state = new_game_state()
                manager = RecordingManager()
                session = InputSession(state, manager)
                output = session.handle(text)
                self.assertIsNone(output.text)
                self.assertFalse(output.save)

                session.handle("take me somewhere")
                output = session.handle(text)
                self.assertIsNone(output.text)
                self.assertEqual(session.pending, "take me somewhere")
                self.assertEqual(len(manager.requests), 1)
                self.assertEqual(len(state.action_history), 1)


class ClarificationLimitTests(unittest.TestCase):
    def test_one_follow_up_then_drop_with_help(self) -> None:
        state = new_game_state()
        manager = RecordingManager()
        session = InputSession(state, manager)
        before = world_snapshot(state)

        first = session.handle("take me somewhere")
        self.assertEqual(first.text, "What do you mean?")
        self.assertEqual(session.pending, "take me somewhere")

        follow_up = session.handle("somewhere nice")
        self.assertEqual(follow_up.text, f"{UNRESOLVED}\n{HELP_TEXT}")
        self.assertIsNone(session.pending)
        self.assertNotIn("What do you mean?", follow_up.text)
        self.assertEqual(len(manager.requests), 2)
        self.assertIn("Player clarification: somewhere nice", manager.requests[1].player_text)

        # The next input is a fresh request, not a second follow-up.
        session.handle("something else")
        self.assertNotIn("Original request", manager.requests[2].player_text)
        self.assertEqual(world_snapshot(state), before)

    def test_resolved_follow_up_applies_the_action(self) -> None:
        state = new_game_state()
        manager = RecordingManager()
        session = InputSession(state, manager)
        session.handle("take me there")
        manager.result = Interpretation("action", "move", "clinic")
        output = session.handle("the clinic")
        self.assertEqual(output.text, "You travel to North Clinic.")
        self.assertEqual(state.player_location, "clinic")
        self.assertIsNone(session.pending)

    def test_negated_request_is_not_held_for_a_follow_up(self) -> None:
        state = new_game_state()
        manager = RecordingManager()
        session = InputSession(state, manager)
        session.handle("don't go to the clinic")
        self.assertIsNone(session.pending)
        output = session.handle("go to the clinic")
        self.assertEqual(output.text, "You travel to North Clinic.")

    def test_route_question_replaces_a_pending_clarification(self) -> None:
        state = new_game_state()
        manager = RecordingManager()
        session = InputSession(state, manager)
        session.handle("take me somewhere")
        output = session.handle("how do I get to the observatory?")
        self.assertEqual(output.text, "Go to North Clinic, then Hilltop Observatory.")
        self.assertIsNone(session.pending)
        self.assertEqual(len(manager.requests), 1)


class RouteQuestionTests(unittest.TestCase):
    def test_route_answers_from_every_location_to_every_other_location(self) -> None:
        for origin in OPEN_AT_START:
            for target, location in OPEN_AT_START.items():
                if target == origin:
                    continue
                for template in ("how do I get to {}", "how should I go to {}?", "which way to {}"):
                    question = template.format(location["name"])
                    with self.subTest(origin=origin, target=target, question=question):
                        state = state_at(origin)
                        manager = RecordingManager()
                        before = world_snapshot(state)
                        record = process_action(question, state, manager)
                        self.assertEqual(record.kind, "route")
                        self.assertEqual(record.target, target)
                        self.assertEqual(record.response, expected_route(origin, target))
                        self.assertEqual(world_snapshot(state), before)
                        self.assertEqual(manager.requests, [])

    def test_there_means_last_attempted_destination(self) -> None:
        for origin in OPEN_AT_START:
            for target, location in OPEN_AT_START.items():
                if target == origin:
                    continue
                with self.subTest(origin=origin, target=target):
                    state = state_at(origin)
                    process_action(f"go to {location['name']}", state)
                    if state.player_location == target:
                        # The move succeeded, so "there" is where the player stands.
                        record = process_action("how do I get there", state)
                        self.assertEqual(record.response, f"You're already at {location['name']}.")
                    else:
                        record = process_action("how do I get there", state)
                        self.assertEqual(record.response, expected_route(origin, target))

    def test_already_there_and_unknown_destination(self) -> None:
        for location_id, location in OPEN_AT_START.items():
            with self.subTest(location=location_id):
                state = state_at(location_id)
                record = process_action(f"how do I get to {location['name']}", state)
                self.assertEqual(record.response, f"You're already at {location['name']}.")
                fresh = state_at(location_id)
                record = process_action("how should I go there", fresh)
                self.assertIn("I don't know which place you mean", record.response)
                self.assertIsNone(record.target)

    def test_route_question_detection(self) -> None:
        for text in ("how do I get there", "How can we reach the clinic?", "which way to the square",
                     "what's the way to the observatory", "how to get to the clinic"):
            with self.subTest(text=text):
                self.assertTrue(is_route_question(text))
        for text in ("go to the clinic", "take me there", "talk to Mara", "how is Mara"):
            with self.subTest(text=text):
                self.assertFalse(is_route_question(text))

    def test_route_record_round_trips_through_save_and_load(self) -> None:
        state = state_at("observatory")
        process_action("how do I get to Town Square", state)
        self.assertEqual(state.action_history[-1].kind, "route")
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "save.json"
            save_game(state, path)
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["state"]["action_history"][-1]["kind"], "route")
            loaded = load_game(path)
            self.assertEqual(loaded.to_dict(), state.to_dict())
            self.assertEqual(loaded.action_history[-1].response, "Go to North Clinic, then Town Square.")


if __name__ == "__main__":
    unittest.main()

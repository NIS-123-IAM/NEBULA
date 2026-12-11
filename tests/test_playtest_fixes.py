"""Milestone 3.3 Part H: play-test fixes for routes, moves, place typos and new games."""

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import main
from game.content import LOCATIONS, MISSING_PERSON, STORY_BEATS
from game.dialogue import dialogue_request
from game.engine import (
    CASE_SOLVED_REPLY,
    GENERAL_FALLBACK,
    QUESTION_REPLY,
    _ai_request,
    process_action,
    record_story_beat,
    shortest_route,
)
from game.session import HELP_TEXT, NEW_GAME_KEPT, NEW_GAME_QUESTION, InputSession
from game.state import new_game_state
from game.state_store import backup_save, load_game, save_game
from game.story import is_location_open, open_locations
from tests.content_sets import OPEN_AT_START, open_connections_at_start

LOCKED = [location_id for location_id, location in LOCATIONS.items() if location.get("locked")]
UNLOCKS = {beat["unlocks"]: beat_id for beat_id, beat in STORY_BEATS.items() if beat.get("unlocks")}
GOAL = MISSING_PERSON["location"]
ROUTE_PHRASINGS = (
    "how do I get to {name}", "from which location i can go to {name}",
    "from which location can I go to {name}?", "how can I reach {name}", "how do I reach {name}?",
    "which way is {name}", "from where can I get to {name}", "how to reach {name}",
)


def world(state) -> dict:
    data = state.to_dict()
    data.pop("action_history")
    return data


def unlocked_state():
    state = new_game_state()
    for location_id in LOCKED:
        record_story_beat(state, UNLOCKS[location_id])
    return state


def non_adjacent_pairs(state):
    places = open_locations(state)
    for origin in places:
        for target in places:
            if origin != target and target not in LOCATIONS[origin]["connections"]:
                yield origin, target


class NoRouteHelpTests(unittest.TestCase):
    def test_no_direct_route_adds_the_shortest_route(self) -> None:
        state = unlocked_state()
        pairs = list(non_adjacent_pairs(state))
        self.assertTrue(pairs)
        for origin, target in pairs:
            with self.subTest(origin=origin, target=target):
                state.player_location = origin
                before = world(state)
                record = process_action(f"go to {LOCATIONS[target]['name']}", state)
                self.assertFalse(record.accepted)
                stops = shortest_route(origin, target, state)[:-1]
                expected = (
                    f"To reach the {LOCATIONS[target]['name']}, go to "
                    + ", then ".join(LOCATIONS[place]["name"] for place in stops) + "."
                )
                self.assertTrue(record.response.endswith(expected), record.response)
                self.assertEqual(world(state), before)

    def test_locked_places_still_get_only_the_locked_message(self) -> None:
        for location_id in LOCKED:
            for origin in OPEN_AT_START:
                with self.subTest(origin=origin, target=location_id):
                    state = new_game_state()
                    state.player_location = origin
                    record = process_action(f"go to {LOCATIONS[location_id]['name']}", state)
                    self.assertEqual(record.response, LOCATIONS[location_id]["locked_message"])


class MoveSequenceTests(unittest.TestCase):
    def test_go_to_a_and_then_to_b_moves_twice(self) -> None:
        for template in ("go to {a} and then to {b}", "go to {a} and then go to {b}",
                         "go to {a} then {b}", "walk to {a} and {b}", "go to the {a}, then to the {b}"):
            for origin in OPEN_AT_START:
                for first in open_connections_at_start(origin):
                    for second in open_connections_at_start(first):
                        if second == first:
                            continue
                        text = template.format(a=LOCATIONS[first]["aliases"][0], b=LOCATIONS[second]["aliases"][0])
                        with self.subTest(text=text, origin=origin):
                            state = new_game_state()
                            state.player_location = origin
                            record = process_action(text, state)
                            self.assertTrue(record.accepted, record.response)
                            self.assertEqual(record.kind, "sequence")
                            self.assertEqual(state.player_location, second)
                            moves = [e for e in state.event_history.snapshot() if e.event_type == "player_moved"]
                            self.assertEqual([e.details["to_location_id"] for e in moves], [first, second])

    def test_a_failed_step_moves_nothing(self) -> None:
        # A valid first step, then a place the first stop doesn't connect to.
        cases = [
            (origin, first, second)
            for origin in OPEN_AT_START
            for first in open_connections_at_start(origin)
            for second in OPEN_AT_START
            if second not in open_connections_at_start(first)
        ]
        self.assertTrue(cases)
        for origin, first, second in cases:
            with self.subTest(origin=origin, first=first, second=second):
                state = new_game_state()
                state.player_location = origin
                before = world(state)
                record = process_action(
                    f"go to {LOCATIONS[first]['name']} and then to {LOCATIONS[second]['name']}", state
                )
                self.assertFalse(record.accepted)
                self.assertTrue(record.response.startswith("You haven't moved. "))
                self.assertEqual(world(state), before)

    def test_a_locked_step_fails_with_the_locked_message(self) -> None:
        for location_id in LOCKED:
            state = new_game_state()
            gate = next(p for p in OPEN_AT_START if location_id in LOCATIONS[p]["connections"])
            route = shortest_route(state.player_location, gate, state)
            steps = " and then to ".join(LOCATIONS[p]["name"] for p in (*route, location_id))
            before = world(state)
            record = process_action(f"go to {steps}", state)
            self.assertFalse(record.accepted)
            self.assertIn(LOCATIONS[location_id]["locked_message"], record.response)
            self.assertEqual(world(state), before)

    def test_a_sequence_can_reach_the_goal_and_win(self) -> None:
        state = unlocked_state()
        route = shortest_route(state.player_location, GOAL, state)
        record = process_action("go to " + " and then to ".join(LOCATIONS[p]["name"] for p in route), state)
        self.assertTrue(record.accepted, record.response)
        self.assertIn("Case solved", record.response)

    def test_mixed_requests_are_not_taken_as_moves(self) -> None:
        state = new_game_state()
        record = process_action("go to the clinic and investigate", state)
        self.assertEqual(state.player_location, "clinic")
        self.assertIn(LOCATIONS["clinic"]["clue_text"], record.response)


class RouteQuestionTests(unittest.TestCase):
    def test_new_route_phrasings_answer_and_never_move(self) -> None:
        state = unlocked_state()
        for target in open_locations(state):
            for phrasing in ROUTE_PHRASINGS:
                text = phrasing.format(name=LOCATIONS[target]["name"])
                with self.subTest(text=text):
                    state.player_location = next(p for p in open_locations(state) if p != target)
                    before = world(state)
                    record = process_action(text, state)
                    self.assertEqual(record.kind, "route")
                    route = shortest_route(state.player_location, target, state)
                    self.assertEqual(
                        record.response, "Go to " + ", then ".join(LOCATIONS[p]["name"] for p in route) + "."
                    )
                    self.assertEqual(world(state), before)

    def test_new_route_phrasings_keep_locked_places_hidden(self) -> None:
        for location_id in LOCKED:
            for phrasing in ROUTE_PHRASINGS:
                with self.subTest(text=phrasing):
                    state = new_game_state()
                    record = process_action(phrasing.format(name=LOCATIONS[location_id]["name"]), state)
                    self.assertEqual(record.response, LOCATIONS[location_id]["locked_message"])


class PlaceTypoTests(unittest.TestCase):
    def test_town_is_an_alias_for_the_town_square(self) -> None:
        state = new_game_state()
        state.player_location = "clinic"
        process_action("go to town", state)
        self.assertEqual(state.player_location, "town_square")

    def test_every_open_place_typo_asks_and_yes_moves(self) -> None:
        state = unlocked_state()
        for target in open_locations(state):
            word = LOCATIONS[target]["aliases"][0].split()[-1]
            if len(word) < 5:
                word = max((a.split()[-1] for a in LOCATIONS[target]["aliases"]), key=len)
            typo = word[:2] + word[3:]
            with self.subTest(target=target, typo=typo):
                state.player_location = next(p for p in LOCATIONS[target]["connections"] if is_location_open(state, p))
                session = InputSession(state)
                asked = session.handle(f"go to {typo}")
                self.assertEqual(asked.text, f"Did you mean {LOCATIONS[target]['name']}?")
                session.handle("yes")
                self.assertEqual(state.player_location, target)
                self.assertEqual(state.action_history[-1].raw_text, f"go to {typo}")

    def test_play_test_transcript_typo_and_sequence(self) -> None:
        state = new_game_state()
        state.player_location = "observatory"
        session = InputSession(state)
        self.assertEqual(session.handle("go to clinc and then to town").text, "Did you mean North Clinic?")
        session.handle("yes")
        self.assertEqual(state.player_location, "town_square")

    def test_route_question_typos_are_also_caught(self) -> None:
        state = new_game_state()
        self.assertEqual(process_action("how do I get to the obsrvatory?", state).response,
                         "Did you mean Hilltop Observatory?")

    def test_locked_place_typos_are_never_suggested(self) -> None:
        for location_id in LOCKED:
            for alias in LOCATIONS[location_id]["aliases"]:
                word = alias.split()[-1]
                if len(word) < 5:
                    continue
                typo = word[:2] + word[3:]
                with self.subTest(typo=typo):
                    state = new_game_state()
                    record = process_action(f"go to {typo}", state)
                    self.assertNotIn(LOCATIONS[location_id]["name"], record.response)
                    record_story_beat(state, UNLOCKS[location_id])
                    record = process_action(f"go to {typo}", state)
                    self.assertEqual(record.response, f"Did you mean {LOCATIONS[location_id]['name']}?")

    def test_never_guesses_between_two_places(self) -> None:
        observatory = LOCATIONS["observatory"]
        with patch.dict(observatory, {"aliases": (*observatory["aliases"], "clinox")}):
            state = new_game_state()
            before = world(state)
            record = process_action("go to clinix", state)
        self.assertFalse(record.accepted)
        self.assertIn("Hilltop Observatory or North Clinic", record.response)
        self.assertEqual(world(state), before)

    def test_no_to_a_place_suggestion_does_nothing(self) -> None:
        state = new_game_state()
        session = InputSession(state)
        session.handle("go to clinc")
        before = world(state)
        self.assertEqual(session.handle("no").text, "All right, nothing was done.")
        self.assertEqual(world(state), before)


class NewGameTests(unittest.TestCase):
    def test_new_game_asks_first_and_no_keeps_the_game(self) -> None:
        for answer, expected in (("no", NEW_GAME_KEPT), ("nope", NEW_GAME_KEPT)):
            state = new_game_state()
            session = InputSession(state)
            self.assertEqual(session.handle("new game").text, NEW_GAME_QUESTION)
            output = session.handle(answer)
            self.assertFalse(output.new_game)
            self.assertEqual(output.text, expected)

    def test_yes_asks_main_to_start_over(self) -> None:
        for command in ("new game", "New game.", "start over", "restart"):
            session = InputSession(new_game_state())
            self.assertEqual(session.handle(command).text, NEW_GAME_QUESTION)
            self.assertTrue(session.handle("yes").new_game)

    def test_another_input_drops_the_question_and_is_played(self) -> None:
        state = new_game_state()
        session = InputSession(state)
        session.handle("new game")
        output = session.handle("investigate")
        self.assertFalse(output.new_game)
        self.assertEqual(output.text, LOCATIONS["town_square"]["clue_text"])

    def test_new_game_works_after_the_win_and_is_mentioned(self) -> None:
        state = unlocked_state()
        route = shortest_route(state.player_location, GOAL, state)
        win = process_action("go to " + " and then to ".join(LOCATIONS[p]["name"] for p in route), state)
        self.assertIn("new game", win.response)
        self.assertIn("new game", CASE_SOLVED_REPLY)
        session = InputSession(state)
        self.assertEqual(session.handle("look around").text, CASE_SOLVED_REPLY)
        self.assertEqual(session.handle("new game").text, NEW_GAME_QUESTION)
        self.assertTrue(session.handle("yes").new_game)

    def test_backup_renames_with_date_and_time_and_never_overwrites(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "game_state.json"
            self.assertIsNone(backup_save(path))
            now = datetime(2026, 12, 11, 19, 30, 5)
            names = []
            for content in ("first", "second"):
                path.write_text(content, encoding="utf-8")
                names.append(backup_save(path, now))
            self.assertEqual(names[0].name, "game_state_2026-12-11_19-30-05.json")
            self.assertEqual(names[1].name, "game_state_2026-12-11_19-30-05_2.json")
            self.assertEqual(names[0].read_text(encoding="utf-8"), "first")
            self.assertEqual(names[1].read_text(encoding="utf-8"), "second")
            self.assertFalse(path.exists())

    def test_start_new_game_keeps_the_old_save_and_starts_fresh(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "game_state.json"
            old = new_game_state()
            process_action("investigate", old)
            save_game(old, path)
            old_bytes = path.read_bytes()
            state, backup = main.start_new_game(path)
            self.assertEqual(backup.read_bytes(), old_bytes)
            self.assertEqual(sorted(p.name for p in Path(directory).iterdir()),
                             sorted([path.name, backup.name]))
            self.assertEqual(load_game(path).to_dict(), state.to_dict())
            self.assertEqual(state.player_location, new_game_state().player_location)
            self.assertEqual(list(state.player_knowledge_ids), [])
            self.assertEqual(state.event_history.snapshot(), ())

    def test_start_new_game_without_a_save(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "game_state.json"
            state, backup = main.start_new_game(path)
            self.assertIsNone(backup)
            self.assertTrue(path.exists())
            self.assertEqual(state.player_location, new_game_state().player_location)


class LockedPlacesHiddenTests(unittest.TestCase):
    """H6: before an unlock, a locked place's name appears nowhere the player or AI can see."""

    def assert_hidden(self, text: str) -> None:
        for location_id in LOCKED:
            location = LOCATIONS[location_id]
            self.assertNotIn(location["name"].lower(), text.lower())

    def test_locations_list_help_and_examples(self) -> None:
        state = new_game_state()
        self.assert_hidden(main.locations_line(state))
        for text in (HELP_TEXT, GENERAL_FALLBACK, QUESTION_REPLY):
            self.assert_hidden(text)
        unlocked = unlocked_state()
        for location_id in LOCKED:
            self.assertIn(LOCATIONS[location_id]["name"], main.locations_line(unlocked))

    def test_route_answers_from_everywhere(self) -> None:
        for origin in OPEN_AT_START:
            for target in OPEN_AT_START:
                for phrasing in ROUTE_PHRASINGS:
                    with self.subTest(origin=origin, target=target, phrasing=phrasing):
                        state = new_game_state()
                        state.player_location = origin
                        self.assert_hidden(process_action(phrasing.format(name=LOCATIONS[target]["name"]), state).response)
                state = new_game_state()
                state.player_location = origin
                if target != origin:
                    self.assert_hidden(process_action(f"go to {LOCATIONS[target]['name']}", state).response)
            state = new_game_state()
            state.player_location = origin
            for text in ("where is everyone?", "where am I?", "look around", "hint", "help"):
                self.assert_hidden(InputSession(state).handle(text).text)

    def test_ai_and_dialogue_context(self) -> None:
        state = new_game_state()
        self.assert_hidden(_ai_request("where can I go?", state).context_json)
        for character_id in ("mara_vale", "sami_reed", "orin_bell"):
            self.assert_hidden(dialogue_request("where is he?", character_id, state).context_json)
        unlocked = unlocked_state()
        context = json.loads(_ai_request("where can I go?", unlocked).context_json)
        self.assertIn(GOAL, [entry["id"] for entry in context["locations"]])


if __name__ == "__main__":
    unittest.main()

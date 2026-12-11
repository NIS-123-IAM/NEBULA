"""Milestone 3.3 Part D: name and verb typos, and "where is everyone"."""

import unittest
from unittest.mock import patch

import game.engine as engine
from game.content import CHARACTERS, LOCATIONS, MISSING_PERSON
from game.engine import _correct_verb_typo, process_action
from game.session import InputSession
from game.state import new_game_state


def typos_of(word: str) -> list[str]:
    """Deterministic one-edit typos: a dropped middle letter and a swapped pair."""
    dropped = word[:2] + word[3:]
    swapped = word[0] + word[2] + word[1] + word[3:]
    return [typo for typo in (dropped, swapped) if typo != word]


def world(state) -> dict:
    data = state.to_dict()
    data.pop("action_history")
    return data


class NameTypoTests(unittest.TestCase):
    def test_every_character_name_typo_asks_did_you_mean_and_yes_acts(self) -> None:
        for character_id, character in CHARACTERS.items():
            first = character["name"].split()[0].lower()
            for typo in typos_of(first):
                with self.subTest(typo=typo):
                    state = new_game_state()
                    state.player_location = character["location"]
                    session = InputSession(state)
                    before = world(state)
                    asked = session.handle(f"talk to {typo}")
                    self.assertEqual(asked.text, f"Did you mean {character['name']}?")
                    self.assertEqual(world(state), before)
                    answered = session.handle("yes")
                    self.assertEqual(answered.text, character["dialogue"])
                    self.assertEqual(state.action_history[-1].kind, "talk")
                    self.assertEqual(state.action_history[-1].target, character_id)

    def test_no_to_did_you_mean_does_nothing(self) -> None:
        state = new_game_state()
        session = InputSession(state)
        session.handle("talk to mra")
        before = world(state)
        self.assertEqual(session.handle("no").text, "All right, nothing was done.")
        self.assertEqual(world(state), before)

    def test_name_typos_in_other_person_slots(self) -> None:
        state = new_game_state()
        for text in ("ask mra about the storm", "where is mra?", "mra, hello", "confront mra", "hi mra"):
            with self.subTest(text=text):
                record = process_action(text, state)
                self.assertEqual(record.response, "Did you mean Mara Vale?")

    def test_never_guesses_between_two_names(self) -> None:
        state = new_game_state()
        with patch.dict(engine._NAME_WORDS, {"mora": {"orin_bell"}}):
            before = world(state)
            record = process_action("talk to mra", state)
        self.assertFalse(record.accepted)
        self.assertEqual(record.kind, "unknown")
        self.assertIn("Mara Vale or Orin Bell", record.response)
        self.assertEqual(world(state), before)

    def test_correct_names_and_non_names_are_left_alone(self) -> None:
        state = new_game_state()
        for text in ("talk to mara", "talk to the clinic", "ask about the log", "where is voss?"):
            with self.subTest(text=text):
                self.assertNotEqual(process_action(text, state).response, "Did you mean Mara Vale?")


class VerbTypoTests(unittest.TestCase):
    def test_close_verb_typos_are_corrected(self) -> None:
        cases = {
            "tlak to mara": "talk to mara", "investgate": "investigate", "serach": "search",
            "lok around": "look around", "exmaine": "examine", "wlak to the clinic": "walk to the clinic",
            "tel mara about the notice": "tell mara about the notice", "confornt orin": "confront orin",
        }
        for typed, expected in cases.items():
            with self.subTest(typed=typed):
                self.assertEqual(_correct_verb_typo(typed), expected)

    def test_known_words_and_far_words_are_not_changed(self) -> None:
        for text in ("how do I get to the clinic?", "what now", "lock the door", "go to the clinic",
                     "help", "who is here?", "mara, hello", "xyzzy", "tell mara", "had a look"):
            with self.subTest(text=text):
                self.assertEqual(_correct_verb_typo(text), text)

    def test_corrected_verb_acts_through_normal_validation(self) -> None:
        state = new_game_state()
        record = process_action("investgate", state)
        self.assertTrue(record.accepted, record.reason)
        self.assertEqual(record.response, LOCATIONS["town_square"]["clue_text"])
        record = process_action("tlak to mara", state)
        self.assertEqual(record.response, CHARACTERS["mara_vale"]["dialogue"])
        record = process_action("wlak to the observatory", state)
        self.assertFalse(record.accepted)
        self.assertEqual(state.player_location, "town_square")


class EveryoneTests(unittest.TestCase):
    def test_where_is_everyone_lists_every_character_and_never_voss(self) -> None:
        for location_id in ("town_square", "clinic", "observatory"):
            for text in ("where is everyone?", "where are the others", "others location",
                         "where is everybody", "Where are the other people?"):
                with self.subTest(location=location_id, text=text):
                    state = new_game_state()
                    state.player_location = location_id
                    before = world(state)
                    record = process_action(text, state)
                    self.assertTrue(record.accepted)
                    for character in CHARACTERS.values():
                        self.assertIn(character["name"], record.response)
                        self.assertIn(LOCATIONS[character["location"]]["name"], record.response)
                    self.assertNotIn("Voss", record.response)
                    self.assertNotIn(LOCATIONS[MISSING_PERSON["location"]]["name"], record.response)
                    self.assertEqual(world(state), before)

    def test_everyone_question_replaces_a_pending_clarification(self) -> None:
        state = new_game_state()
        session = InputSession(state)
        session.handle("talk to mra")
        self.assertIsNotNone(session.pending)
        output = session.handle("where is everyone?")
        self.assertIn("Orin Bell", output.text)
        self.assertIsNone(session.pending)


if __name__ == "__main__":
    unittest.main()

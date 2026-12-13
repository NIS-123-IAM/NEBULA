"""Milestone 3.3 Part E: tiered hints that nudge without giving the answer."""

import json
import re
import tempfile
import unittest
from pathlib import Path

from game.content import HINT_AFTER_INPUTS, HINTS, LOCATIONS, MISSING_PERSON, SECRETS
from game.engine import CASE_SOLVED_REPLY, process_action, record_story_beat
from game.hints import current_stage
from game.session import InputSession
from game.state import new_game_state
from game.state_store import load_game, save_game

STAGES = {stage["id"]: stage for stage in HINTS}
LOCATION_TERMS = next(secret for secret in SECRETS if secret["id"] == "voss_location")["terms"]


def hint_text(output) -> str:
    return output.text.split("Hint: ", 1)[1]


def stage_id(state) -> str | None:
    stage = current_stage(state)
    return stage["id"] if stage else None


class StageTests(unittest.TestCase):
    def test_stage_follows_story_progress(self) -> None:
        state = new_game_state()
        self.assertEqual(stage_id(state), "start")
        process_action("investigate", state)
        self.assertEqual(stage_id(state), "no_suspect")
        record_story_beat(state, "sami_confession")
        self.assertEqual(stage_id(state), "sami_stuck")
        state.player_location = "observatory"
        process_action("look around", state)
        self.assertEqual(stage_id(state), "orin_slip")
        record_story_beat(state, "orin_confession")
        self.assertIsNone(stage_id(state))

    def test_path_b_unlock_finishes_every_stage(self) -> None:
        state = new_game_state()
        process_action("investigate", state)
        record_story_beat(state, "mara_deduction")
        self.assertIsNone(stage_id(state))

    def test_key_ring_before_sami_still_points_at_sami(self) -> None:
        state = new_game_state()
        state.player_location = "observatory"
        process_action("look around", state)
        process_action("investigate", state)
        self.assertEqual(stage_id(state), "no_suspect")


class HintCommandTests(unittest.TestCase):
    def test_levels_escalate_then_repeat_and_restart_on_a_new_stage(self) -> None:
        state = new_game_state()
        session = InputSession(state)
        levels = STAGES["start"]["levels"]
        shown = [hint_text(session.handle("hint")) for _ in range(4)]
        self.assertEqual(shown, [*levels, levels[-1]])
        session.handle("investigate")
        # Holding a clue but never having shown one, the teaching hint comes first, once.
        self.assertEqual(hint_text(session.handle("hint")), STAGES["show_how"]["levels"][0])
        self.assertEqual(hint_text(session.handle("hint")), STAGES["no_suspect"]["levels"][0])

    def test_safety_net_follows_an_exhausted_stage(self) -> None:
        state = new_game_state()
        process_action("investigate", state)
        record_story_beat(state, "sami_confession")
        state.player_location = "observatory"
        process_action("look around", state)
        process_action("investigate", state)  # the signal: Path B needs it
        session = InputSession(state)
        self.assertEqual(hint_text(session.handle("hint")), STAGES["show_how"]["levels"][0])
        for level in STAGES["orin_slip"]["levels"]:
            self.assertEqual(hint_text(session.handle("hint")), level)
        self.assertEqual(hint_text(session.handle("hint")), STAGES["find_location"]["levels"][0])

    def test_safety_net_waits_for_the_signal(self) -> None:
        state = new_game_state()
        process_action("investigate", state)
        session = InputSession(state)
        levels = STAGES["no_suspect"]["levels"]
        shown = [hint_text(session.handle("hint")) for _ in range(len(levels) + 2)]
        self.assertEqual(shown, [STAGES["show_how"]["levels"][0], *levels, levels[-1]])

    def test_hint_requests_and_typos_change_nothing(self) -> None:
        for text in ("hint", "Hint?", "give me a hint", "hnit", "hints"):
            with self.subTest(text=text):
                state = new_game_state()
                before = state.to_dict()
                output = InputSession(state).handle(text)
                self.assertTrue(output.text.startswith("Hint: "))
                self.assertEqual(state.to_dict(), before)

    def test_after_an_unlock_the_hint_points_to_the_open_place(self) -> None:
        # Regression (live run): this said "The case is solved" before the win.
        goal = LOCATIONS[MISSING_PERSON["location"]]["name"]
        for beat_id in ("mara_deduction", "orin_confession"):
            with self.subTest(beat=beat_id):
                state = new_game_state()
                session = InputSession(state)
                self.assertNotIn(goal, hint_text(session.handle("hint")))
                record_story_beat(state, beat_id)
                text = hint_text(session.handle("hint"))
                self.assertIn(goal, text)
                self.assertNotIn("solved", text.lower())

    def test_after_the_win_there_are_no_hints(self) -> None:
        state = new_game_state()
        record_story_beat(state, "mara_deduction")
        state.player_location = "observatory"
        process_action(f"go to {LOCATIONS[MISSING_PERSON['location']]['name']}", state)
        session = InputSession(state)
        self.assertEqual(session.handle("hint").text, CASE_SOLVED_REPLY)
        for _ in range(HINT_AFTER_INPUTS + 1):
            self.assertNotIn("Hint: ", session.handle("look around").text)


class AutoHintTests(unittest.TestCase):
    def test_hint_appears_after_a_stretch_without_progress(self) -> None:
        state = new_game_state()
        session = InputSession(state)
        for _ in range(HINT_AFTER_INPUTS - 1):
            self.assertNotIn("Hint: ", session.handle("look around").text)
        output = session.handle("look around")
        self.assertEqual(hint_text(output), STAGES["start"]["levels"][0])
        for _ in range(HINT_AFTER_INPUTS - 1):
            self.assertNotIn("Hint: ", session.handle("look around").text)
        self.assertEqual(hint_text(session.handle("look around")), STAGES["start"]["levels"][1])

    def test_progress_resets_the_stretch(self) -> None:
        state = new_game_state()
        session = InputSession(state)
        for _ in range(HINT_AFTER_INPUTS - 1):
            session.handle("look around")
        self.assertNotIn("Hint: ", session.handle("investigate").text)
        for _ in range(HINT_AFTER_INPUTS - 1):
            self.assertNotIn("Hint: ", session.handle("look around").text)

    def test_control_words_and_help_do_not_count(self) -> None:
        state = new_game_state()
        session = InputSession(state)
        for _ in range(HINT_AFTER_INPUTS * 2):
            for text in ("help", "cancel", ""):
                output = session.handle(text)
                self.assertNotIn("Hint: ", output.text or "")


class ShowHintTests(unittest.TestCase):
    """Follow-up 3: a hint that teaches showing evidence, without naming what or to whom."""

    TEXT = STAGES["show_how"]["levels"][0]

    def test_no_teaching_hint_before_the_player_holds_a_clue(self) -> None:
        session = InputSession(new_game_state())
        for _ in range(4):
            self.assertNotEqual(hint_text(session.handle("hint")), self.TEXT)

    def test_it_appears_once_a_clue_is_held_and_nothing_was_shown(self) -> None:
        state = new_game_state()
        session = InputSession(state)
        session.handle("investigate")
        self.assertEqual(hint_text(session.handle("hint")), self.TEXT)

    def test_it_also_comes_unasked_after_a_stretch_without_progress(self) -> None:
        state = new_game_state()
        session = InputSession(state)
        session.handle("investigate")
        outputs = [session.handle("look around") for _ in range(HINT_AFTER_INPUTS)]
        self.assertEqual(hint_text(outputs[-1]), self.TEXT)

    def test_it_comes_only_once_per_session_so_stage_hints_still_follow(self) -> None:
        state = new_game_state()
        session = InputSession(state)
        session.handle("investigate")
        shown = [hint_text(session.handle("hint")) for _ in range(6)]
        self.assertEqual(shown.count(self.TEXT), 1)

    def test_it_stops_once_the_player_has_shown_something(self) -> None:
        for how in ("click", "typed show", "typed tell"):
            with self.subTest(how=how):
                state = new_game_state()
                session = InputSession(state)
                session.handle("investigate")
                if how == "click":
                    from game.engine import show_items

                    session.handle_show("mara_vale", show_items(state)[0].knowledge_id)
                elif how == "typed show":
                    session.handle("show mara the notice")
                else:
                    session.handle("tell mara about the notice")
                for fresh in (session, InputSession(state)):  # also after a reload
                    shown = [hint_text(fresh.handle("hint")) for _ in range(5)]
                    self.assertNotIn(self.TEXT, shown)

    def test_it_names_no_clue_and_no_person(self) -> None:
        from game.content import CHARACTERS

        lowered = self.TEXT.lower()
        for character in CHARACTERS.values():
            for alias in (character["name"], *character["aliases"]):
                self.assertNotIn(alias.lower(), lowered)
        for word in ("notice", "log", "signal", "bell", "key"):
            self.assertNotIn(word, lowered)
        self.assertIn("Show button", self.TEXT)  # Godot
        self.assertIn("type: show", self.TEXT)  # terminal

    def test_it_comes_from_the_story_file(self) -> None:
        story = (Path(__file__).resolve().parents[1] / "NEBULA-story.md").read_text(encoding="utf-8")
        self.assertIn(f'"{self.TEXT}"', story)


class HintSafetyTests(unittest.TestCase):
    def test_hints_never_call_orin_guilty_or_reveal_where_voss_is(self) -> None:
        goal = LOCATIONS[MISSING_PERSON["location"]]
        for stage in HINTS:
            for text in stage["levels"]:
                with self.subTest(hint=text):
                    lowered = text.lower()
                    for word in ("guilty", "culprit", "kidnap", "lied", "liar"):
                        self.assertNotIn(word, lowered)
                    self.assertNotIn(goal["name"].lower(), lowered)
                    # As in dialogue validation, names of places the player can visit
                    # ("Hilltop Observatory") are not secret terms.
                    for location in LOCATIONS.values():
                        if location is not goal:
                            lowered = lowered.replace(location["name"].lower(), " ")
                    for term in LOCATION_TERMS:
                        self.assertIsNone(re.search(rf"\b{re.escape(term)}\b", lowered), term)

    def test_hint_progress_is_session_only_and_never_saved(self) -> None:
        state = new_game_state()
        session = InputSession(state)
        session.handle("hint")
        session.handle("hint")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(state, path)
            self.assertNotIn("hint", path.read_text(encoding="utf-8").lower())
            loaded = load_game(path)
        self.assertEqual(hint_text(InputSession(loaded).handle("hint")), STAGES["start"]["levels"][0])


if __name__ == "__main__":
    unittest.main()

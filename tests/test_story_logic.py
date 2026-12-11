"""Milestone 3.3 Part B: deterministic story logic, both paths to the win."""

import itertools
import json
import tempfile
import unittest
from pathlib import Path

from game.content import CHARACTERS, ENDING, LOCATIONS, MISSING_PERSON, ORIN_EVIDENCE, STORY_BEATS
from game.engine import CASE_SOLVED_REPLY, MISSING_PERSON_ANSWER, process_action, record_story_beat
from game.state import new_game_state
from game.state_store import load_game, save_game
from game.story import beat_happened, case_solved, is_location_open, unlock_path

GOAL = MISSING_PERSON["location"]
GOAL_NAME = LOCATIONS[GOAL]["name"]
SAMI = CHARACTERS["sami_reed"]
ORIN = CHARACTERS["orin_bell"]
MARA = CHARACTERS["mara_vale"]

PATH_A = (
    "investigate", "go to clinic", "investigate", "talk to sami", "talk to sami", "talk to sami",
    "go to observatory", "look around", "confront orin", f"go to {GOAL_NAME}",
)
PATH_B = (
    "go to clinic", "go to observatory", "investigate", "go to clinic", "go to square",
    "tell mara about the signal", "go to clinic", "go to observatory", f"go to {GOAL_NAME}",
)


def play(commands, state=None):
    state = state or new_game_state()
    records = [process_action(command, state) for command in commands]
    return state, records


def quoted(character: dict, text: str) -> str:
    return f'{character["name"]}: "{text}"'


def acquire(state, label: str) -> None:
    """Gain one piece of Orin's evidence the way a player would."""
    if label == "clinic_log":
        state.player_location = "clinic"
        process_action("investigate", state)
    elif label == "observatory_signal":
        state.player_location = "observatory"
        process_action("investigate", state)
    elif label == "belled_key_ring":
        state.player_location = "observatory"
        process_action("look around", state)
    else:
        beat_id = next(beat_id for beat_id, beat in STORY_BEATS.items() if beat["label"] == label)
        record_story_beat(state, beat_id)


def events_of(state, event_type: str) -> list:
    return [event for event in state.event_history.snapshot() if event.event_type == event_type]


class WinTests(unittest.TestCase):
    def assert_won(self, state, final, path: str) -> None:
        self.assertTrue(final.accepted, final.reason)
        self.assertEqual(state.player_location, GOAL)
        self.assertTrue(case_solved(state))
        solved = events_of(state, "case_solved")
        self.assertEqual(len(solved), 1)
        self.assertEqual(solved[0].details["path"], path)
        for key in ("arrival", "greeting", "notebook", "closing", "solved"):
            self.assertIn(ENDING[key], final.response)
        self.assertIn(ENDING[f"path_{path.lower()}"], final.response)
        other = "b" if path == "A" else "a"
        self.assertNotIn(ENDING[f"path_{other}"], final.response)

    def test_scripted_path_a_win_without_ai(self) -> None:
        state, records = play(PATH_A)
        self.assertTrue(beat_happened(state, "sami_confession"))
        self.assertTrue(beat_happened(state, "orin_confession"))
        self.assertFalse(beat_happened(state, "mara_deduction"))
        self.assertEqual(unlock_path(state, GOAL), "A")
        self.assert_won(state, records[-1], "A")

    def test_scripted_path_b_win_without_ai(self) -> None:
        state, records = play(PATH_B)
        self.assertTrue(beat_happened(state, "mara_deduction"))
        self.assertFalse(beat_happened(state, "orin_confession"))
        self.assertEqual(unlock_path(state, GOAL), "B")
        self.assert_won(state, records[-1], "B")

    def test_ending_prefers_path_a_when_orin_confessed_after_mara(self) -> None:
        state, _ = play(PATH_B[:-1])
        for label in ORIN_EVIDENCE[:3]:
            acquire(state, label)
        state.player_location = "observatory"
        process_action("confront orin", state)
        self.assertEqual(unlock_path(state, GOAL), "B")
        final = process_action(f"go to {GOAL_NAME}", state)
        self.assert_won(state, final, "A")

    def test_after_the_win_every_input_says_the_case_is_solved(self) -> None:
        state, _ = play(PATH_B)
        before = state.to_dict()
        for command in ("look around", "go to clinic", "talk to orin", "where is voss?", "hint"):
            record = process_action(command, state)
            self.assertFalse(record.accepted)
            self.assertEqual(record.response, CASE_SOLVED_REPLY)
        after = state.to_dict()
        self.assertEqual(len(after["action_history"]), len(before["action_history"]) + 5)
        after["action_history"] = before["action_history"]
        self.assertEqual(after, before)

    def test_where_is_voss_is_answered_only_after_an_unlock(self) -> None:
        for commands in (PATH_A[:-1], PATH_B[:-1]):
            state = new_game_state()
            self.assertEqual(process_action("where is voss?", state).response, MISSING_PERSON_ANSWER)
            play(commands, state)
            self.assertEqual(
                process_action("where is voss?", state).response,
                f"{MISSING_PERSON['short_name']} should be at the {GOAL_NAME}.",
            )


class LockTests(unittest.TestCase):
    def test_station_is_locked_until_either_path_unlocks_it(self) -> None:
        for commands in (PATH_A[:-1], PATH_B[:-1]):
            state = new_game_state()
            locked_at = None
            for command in commands:
                if not is_location_open(state, GOAL) and state.player_location == "observatory":
                    record = process_action(f"go to {GOAL_NAME}", state)
                    self.assertEqual(record.response, LOCATIONS[GOAL]["locked_message"])
                    locked_at = record
                process_action(command, state)
            self.assertIsNotNone(locked_at)
            self.assertTrue(is_location_open(state, GOAL))
            self.assertEqual(len(events_of(state, "location_unlocked")), 1)

    def test_unlock_response_names_the_way(self) -> None:
        state, records = play(PATH_B[:6])
        self.assertIn(f"You now know the way to the {GOAL_NAME}", records[-1].response)


class SamiTests(unittest.TestCase):
    def test_third_calm_conversation_brings_the_confession(self) -> None:
        state = new_game_state()
        state.player_location = SAMI["location"]
        for _ in range(2):
            early = process_action("talk to sami", state)
            self.assertFalse(beat_happened(state, "sami_confession"))
            self.assertNotIn(STORY_BEATS["sami_confession"]["text"], early.response)
        third = process_action("talk to sami", state)
        self.assertTrue(beat_happened(state, "sami_confession"))
        self.assertIn(quoted(SAMI, STORY_BEATS["sami_confession"]["text"]), third.response)
        fourth = process_action("talk to sami", state)
        self.assertNotIn(STORY_BEATS["sami_confession"]["text"], fourth.response)
        self.assertEqual(len(events_of(state, "story_beat")), 1)

    def test_confrontational_talks_do_not_earn_trust(self) -> None:
        state = new_game_state()
        state.player_location = SAMI["location"]
        for command in ("talk to sami, you liar", "ask sami why he is lying", "talk to sami"):
            process_action(command, state)
        self.assertFalse(beat_happened(state, "sami_confession"))
        tones = [event.details["tone"] for event in events_of(state, "character_conversation")]
        self.assertEqual(tones, ["pressed", "pressed", "calm"])
        process_action("talk to sami", state)
        self.assertFalse(beat_happened(state, "sami_confession"))
        process_action("talk to sami", state)
        self.assertTrue(beat_happened(state, "sami_confession"))

    def test_showing_the_clinic_log_brings_reaction_and_confession_at_once(self) -> None:
        for command in ("show sami the clinic log", "tell sami about the log", "confront sami with the log"):
            with self.subTest(command=command):
                state = new_game_state()
                acquire(state, "clinic_log")
                record = process_action(command, state)
                self.assertTrue(record.accepted, record.reason)
                self.assertIn(quoted(SAMI, SAMI["reactions"]["clinic_log"]), record.response)
                self.assertIn(quoted(SAMI, STORY_BEATS["sami_confession"]["text"]), record.response)
                self.assertTrue(beat_happened(state, "sami_confession"))

    def test_other_evidence_does_not_make_sami_confess(self) -> None:
        state = new_game_state()
        process_action("investigate", state)
        state.player_location = SAMI["location"]
        process_action("tell sami about the notice", state)
        record = process_action("confront sami", state)
        self.assertFalse(beat_happened(state, "sami_confession"))
        self.assertIn(quoted(SAMI, SAMI["pressed_line"]), record.response)

    def test_sami_is_truthful(self) -> None:
        # Sami never lies: he has no deflections, and his confession is a claim the
        # player may pass on, recorded only from his own participation.
        self.assertNotIn("deflections", SAMI)
        state = new_game_state()
        knowledge_id = record_story_beat(state, "sami_confession")
        item = state._knowledge_base.get(knowledge_id)
        self.assertTrue(item.permitted_to_share)
        self.assertIsNone(item.contradicts_knowledge_id)
        self.assertIn("bell", item.content)
        self.assertIn("Sami Reed's confession", ORIN_EVIDENCE)


class OrinTests(unittest.TestCase):
    def confront_with(self, labels) -> tuple:
        state = new_game_state()
        for label in labels:
            acquire(state, label)
        state.player_location = ORIN["location"]
        return state, process_action("confront orin", state)

    def test_deflection_tiers_and_confession_for_every_evidence_combination(self) -> None:
        calm, quiet = (line for _, line in ORIN["deflections"])
        for size in range(len(ORIN_EVIDENCE) + 1):
            for labels in itertools.combinations(ORIN_EVIDENCE, size):
                with self.subTest(evidence=labels):
                    state, record = self.confront_with(labels)
                    self.assertTrue(record.accepted, record.reason)
                    if size <= 1:
                        self.assertIn(quoted(ORIN, calm), record.response)
                    elif size == 2:
                        self.assertIn(quoted(ORIN, quiet), record.response)
                    if size < 3:
                        self.assertFalse(beat_happened(state, "orin_confession"))
                        self.assertFalse(is_location_open(state, GOAL))
                    else:
                        self.assertIn(quoted(ORIN, STORY_BEATS["orin_confession"]["text"]), record.response)
                        self.assertIn(GOAL_NAME, record.response)
                        self.assertEqual(unlock_path(state, GOAL), "A")

    def test_talking_never_makes_orin_confess(self) -> None:
        state = new_game_state()
        for label in ORIN_EVIDENCE:
            acquire(state, label)
        state.player_location = ORIN["location"]
        for _ in range(4):
            record = process_action("talk to orin", state)
            self.assertNotIn(STORY_BEATS["orin_confession"]["text"], record.response)
        self.assertFalse(beat_happened(state, "orin_confession"))

    def test_showing_evidence_is_a_confrontation(self) -> None:
        state = new_game_state()
        for label in ORIN_EVIDENCE[:2]:
            acquire(state, label)
        state.player_location = ORIN["location"]
        quiet = ORIN["deflections"][-1][1]
        record = process_action("show orin the clinic log", state)
        self.assertIn(quoted(ORIN, quiet), record.response)
        acquire(state, "belled_key_ring")
        record = process_action("show orin the key ring", state)
        self.assertTrue(beat_happened(state, "orin_confession"))
        self.assertIn(STORY_BEATS["orin_confession"]["text"], record.response)

    def test_after_confessing_orin_has_nothing_more(self) -> None:
        state, _ = self.confront_with(ORIN_EVIDENCE)
        record = process_action("accuse orin", state)
        self.assertIn("nothing more to add", record.response)
        self.assertEqual(len([e for e in events_of(state, "story_beat")
                              if e.details["beat_id"] == "orin_confession"]), 1)


class MaraTests(unittest.TestCase):
    def test_only_the_signal_makes_mara_name_the_station(self) -> None:
        state = new_game_state()
        for label in ("clinic_log", "observatory_signal"):
            acquire(state, label)
        process_action("go to clinic", state)
        state.player_location = MARA["location"]
        process_action("investigate", state)
        for command in ("tell mara about the notice", "tell mara about the log"):
            process_action(command, state)
            self.assertFalse(beat_happened(state, "mara_deduction"))
        record = process_action("tell mara about the signal", state)
        self.assertIn(quoted(MARA, STORY_BEATS["mara_deduction"]["text"]), record.response)
        self.assertEqual(unlock_path(state, GOAL), "B")

    def test_confronting_mara_with_nothing_new_gets_her_pressed_line(self) -> None:
        state = new_game_state()
        record = process_action("confront mara", state)
        self.assertIn(quoted(MARA, MARA["pressed_line"]), record.response)


class ConfrontRuleTests(unittest.TestCase):
    def test_confront_validates_person_place_and_evidence(self) -> None:
        state = new_game_state()
        before = len(state.event_history.snapshot())
        elsewhere = process_action("confront orin", state)
        self.assertFalse(elsewhere.accepted)
        self.assertIn("isn't here", elsewhere.response)
        nobody = process_action("confront the mayor", state)
        self.assertFalse(nobody.accepted)
        unknown = process_action("confront mara with the key ring", state)
        self.assertFalse(unknown.accepted)
        self.assertEqual(unknown.response, "You don't know anything about the key ring yet.")
        self.assertEqual(len(state.event_history.snapshot()), before)

    def test_negated_and_question_confrontations_never_act(self) -> None:
        state = new_game_state()
        for label in ORIN_EVIDENCE:
            acquire(state, label)
        state.player_location = ORIN["location"]
        before = len(state.event_history.snapshot())
        for command in ("don't accuse orin", "never confront orin", "should I accuse orin?",
                        "what if I confront orin", "accuse orin?"):
            record = process_action(command, state)
            self.assertFalse(record.accepted, command)
        self.assertEqual(len(state.event_history.snapshot()), before)
        self.assertFalse(beat_happened(state, "orin_confession"))

    def test_failed_sequence_leaves_no_story_progress(self) -> None:
        state = new_game_state()
        acquire(state, "clinic_log")
        before = state.to_dict()
        record = process_action("talk to sami and go to the observatory and go to the square", state)
        self.assertFalse(record.accepted)
        after = state.to_dict()
        after["action_history"] = before["action_history"]
        self.assertEqual(after, before)


class StorySaveTests(unittest.TestCase):
    def round_trip(self, state):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(state, path)
            return load_game(path)

    def test_calm_conversation_count_survives_save_and_load(self) -> None:
        state = new_game_state()
        state.player_location = SAMI["location"]
        process_action("talk to sami", state)
        process_action("talk to sami", state)
        loaded = self.round_trip(state)
        self.assertFalse(beat_happened(loaded, "sami_confession"))
        process_action("talk to sami", loaded)
        self.assertTrue(beat_happened(loaded, "sami_confession"))

    def test_conversations_saved_before_tones_count_as_calm(self) -> None:
        state = new_game_state()
        state.player_location = SAMI["location"]
        process_action("talk to sami", state)
        process_action("talk to sami", state)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "old.json"
            save_game(state, path)
            payload = json.loads(path.read_text(encoding="utf-8"))
            payload["schema_version"] = 3
            for event in payload["state"]["event_history"]:
                event["details"].pop("tone", None)
            path.write_text(json.dumps(payload), encoding="utf-8")
            loaded = load_game(path)
        process_action("talk to sami", loaded)
        self.assertTrue(beat_happened(loaded, "sami_confession"))

    def test_mid_story_save_keeps_the_unlock_and_path(self) -> None:
        state, _ = play(PATH_A[:-1])
        loaded = self.round_trip(state)
        self.assertTrue(is_location_open(loaded, GOAL))
        self.assertEqual(unlock_path(loaded, GOAL), "A")
        final = process_action(f"go to {GOAL_NAME}", loaded)
        self.assertIn(ENDING["path_a"], final.response)

    def test_save_after_the_win_stays_solved(self) -> None:
        state, _ = play(PATH_B)
        loaded = self.round_trip(state)
        self.assertTrue(case_solved(loaded))
        self.assertEqual(process_action("look around", loaded).response, CASE_SOLVED_REPLY)


if __name__ == "__main__":
    unittest.main()

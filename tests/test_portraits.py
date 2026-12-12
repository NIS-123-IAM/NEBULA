"""Godot G2: portrait expressions, decided by Python from the story state."""

import re
import tempfile
import unittest
from pathlib import Path

from game.bridge import GameBridge
from game.content import CHARACTERS, MISSING_PERSON_PORTRAIT, PORTRAITS, STORY_BEATS
from game.portraits import expression_for
from game.state import new_game_state
from game.state_store import load_game, save_game
from game.story import beat_happened
from tests.test_story_logic import PATH_A, PATH_B

BEAT_FACES = {
    "mara_vale": ("thinking", "mara_deduction"),
    "sami_reed": ("relieved", "sami_confession"),
    "orin_bell": ("ashamed", "orin_confession"),
}

STORY = Path(__file__).resolve().parent.parent / "NEBULA-story.md"


def story_portrait_rows() -> dict[str, set[str]]:
    """Portrait id -> the expressions the story file lists for it."""
    section = STORY.read_text(encoding="utf-8").split("## Portraits and expressions", 1)[1].split("\n## ", 1)[0]
    rows: dict[str, set[str]] = {}
    current = ""
    for line in section.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 4 or cells[2] in ("Expression", "---"):
            continue
        match = re.fullmatch(r"`([a-z_]+)`", cells[1])
        if match:
            current = match.group(1)
        rows.setdefault(current, set()).add(cells[2])
    return rows


class PortraitDataTests(unittest.TestCase):
    def test_story_file_and_data_list_the_same_expressions(self) -> None:
        rows = story_portrait_rows()
        expected = {
            character_id: {portrait["default"], *(rule["expression"] for rule in portrait["rules"])}
            for character_id, portrait in PORTRAITS.items()
        }
        expected[MISSING_PERSON_PORTRAIT["id"]] = {MISSING_PERSON_PORTRAIT["expression"]}
        self.assertEqual(rows, expected)

    def test_every_character_has_portrait_rules(self) -> None:
        self.assertEqual(set(PORTRAITS), set(CHARACTERS))

    def test_beat_rules_name_that_characters_own_beats(self) -> None:
        for character_id, portrait in PORTRAITS.items():
            for rule in portrait["rules"]:
                self.assertIn(rule["when"], ("beat_done", "beat_now", "pressed"))
                if rule["when"].startswith("beat"):
                    self.assertEqual(STORY_BEATS[rule["beat"]]["character_id"], character_id)
                else:
                    self.assertGreater(rule["held"], 0)
                    self.assertTrue(rule["evidence"])


class ExpressionTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.save_path = Path(temp.name) / "game_state.json"
        self.bridge = GameBridge(new_game_state(), self.save_path)

    def say(self, *commands: str) -> dict:
        reply = {}
        for command in commands:
            reply = self.bridge.say(command)
        return reply

    def face(self, reply: dict, character_id: str) -> str:
        self.assertIn("expression", reply, reply["text"])
        self.assertEqual(reply["expression"]["character_id"], character_id)
        self.assertEqual(set(reply["expression"]), {"character_id", "expression"})
        return reply["expression"]["expression"]

    def show(self, character_id: str, name: str) -> dict:
        item = next(e for e in self.bridge.view()["notebook"] if e["name"] == name)
        return self.bridge.show(character_id, item["id"])

    # Mara.

    def test_mara_is_neutral(self) -> None:
        self.assertEqual(self.face(self.say("talk to mara"), "mara_vale"), "neutral")

    def test_mara_thinks_only_in_the_reply_with_her_deduction(self) -> None:
        reply = self.say(*PATH_B[:5], "tell mara about the signal")
        self.assertTrue(beat_happened(self.bridge.state, "mara_deduction"))
        self.assertEqual(self.face(reply, "mara_vale"), "thinking")
        self.assertEqual(self.face(self.say("talk to mara"), "mara_vale"), "neutral")

    def test_mara_thinks_when_shown_the_signal_too(self) -> None:
        self.say(*PATH_B[:5])
        self.assertEqual(self.face(self.show("mara_vale", "Observatory signal"), "mara_vale"), "thinking")

    # Sami.

    def test_sami_is_nervous_before_his_confession(self) -> None:
        self.assertEqual(self.face(self.say("go to clinic", "talk to sami"), "sami_reed"), "nervous")

    def test_sami_is_relieved_from_his_confession_on(self) -> None:
        self.say("go to clinic", "talk to sami", "talk to sami")
        self.assertFalse(beat_happened(self.bridge.state, "sami_confession"))
        reply = self.say("talk to sami")
        self.assertTrue(beat_happened(self.bridge.state, "sami_confession"))
        self.assertEqual(self.face(reply, "sami_reed"), "relieved")
        self.assertEqual(self.face(self.say("talk to sami"), "sami_reed"), "relieved")

    def test_sami_answers_a_typed_address_with_his_face(self) -> None:
        self.say("go to clinic")
        self.assertEqual(self.face(self.say("Sami, what did you hear?"), "sami_reed"), "nervous")

    def test_sami_is_relieved_after_confessing_to_the_torn_log(self) -> None:
        self.say("go to clinic", "investigate")
        self.assertEqual(self.face(self.show("sami_reed", "Clinic log"), "sami_reed"), "relieved")

    # Orin.

    def go_to_orin(self) -> None:
        self.say("go to clinic", "go to observatory")

    def test_orin_is_neutral_at_first(self) -> None:
        self.go_to_orin()
        self.assertEqual(self.face(self.say("talk to orin"), "orin_bell"), "neutral")

    def test_orin_is_uneasy_while_pressed_then_calms_down(self) -> None:
        self.go_to_orin()
        self.assertEqual(self.face(self.say("Orin, are you lying to me?"), "orin_bell"), "uneasy")
        self.assertEqual(self.face(self.say("confront orin"), "orin_bell"), "uneasy")
        self.assertEqual(self.face(self.say("talk to orin"), "orin_bell"), "neutral")

    def test_orin_is_uneasy_when_shown_one_of_his_evidence(self) -> None:
        self.go_to_orin()
        self.say("investigate")  # the observatory signal: one of his evidence
        self.assertEqual(self.face(self.say("talk to orin"), "orin_bell"), "neutral")
        self.assertEqual(self.face(self.show("orin_bell", "Observatory signal"), "orin_bell"), "uneasy")

    def test_orin_is_uneasy_once_the_player_holds_two_of_his_evidence(self) -> None:
        self.go_to_orin()
        self.say("investigate")  # one: the signal
        self.assertEqual(self.face(self.say("talk to orin"), "orin_bell"), "neutral")
        self.say("look around")  # two: the belled key ring
        self.assertEqual(self.face(self.say("talk to orin"), "orin_bell"), "uneasy")

    def test_orin_is_ashamed_from_his_confession_on(self) -> None:
        reply = self.say(*PATH_A[:-1])
        self.assertTrue(beat_happened(self.bridge.state, "orin_confession"))
        self.assertEqual(self.face(reply, "orin_bell"), "ashamed")
        self.assertEqual(self.face(self.say("talk to orin"), "orin_bell"), "ashamed")

    # Everyone.

    def test_no_expression_gives_a_secret_away_before_it_is_learned(self) -> None:
        for path in (PATH_A, PATH_B):
            self.setUp()
            for command in path[:-1]:
                reply = self.bridge.say(command)
                if "expression" not in reply:
                    continue
                person, face = reply["expression"]["character_id"], reply["expression"]["expression"]
                beat_face, beat = BEAT_FACES[person]
                if face == beat_face:
                    self.assertTrue(beat_happened(self.bridge.state, beat), (command, face))
                allowed = {PORTRAITS[person]["default"], *(r["expression"] for r in PORTRAITS[person]["rules"])}
                self.assertIn(face, allowed)
        # Before any beat, nobody shows a beat face, whatever is said to them.
        self.setUp()
        for command in ("talk to mara", "go to clinic", "talk to sami", "go to observatory", "talk to orin"):
            reply = self.bridge.say(command)
            if command.startswith("talk"):
                self.assertNotIn(reply["expression"]["expression"], ("thinking", "relieved", "ashamed"))
        self.assertEqual(reply["expression"]["expression"], "neutral")

    def test_replies_without_a_character_carry_no_expression(self) -> None:
        for command in ("look around", "investigate", "go to clinic", "talk to the wall"):
            self.assertNotIn("expression", self.bridge.say(command), command)
        self.assertNotIn("expression", self.bridge.hint())
        self.assertNotIn("expression", self.bridge.click("move", "town_square"))

    def test_a_refused_talk_carries_no_expression(self) -> None:
        reply = self.bridge.click("talk", "orin_bell")  # Orin is not in the square
        self.assertNotIn("expression", reply)

    def test_the_same_faces_after_a_reload(self) -> None:
        self.say(*PATH_A[:-1])
        save_game(self.bridge.state, self.save_path)
        loaded = load_game(self.save_path)
        for character_id in PORTRAITS:
            self.assertEqual(expression_for(loaded, character_id), expression_for(self.bridge.state, character_id))
        self.assertEqual(expression_for(loaded, "orin_bell"), "ashamed")
        self.assertEqual(expression_for(loaded, "sami_reed"), "relieved")
        self.assertEqual(expression_for(loaded, "mara_vale"), "neutral")

    def faces_in_state(self) -> dict[str, str]:
        return {person["id"]: person["expression"] for person in self.bridge.view()["characters"]}

    def test_the_state_gives_each_characters_face_before_anything_is_said(self) -> None:
        self.assertEqual(self.faces_in_state(),
                         {"mara_vale": "neutral", "sami_reed": "nervous", "orin_bell": "neutral"})
        self.go_to_orin()
        self.say("investigate", "look around")  # two of Orin's evidence
        self.assertEqual(self.faces_in_state()["orin_bell"], "uneasy")

    def test_the_state_never_shows_a_beat_face_early(self) -> None:
        for path in (PATH_A, PATH_B):
            self.setUp()
            for command in path[:-1]:
                self.bridge.say(command)
                for person, face in self.faces_in_state().items():
                    beat_face, beat = BEAT_FACES[person]
                    if face == beat_face:
                        self.assertTrue(beat_happened(self.bridge.state, beat), (command, person))
                # A face that belongs to one reply never stays in the state.
                self.assertNotEqual(self.faces_in_state()["mara_vale"], "thinking")
        self.assertEqual(self.faces_in_state()["sami_reed"], "nervous")  # Path B never earns his confession

    def test_the_state_keeps_faces_earned_by_a_beat(self) -> None:
        self.say(*PATH_A[:-1])
        faces = self.faces_in_state()
        self.assertEqual((faces["sami_reed"], faces["orin_bell"]), ("relieved", "ashamed"))

    def test_the_ending_block_names_voss_portrait(self) -> None:
        self.assertNotIn("ending", self.bridge.view())
        reply = self.say(*PATH_B)
        self.assertEqual(reply["state"]["ending"]["portrait"], {"id": "voss", "expression": "neutral"})


if __name__ == "__main__":
    unittest.main()

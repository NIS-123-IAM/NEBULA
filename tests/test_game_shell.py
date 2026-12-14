"""Godot G3 Parts B to D: what the title, ending and notebook screens get from Python.

All text and numbers come from the game here; the Godot screens only show them.
"""

import re
import unittest
from pathlib import Path

from game.bridge import GameBridge
from game.content import (
    CHARACTERS, ENDING, ENDING_SCREEN, EVIDENCE, GAME_TITLE, LOCATIONS, OBJECTIVE, OPENING, STORY_BEATS,
)
from game.credits import BUILT_WITH, MADE_WITH, SOUNDS, TEAM
from game.engine import NEW_GAME_PROMPT, process_action
from game.frontend import ending_view, start_text
from game.knowledge import CLUE_IDS
from game.session import NEW_GAME_QUESTION
from game.state import new_game_state
from game.state_store import save_game
from game.version import VERSION
from tests.test_bridge import BridgeTestCase
from tests.test_story_logic import PATH_A, PATH_B

ASSETS = Path(__file__).resolve().parent.parent / "godot" / "ASSETS.md"


def play(commands):
    state = new_game_state()
    for command in commands:
        process_action(command, state)
    return state


class TitleTests(BridgeTestCase):
    def test_title_without_a_save(self) -> None:
        data = self.ok("GET", "/title")
        self.assertEqual(data["title"], GAME_TITLE)
        self.assertEqual(data["version"], VERSION)  # U1 Part A: shown on the title screen
        self.assertFalse(data["save_exists"])
        self.assertIsNone(data["place"])
        self.assertFalse(data["case_solved"])
        self.assertFalse(data["ai"])
        self.assertEqual(data["state"]["location"]["id"], new_game_state().player_location)
        self.assertFalse(self.save_path.exists())

    def test_title_with_a_save_names_where_it_resumes(self) -> None:
        self.click("move", "clinic")
        data = self.ok("GET", "/title")
        self.assertTrue(data["save_exists"])
        self.assertEqual(data["place"], LOCATIONS["clinic"]["name"])

    def test_title_reads_the_save_file_not_the_startup_flag(self) -> None:
        state = new_game_state()
        save_game(state, self.save_path)
        # Started before the save existed (resumed=False), but there is one now.
        self.start_server(GameBridge(state, self.save_path, resumed=False))
        self.assertTrue(self.ok("GET", "/title")["save_exists"])

    def test_title_leaves_locked_places_out(self) -> None:
        data = self.ok("GET", "/title")
        locked = [place for place, location in LOCATIONS.items() if location.get("locked")]
        shown = {place["id"] for place in data["state"]["locations"]}
        self.assertFalse(shown & set(locked))

    def test_continue_gives_the_resume_panel(self) -> None:
        self.click("move", "clinic")
        data = self.ok("POST", "/continue")
        resume = f"You resume your search in {LOCATIONS['clinic']['name']}."
        self.assertEqual(data["opening"], f"{OBJECTIVE}\n{resume}")
        self.assertEqual(data["story"], f"{OBJECTIVE}\n{OPENING}")
        self.assertTrue(data["resumed"])
        self.assertEqual(data["text"], start_text(self.bridge.state, resumed=True))
        self.assertEqual(data["state"]["location"]["id"], "clinic")

    def test_continue_after_a_new_game_in_the_same_session_still_resumes(self) -> None:
        self.click("move", "clinic")
        self.ok("POST", "/new-game")
        self.ok("POST", "/new-game/answer", {"answer": "yes"})
        self.click("move", "clinic")
        self.assertTrue(self.ok("POST", "/continue")["resumed"])

    def test_continue_without_a_save_is_refused(self) -> None:
        status, data = self.request("POST", "/continue", {})
        self.assertEqual(status, 409)
        self.assertIn("no saved game", data["error"])
        self.assertFalse(self.save_path.exists())

    def test_title_new_game_question_is_the_session_question(self) -> None:
        self.click("move", "clinic")
        data = self.ok("POST", "/new-game")
        self.assertEqual(data["text"], NEW_GAME_QUESTION)
        self.assertEqual(data["state"]["awaiting"], "new_game")


class EndingTests(BridgeTestCase):
    def play_over_http(self, commands) -> dict:
        reply = {}
        for command in commands:
            reply = self.say(command)
        return reply

    def test_no_ending_before_the_case_is_solved(self) -> None:
        reply = self.play_over_http(PATH_B[:-1])
        self.assertNotIn("ending", reply["state"])
        self.assertNotIn("ending", self.ok("GET", "/title")["state"])

    def test_path_b_ending_summary(self) -> None:
        reply = self.play_over_http(PATH_B)
        ending = reply["state"]["ending"]
        self.assertEqual(ending["title"], ENDING_SCREEN["title"])
        self.assertEqual(ending["path"], "B")
        self.assertEqual(ending["summary"][0], ENDING_SCREEN["path_b"])
        self.assertIn(ENDING["path_b"], ending["text"])
        self.assertNotIn(ENDING["path_a"], ending["text"])
        # The ending screen gets the story, not the terminal's typed-command prompt.
        self.assertTrue(reply["text"].endswith(ending["text"] + "\n" + NEW_GAME_PROMPT), reply["text"])
        state = self.bridge.state
        accepted = sum(1 for record in state.action_history if record.accepted)
        self.assertEqual(ending["actions"], accepted)
        self.assertEqual(ending["evidence_total"], 7)
        self.assertEqual(ending["summary"][1], f"Evidence found: {ending['evidence_found']} of 7")
        self.assertEqual(ending["summary"][2], f"Actions taken: {accepted}")
        self.assertEqual(ending["credits"]["team"], TEAM)
        self.assertEqual(ending["credits"]["made_with"], MADE_WITH)
        self.assertEqual(ending["credits"]["built_with"], BUILT_WITH)
        self.assertEqual(BUILT_WITH, "Built with Llama")

    def test_path_a_ending_summary_counts_the_evidence(self) -> None:
        state = play(PATH_A)
        ending = ending_view(state)
        self.assertEqual(ending["path"], "A")
        self.assertEqual(ending["summary"][0], ENDING_SCREEN["path_a"])
        self.assertIn(ENDING["path_a"], ending["text"])
        known = {item.label for item in state.knowledge_items if state.player_knows(item.knowledge_id)}
        self.assertEqual(ending["evidence_found"], len(known & set(EVIDENCE)))
        # Path A needs the notice, the log, Sami's confession and the key ring at least.
        self.assertGreaterEqual(ending["evidence_found"], 4)

    def test_actions_count_only_accepted_actions(self) -> None:
        state = play(PATH_B)
        before = ending_view(state)["actions"]
        process_action("go to clinic", state)  # refused: the case is solved
        self.assertFalse(state.action_history[-1].accepted)
        self.assertEqual(ending_view(state)["actions"], before)

    def test_ending_survives_a_reload(self) -> None:
        self.play_over_http(PATH_B)
        self.start_server(GameBridge(self.bridge.state, self.save_path, resumed=True))
        resumed = self.ok("POST", "/continue")
        self.assertEqual(resumed["state"]["ending"]["path"], "B")


class NotebookTests(BridgeTestCase):
    def notebook(self) -> list:
        return self.ok("GET", "/state")["state"]["notebook"]

    def test_clues_and_statements_with_who_said_them(self) -> None:
        for command in ("go to clinic", "investigate", "go to square", "talk to mara"):
            self.say(command)
        entries = {entry["name"]: entry for entry in self.notebook()}
        self.assertEqual(entries["Clinic log"]["kind"], "clue")
        self.assertIsNone(entries["Clinic log"]["source"])
        statement = entries[f"{CHARACTERS['mara_vale']['name']}'s statement"]
        self.assertEqual(statement["kind"], "statement")
        self.assertEqual(statement["source"], CHARACTERS["mara_vale"]["name"])
        for entry in entries.values():
            self.assertEqual(set(entry), {"id", "name", "text", "kind", "source"})

    def test_a_new_game_starts_with_an_empty_notebook(self) -> None:
        self.assertEqual(self.notebook(), [])

    def test_nothing_about_the_locked_place_or_secrets_before_they_are_learned(self) -> None:
        goal = [place for place, location in LOCATIONS.items() if location.get("locked")][0]
        words = (LOCATIONS[goal]["name"].lower(), "relay")
        for command in PATH_A[:-2]:  # everything up to confronting Orin
            self.say(command)
            for entry in self.notebook():
                text = (entry["name"] + " " + entry["text"]).lower()
                self.assertFalse(any(word in text for word in words), entry)
            names = {entry["name"] for entry in self.notebook()}
            self.assertNotIn(STORY_BEATS["orin_confession"]["label"], names)
        # Only what the player knows: every entry is known knowledge.
        known = {item.knowledge_id for item in self.bridge.state.knowledge_items
                 if self.bridge.state.player_knows(item.knowledge_id)}
        self.assertTrue({entry["id"] for entry in self.notebook()} <= known)

    def test_confession_appears_once_learned(self) -> None:
        for command in PATH_A[:-1]:
            self.say(command)
        entry = next(e for e in self.notebook() if e["name"] == STORY_BEATS["orin_confession"]["label"])
        self.assertEqual(entry["kind"], "statement")
        self.assertEqual(entry["source"], CHARACTERS["orin_bell"]["name"])


class EvidenceAndCreditTests(unittest.TestCase):
    def test_every_piece_of_evidence_is_a_label_the_game_gives(self) -> None:
        statements = {f"{person['name']}'s statement" for person in CHARACTERS.values()}
        beats = {beat["label"] for beat in STORY_BEATS.values()}
        for label in EVIDENCE:
            self.assertTrue(label in CLUE_IDS or label in statements or label in beats, label)
        self.assertEqual(len(EVIDENCE), len(set(EVIDENCE)))
        self.assertTrue(CLUE_IDS <= set(EVIDENCE))

    def test_story_file_has_seven_pieces_of_evidence(self) -> None:
        story = (ASSETS.parent.parent / "NEBULA-story.md").read_text(encoding="utf-8")
        table = story.split("## Clues and testimony", 1)[1].split("##", 1)[0]
        rows = [line for line in table.splitlines() if re.match(r"\| \d+ \|", line)]
        self.assertEqual(len(rows), len(EVIDENCE))
        for text in ENDING_SCREEN.values():
            if "{" not in text:
                self.assertIn(text, story)

    def test_sound_credits_match_the_assets_file(self) -> None:
        text = ASSETS.read_text(encoding="utf-8").split("## Sounds", 1)[1]
        rows = [
            [cell.strip() for cell in line.strip().strip("|").split("|")]
            for line in text.splitlines() if line.startswith("| `assets/sounds/")
        ]
        listed = [{"title": row[1], "author": row[2], "license": row[3], "url": row[4]} for row in rows]
        self.assertEqual(listed, [dict(sound) for sound in SOUNDS])
        self.assertEqual(len(listed), 3)


if __name__ == "__main__":
    unittest.main()

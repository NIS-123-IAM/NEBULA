"""Godot G3 Parts B to D: what the title, ending and notebook screens get from Python.

All text and numbers come from the game here; the Godot screens only show them.
"""

import unittest

from game.bridge import GameBridge
from game.content import GAME_TITLE, LOCATIONS, OBJECTIVE, OPENING
from game.frontend import start_text
from game.session import NEW_GAME_QUESTION
from game.state import new_game_state
from game.state_store import save_game
from tests.test_bridge import BridgeTestCase


class TitleTests(BridgeTestCase):
    def test_title_without_a_save(self) -> None:
        data = self.ok("GET", "/title")
        self.assertEqual(data["title"], GAME_TITLE)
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


if __name__ == "__main__":
    unittest.main()

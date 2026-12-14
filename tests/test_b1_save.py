"""U1 Part E: a save made by the b1 playtest build still loads and plays on.

tests/fixtures/save_b1.json was written by the b1 code itself (main at
7293e0e, the build players got): a new game through the bridge, then
"investigate", "go to clinic", "investigate", "talk to sami" three times,
"go to observatory" and a hint. Never regenerate it with newer code: it
stands for the saves players already have.
"""

import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path

from game.bridge import GameBridge
from game.content import LOCATIONS
from game.state_store import load_game, save_game
from game.story import beat_happened, case_solved
from tests.test_story_logic import GOAL_NAME

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "save_b1.json"
REST_OF_PATH_A = ("look around", "confront orin", f"go to {GOAL_NAME}")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class B1SaveTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.save = Path(self.temp.name) / "game_state.json"
        shutil.copyfile(FIXTURE, self.save)
        self.fixture_digest = digest(FIXTURE)
        self.addCleanup(lambda: self.assertEqual(digest(FIXTURE), self.fixture_digest))

    def test_the_b1_save_loads_where_the_player_left_it(self) -> None:
        state = load_game(self.save)
        self.assertEqual(state.player_location, "observatory")
        self.assertEqual(len(state.action_history), 7)
        self.assertTrue(beat_happened(state, "sami_confession"))
        self.assertFalse(case_solved(state))

    def test_loading_does_not_rewrite_the_save(self) -> None:
        before = digest(self.save)
        load_game(self.save)
        self.assertEqual(digest(self.save), before)

    def test_the_title_offers_continue_and_the_game_resumes(self) -> None:
        bridge = GameBridge(load_game(self.save), self.save, resumed=True)
        title = bridge.title()
        self.assertTrue(title["save_exists"])
        self.assertEqual(title["place"], LOCATIONS["observatory"]["name"])
        resumed = bridge.resume()
        self.assertEqual(resumed["state"]["location"]["id"], "observatory")

    def test_the_game_plays_on_to_the_end_and_saves_again(self) -> None:
        bridge = GameBridge(load_game(self.save), self.save, resumed=True)
        bridge.resume()
        for text in REST_OF_PATH_A:
            bridge.say(text)
        self.assertTrue(case_solved(bridge.state))
        again = load_game(self.save)
        self.assertTrue(case_solved(again))
        self.assertEqual(len(again.action_history), 7 + len(REST_OF_PATH_A))
        # The first seven records are the b1 ones, unchanged (history is append-only).
        original = load_game(FIXTURE)
        self.assertEqual([r.to_dict() for r in again.action_history[:7]],
                         [r.to_dict() for r in original.action_history])

    def test_a_resaved_b1_game_loads_the_same(self) -> None:
        state = load_game(self.save)
        resaved = Path(self.temp.name) / "resaved.json"
        save_game(state, resaved)
        self.assertEqual(load_game(resaved).to_dict(), state.to_dict())


if __name__ == "__main__":
    unittest.main()

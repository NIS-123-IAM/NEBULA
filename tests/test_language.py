"""L1: the player reads English or Hinglish; the game underneath is the same."""

import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

from game import language
from game.bridge import LANGUAGE_HEADER, GameBridge
from game.content import CHARACTERS, LOCATIONS, OBJECTIVE, OPENING
from game.engine import NEGATION_QUESTION, process_action
from game.frontend import ending_view, start_text
from game.language import tr, use_language
from game.session import InputSession
from game.state import new_game_state
from tests.test_bridge import BridgeTestCase
from tests.test_story_logic import PATH_A, PATH_B

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import hinglish_review  # noqa: E402

HINGLISH = {LANGUAGE_HEADER: "hi"}


def reviewed() -> dict[str, str]:
    """The review file as the game would use it once approved (it isn't applied here)."""
    return {english: hinglish for english, hinglish in hinglish_review.read_review().values()}


def transcript(commands, code: str) -> tuple[list[str], object]:
    with use_language(code):
        state = new_game_state()
        shown = [start_text(state, resumed=False)]
        shown += [process_action(command, state).response for command in commands]
        shown += [ending_view(state)["text"], *ending_view(state)["summary"]]
        return shown, state


class TranslateTests(unittest.TestCase):
    def test_english_is_the_default_and_unknown_languages_mean_english(self) -> None:
        with mock.patch.dict(language.CATALOG, {"Hello {name}.": "Namaste {name}."}):
            self.assertEqual(tr("Hello {name}.", name="Mara"), "Hello Mara.")
            for odd in ("gu", "", None, 5, ["hi"]):
                with use_language(odd):
                    self.assertEqual(tr("Hello {name}.", name="Mara"), "Hello Mara.")
            with use_language("hi"):
                self.assertEqual(tr("Hello {name}.", name="Mara"), "Namaste Mara.")
            self.assertEqual(tr("Hello {name}.", name="Mara"), "Hello Mara.")

    def test_a_line_without_hinglish_stays_english(self) -> None:
        with use_language("hi"):
            self.assertEqual(tr("No such line."), "No such line.")

    def test_player_words_with_braces_are_never_filled_in(self) -> None:
        self.assertEqual(tr("You said {item}.", item="{name} {0}"), "You said {name} {0}.")


class GenderTests(unittest.TestCase):
    def test_a_line_about_a_person_follows_their_gender(self) -> None:
        line = "{name} tells you where {missing} is: the {place}."
        values = {"missing": "Dr. Voss", "place": "Old Relay Station"}
        with mock.patch.dict(language.CATALOG, reviewed()):
            self.assertEqual(tr(line, female=True, name="Mara Vale", **values),
                             "Mara Vale tells you where Dr. Voss is: the Old Relay Station.")
            with use_language("hi"):
                self.assertIn("Mara Vale batati hai", tr(line, female=True, name="Mara Vale", **values))
                self.assertIn("Orin Bell batata hai", tr(line, name="Orin Bell", **values))

    def test_a_line_with_one_version_is_used_for_everyone(self) -> None:
        with mock.patch.dict(language.CATALOG, {"Hello.": "Namaste."}), use_language("hi"):
            self.assertEqual(tr("Hello.", female=True), "Namaste.")

    def test_designer_lines_use_their_speakers_own_verb_forms(self) -> None:
        catalog = reviewed()
        wrong = {"female": r"\b(?:raha|\w+ta|gaya|chuka|sakta|\w+unga)(?: hoon| tha)?\b(?<! ta)",
                 "male": r"\b(?:rahi|karti|bata[ti]{2}|gayi|chuki|sakti|\w+ungi) (?:hoon|thi)\b"}
        for person in CHARACTERS.values():
            for line in (person["dialogue"], *person["lines"], *person["unsure_lines"]):
                for part in re.split(r"[.,?]", catalog[line]):
                    if re.search(r"\b(?:main|maine|hoon)\b", part, re.IGNORECASE):
                        self.assertNotRegex(part, wrong[person["gender"]], catalog[line])


class SameGameTests(unittest.TestCase):
    def test_both_paths_play_the_same_in_hinglish_with_no_english_left(self) -> None:
        catalog = reviewed()
        fixed = [text for text in catalog if len(text.split()) > 3 and not re.search(r"\{\w+\}|%", text)]
        for path in (PATH_A, PATH_B):
            with mock.patch.dict(language.CATALOG, catalog):
                english, plain = transcript(path, "en")
                hinglish, state = transcript(path, "hi")
            self.assertEqual(len(english), len(hinglish))
            for before, after in zip(english, hinglish):
                self.assertNotEqual(before, after)
                self.assertEqual([text for text in fixed if text in after and catalog[text] != text], [], after)
                # ("the" is also Hinglish: "woh aaye the". Quoted text is what the terminal accepts.)
                unquoted = re.sub(r"'[^'\n]*'", "", after)
                self.assertNotRegex(unquoted, r"\b(?:You|with|about|from|was|have|is at)\b")
            # World truth is the same game, in English, whatever the player reads.
            self.assertEqual([r.kind for r in plain.action_history], [r.kind for r in state.action_history])
            self.assertEqual([r.accepted for r in plain.action_history], [r.accepted for r in state.action_history])
            self.assertEqual([(i.label, i.content) for i in plain.knowledge_items],
                             [(i.label, i.content) for i in state.knowledge_items])
            self.assertEqual([e.description for e in plain.event_history.snapshot()],
                             [e.description for e in state.event_history.snapshot()])

    def test_a_negated_request_is_still_not_held_for_an_answer(self) -> None:
        with mock.patch.dict(language.CATALOG, {NEGATION_QUESTION: "Kuch nahi kiya gaya."}), use_language("hi"):
            session = InputSession(new_game_state())
            self.assertEqual(session.handle("don't go to the clinic").text, "Kuch nahi kiya gaya.")
            self.assertIsNone(session.pending)
            self.assertEqual(session.state.player_location, "town_square")


class BridgeLanguageTests(BridgeTestCase):
    def setUp(self) -> None:
        super().setUp()
        patcher = mock.patch.dict(language.CATALOG, reviewed())
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_each_request_is_answered_in_its_own_language(self) -> None:
        catalog = reviewed()
        self.click("investigate")
        english = self.request("GET", "/state")[1]
        hinglish = self.request("GET", "/state", headers=HINGLISH)[1]
        clue = LOCATIONS["town_square"]["clue_text"]
        self.assertEqual(english["state"]["notebook"][0]["text"], clue)
        # A clue found in English reads in Hinglish as soon as the player switches.
        self.assertEqual(hinglish["state"]["notebook"][0]["text"], catalog[clue])
        self.assertEqual(hinglish["state"]["objective"], catalog[OBJECTIVE])
        self.assertEqual(hinglish["story"], f"{catalog[OBJECTIVE]}\n{catalog[OPENING]}")
        self.assertEqual(self.request("GET", "/state")[1], english)

    def test_switching_changes_nothing_in_the_game_or_the_save(self) -> None:
        self.click("investigate")
        saved = self.save_path.read_bytes()
        self.request("GET", "/state", headers=HINGLISH)
        self.assertEqual(self.save_path.read_bytes(), saved)
        self.assertEqual(len(self.history()), 1)

    def test_names_stay_as_they_are(self) -> None:
        state = self.request("GET", "/state", headers=HINGLISH)[1]["state"]
        self.assertEqual({p["name"] for p in state["characters"]}, {p["name"] for p in CHARACTERS.values()})
        self.assertEqual(state["location"]["name"], LOCATIONS["town_square"]["name"])

    def test_a_made_up_language_is_english(self) -> None:
        self.assertEqual(self.request("GET", "/state", headers={LANGUAGE_HEADER: "../hi"})[1]["state"]["objective"],
                         OBJECTIVE)


class ReviewFileTests(unittest.TestCase):
    def test_every_line_is_there_and_keeps_its_placeholders(self) -> None:
        rows = hinglish_review.read_review()
        self.assertEqual(hinglish_review.problems(rows, hinglish_review.all_lines()), [])

    def test_problems_are_named(self) -> None:
        lines = {"a": "Go to {place}.", "b": "Hello."}
        rows = {"a": ("Go to {place}.", "Jaiye."), "c": ("Old line.", "नमस्ते")}
        found = "\n".join(hinglish_review.problems(rows, lines))
        for words in ("a: placeholders differ", "c: uses Devanagari", "missing: b", "no longer in the game: 'Old line.'"):
            self.assertIn(words, found)

    def test_cells_keep_every_character(self) -> None:
        for text in (", then ", "show <person> <item>", "one\ntwo", "a|b", " or ", "Show ▾"):
            self.assertEqual(hinglish_review.from_cell(hinglish_review.to_cell(text)), text)

    def test_the_screen_labels_exist_in_the_godot_scripts(self) -> None:
        source = "".join(p.read_text(encoding="utf-8") for p in sorted((REPO / "godot" / "scripts").glob("*.gd"))
                         if p.name != "labels_hi.gd")
        source = re.sub(r'"\s*\n\s*\+ "', "", source).replace('\\"', '"')
        server = (REPO / "game" / "ai" / "runtime.py").read_text(encoding="utf-8")
        server = re.sub(r'"\s*\n\s*"', "", server)
        for label in hinglish_review.LABELS:
            if label != hinglish_review.ALREADY_RUNNING:
                self.assertIn(label, source + server)

    def test_the_game_holds_only_lines_the_review_file_has(self) -> None:
        # Drafts are never in the game; after "apply" the two must agree.
        catalog = json.loads(hinglish_review.CATALOG.read_text(encoding="utf-8"))
        lines = reviewed()
        self.assertEqual({k: v for k, v in catalog.items() if lines.get(k) != v}, {})


if __name__ == "__main__":
    unittest.main()

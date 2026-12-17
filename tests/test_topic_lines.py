"""L1: in Hinglish, characters answer with a designer line about what the player mentioned."""

import sys
import unittest
from pathlib import Path
from unittest import mock

import game.dialogue as dialogue
from game import language
from game.ai.contracts import DialogueReply
from game.content import CHARACTERS, STORY_BEATS, TOPICS
from game.dialogue import blocked_reason, character_line, topic_line
from game.engine import process_action, process_speech
from game.hinglish import language_fault
from game.language import HINGLISH, use_language
from game.state import new_game_state

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
import hinglish_review  # noqa: E402

REVIEWED = {english: hinglish for english, hinglish in hinglish_review.read_review().values()}
ROUTES = {"town_square": (), "clinic": ("go to clinic",), "observatory": ("go to clinic", "go to observatory")}


def met(character_id):
    """The earliest moment a character answers: just after their statement."""
    state = new_game_state()
    for move in ROUTES[CHARACTERS[character_id]["location"]]:
        process_action(move, state)
    process_action(f"talk to {CHARACTERS[character_id]['name']}", state)
    return state


def sami_confessed():
    state = met("sami_reed")
    while not any(e.details.get("beat_id") == "sami_confession" or "confess" in e.description.lower()
                  for e in state.event_history.snapshot()):
        process_action("talk to Sami", state)
    return state


class HinglishCase(unittest.TestCase):
    def setUp(self):
        catalog = mock.patch.dict(language.CATALOG, REVIEWED)
        catalog.start()
        self.addCleanup(catalog.stop)

    def answer(self, text, who, state=None):
        with use_language(HINGLISH):
            return topic_line(text, who, state or met(who))

    def lines(self, who, topic):
        return {REVIEWED[line] for line in CHARACTERS[who]["topic_lines"][topic]}


class ContentTests(HinglishCase):
    def test_the_set_stays_small_and_every_topic_has_words(self):
        total = 0
        for who, character in CHARACTERS.items():
            for topic, lines in character["topic_lines"].items():
                with self.subTest(who=who, topic=topic):
                    self.assertIn(topic, TOPICS)
                    self.assertIn(len(lines), (2, 3))
                    total += len(lines)
            for topic, beat in character.get("topics_after", {}).items():
                self.assertIn(topic, character["topic_lines"])
                self.assertIn(beat, STORY_BEATS)
        self.assertLessEqual(total, 60)

    def test_the_story_file_has_every_line(self):
        story = (REPO / "NEBULA-story.md").read_text(encoding="utf-8")
        for character in CHARACTERS.values():
            rows = [row for row in story.splitlines() if row.startswith(f"| {character['name']} | ")]
            for lines in character["topic_lines"].values():
                wanted = " / ".join(f'"{line}"' for line in lines)
                self.assertTrue(any(wanted in row for row in rows), wanted)

    def test_the_review_file_marks_them_new(self):
        rows = (REPO / "HINGLISH-REVIEW.md").read_text(encoding="utf-8").splitlines()
        for character in CHARACTERS.values():
            for lines in character["topic_lines"].values():
                for line in lines:
                    self.assertTrue(any(f" | {line} | " in row and "| new: " in row for row in rows), line)

    def test_no_line_gives_away_a_secret_before_its_beat(self):
        """Every line, in both languages, at the earliest moment it can be said."""
        for who, character in CHARACTERS.items():
            for topic, lines in character["topic_lines"].items():
                gated = topic in character.get("topics_after", {})
                state = sami_confessed() if gated else met(who)
                for line in lines:
                    with self.subTest(who=who, topic=topic, line=line):
                        self.assertIsNone(blocked_reason(DialogueReply(line), who, state))
                        with use_language(HINGLISH):
                            self.assertIsNone(blocked_reason(DialogueReply(REVIEWED[line]), who, state))
                            if gated:  # The same line would be a leak before the beat.
                                self.assertIsNone(topic_line("ghanti", who, met(who)))

    def test_lines_follow_the_speakers_gender(self):
        for who, character in CHARACTERS.items():
            for lines in character["topic_lines"].values():
                for line in lines:
                    self.assertNotEqual(language_fault(REVIEWED[line], character["gender"]),
                                        "wrong verb form for the speaker", line)


class MatchingTests(HinglishCase):
    def test_the_answer_is_about_what_the_player_said(self):
        for text, who, topic in (
            ("Namaste.", "mara_vale", "greeting"),
            ("Hi", "sami_reed", "greeting"),
            ("Kya aapne Dr. Voss ko dekha hai?", "mara_vale", "voss"),
            ("Have you seen Dr. Voss?", "orin_bell", "voss"),
            ("Mausam kaisa raha aaj?", "sami_reed", "storm"),
            ("Us raat clinic ki light kyun gayi thi?", "sami_reed", "night"),
            ("Aap yahan kya kaam karte ho?", "orin_bell", "job"),
            ("Signal kahan se aaya tha?", "orin_bell", "signal"),
            ("Whose keys jingle like that?", "orin_bell", "bell"),
            ("Shukriya!", "mara_vale", "thanks"),
            ("Namaste, Voss kahan hain?", "mara_vale", "voss"),
            ("Dr. Voss ke baare mein aap jhooth bol rahe ho", "sami_reed", "accusation"),
        ):
            with self.subTest(text=text, who=who):
                self.assertIn(self.answer(text, who), self.lines(who, topic))

    def test_any_spelling_matches(self):
        for text in ("aap jhooth bol rahe ho", "ap jhoot bol rhe ho", "AAP JHUTH BOL RAHE HO!", "you're lying"):
            self.assertIn(self.answer(text, "orin_bell"), self.lines("orin_bell", "accusation"), text)
        for text in ("toofan", "tufaan", "Toophan kaisa tha", "barish", "baarish"):
            self.assertIn(self.answer(text, "mara_vale"), self.lines("mara_vale", "storm"), text)

    def test_no_match_uses_the_normal_rotation(self):
        for text in ("Town ke bahar kya hai?", "aap hi bataiye", "Key points kya hain?", "ok"):
            with self.subTest(text=text):
                state = met("mara_vale")
                self.assertIsNone(self.answer(text, "mara_vale", state))
                with use_language(HINGLISH):
                    line = character_line(text, "mara_vale", state, None).line
                self.assertIn(line, {REVIEWED[each] for each in CHARACTERS["mara_vale"]["lines"]})

    def test_a_topic_the_character_has_no_line_for_is_skipped(self):
        self.assertIsNone(self.answer("Woh ghanti kiski thi?", "mara_vale"))
        self.assertIn(self.answer("Ghanti? Storm mein?", "mara_vale"), self.lines("mara_vale", "storm"))


class PlayTests(HinglishCase):
    def say(self, text, who, state):
        with use_language(HINGLISH):
            return process_speech(who, text, state, None).response

    def test_the_same_question_never_gets_the_same_line_twice_in_a_row(self):
        state = met("mara_vale")
        replies = [self.say("Voss kahan hain?", "mara_vale", state) for _ in range(8)]
        for first, second in zip(replies, replies[1:]):
            self.assertNotEqual(first, second)

    def test_sami_speaks_of_the_bell_only_after_his_confession(self):
        self.assertIsNone(self.answer("Aapne koi ghanti suni thi?", "sami_reed"))
        self.assertIn(self.answer("Aapne koi ghanti suni thi?", "sami_reed", sami_confessed()),
                      self.lines("sami_reed", "bell"))

    def test_orins_topic_lines_stop_once_he_has_confessed(self):
        with mock.patch.object(dialogue, "beat_happened", lambda state, beat: beat == "orin_confession"):
            self.assertIsNone(self.answer("Signal kahan se aaya?", "orin_bell"))

    def test_a_leaking_line_is_never_shown_even_if_written(self):
        leaks = {"voss": ("He went north to the relay station.", "Ask the others.")}
        with mock.patch.dict(CHARACTERS["mara_vale"], {"topic_lines": leaks}):
            self.assertEqual(self.answer("Voss?", "mara_vale"), "Ask the others.")
        with mock.patch.dict(CHARACTERS["mara_vale"], {"topic_lines": {"voss": leaks["voss"][:1]}}):
            self.assertIsNone(self.answer("Voss?", "mara_vale"))

    def test_the_players_words_change_nothing_but_the_line(self):
        with_topic, without = met("mara_vale"), met("mara_vale")
        self.say("Voss kahan hain?", "mara_vale", with_topic)
        self.say("Theek.", "mara_vale", without)
        self.assertEqual(len(with_topic.knowledge_items), len(without.knowledge_items))
        self.assertEqual(with_topic.player_location, without.player_location)

    def test_english_mode_is_unchanged(self):
        state = met("mara_vale")
        line = character_line("Have you seen Dr. Voss?", "mara_vale", state, None).line
        self.assertIn(line, CHARACTERS["mara_vale"]["lines"])
        self.assertEqual(line, dialogue.designer_line("mara_vale", state))


if __name__ == "__main__":
    unittest.main()

"""L1: Hinglish the player types: accusations and negated requests."""

import unittest

from game.ai.manager import AIManager
from game.engine import _conversation_tone, _has_negated_action_intent, process_action
from game.state import new_game_state


class NegationTests(unittest.TestCase):
    def test_negated_hinglish_requests_are_never_executed(self):
        class Eager:
            def interpret(self, request):
                raise AssertionError("a negated request reached the AI")

        for text in ("clinic mat jao", "Clinic nahi jaana hai", "jao mat clinic", "Sami se baat mat karo",
                     "Mara ko notice mat dikhao", "clinic nahin jao"):
            with self.subTest(text=text):
                state = new_game_state()
                record = process_action(text, state, AIManager(Eager()))
                self.assertEqual(record.kind, "clarification")
                self.assertEqual(state.player_location, "town_square")

    def test_the_english_word_mat_is_no_negation(self):
        for text in ("look under the mat", "search the mat", "go to clinic", "investigate the bat"):
            with self.subTest(text=text):
                self.assertFalse(_has_negated_action_intent(text))


class AccusationTests(unittest.TestCase):
    def test_hinglish_accusations_count_in_any_spelling(self):
        calm = _conversation_tone("Aaj mausam kaisa hai?")
        angry = _conversation_tone("You're lying to me.")
        self.assertNotEqual(calm, angry)
        for text in (
            "aap jhooth bol rahe ho", "Tum jhoot bol rahe ho!", "aap jhuth bol rahe hain",
            "Kuch chhupa rahe ho aap?", "kuch chupa rahe ho", "yeh aapki galti hai", "sach batao",
        ):
            with self.subTest(text=text):
                self.assertEqual(_conversation_tone(text), angry)

    def test_calm_talk_stays_calm(self):
        calm = _conversation_tone("Hello.")
        for text in ("Kya aapne Dr. Voss ko dekha hai?", "Aap theek ho na?", "Tell me about the such map.",
                     "Shukriya, aapne bahut help ki."):
            with self.subTest(text=text):
                self.assertEqual(_conversation_tone(text), calm)


if __name__ == "__main__":
    unittest.main()

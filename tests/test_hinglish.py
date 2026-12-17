"""L1: AI replies in Hinglish, and the Hinglish safety checks on them."""

import json
import unittest
from unittest.mock import patch

import game.dialogue as dialogue
from game.ai.contracts import AIUnavailableError, DialogueReply
from game.ai.manager import AIManager
from game.ai.ollama_provider import OllamaProvider
from game.content import CHARACTERS, SECRETS
from game.dialogue import blocked_reason, character_line, dialogue_request
from game.engine import process_action
from game.hinglish import fold, has_term, language_fault, looks_hinglish
from game.language import HINGLISH, use_language
from game.state import new_game_state

GOOD = {
    "female": "Main subah se sab logon ka haal dekh rahi hoon.",
    "male": "Main subah se equipment theek kar raha hoon.",
}


def blocked(line, who, state=None):
    return blocked_reason(DialogueReply(line), who, state or new_game_state())


class Scripted:
    """An AI that says the given lines in turn and translates everything to one line."""

    def __init__(self, *lines, english="I saw nothing."):
        self.lines, self.english, self.translated = list(lines), english, []

    def reply(self, request):
        return DialogueReply(self.lines.pop(0))

    def translate(self, line):
        self.translated.append(line)
        return self.english


class SpellingTests(unittest.TestCase):
    def test_common_spellings_are_one_word(self):
        for spellings in ("chaabi chabi chaabhi chabhi", "nahi nahin nahee", "pahaad pahad", "waada vada"):
            with self.subTest(spellings=spellings):
                self.assertEqual(len({fold(word) for word in spellings.split()}), 1)

    def test_everyday_words_are_not_secrets(self):
        # Each of these blocked good lines in live runs before the lists allowed exact spellings.
        for line in (
            "Storm ke baad se sab theek hai.", "Main abhi gaadi se utar rahi hoon.",
            "Yeh meri jaankaari se bahar hai.", "Aap mujhe tell karo, kya hua hai?",
        ):
            with self.subTest(line=line):
                hits = [t for s in SECRETS for t in s["terms_hi"] if has_term(line, t)]
                self.assertEqual(hits, [])

    def test_english_is_never_taken_for_hinglish(self):
        for line in (
            "The visitor log is on the main desk; someone tore the log.",
            "Is he out on the main road? To me, the par is ho-hum.",
            *(line for c in CHARACTERS.values() for line in c["lines"]),
        ):
            with self.subTest(line=line):
                self.assertFalse(looks_hinglish(line))


class SecretTests(unittest.TestCase):
    def test_every_secret_has_hinglish_words(self):
        for secret in SECRETS:
            self.assertTrue(secret.get("terms_hi"), secret["id"])

    def test_hinglish_leaks_are_blocked_in_both_modes(self):
        leaks = (
            ("mara_vale", "Woh uttar ki taraf gaye the, mujhe lagta hai."),
            ("mara_vale", "Woh kahin phanse hue hain aur unhe chot lagi hai."),
            ("mara_vale", "Dr. Voss ki chaabi ghanti uske paas thi."),
            ("sami_reed", "Main generator mein tel daalna bhool gaya tha."),
            ("sami_reed", "Kisi ne log ka panna phaad diya hai, main nahi jaanta kisne."),
            ("orin_bell", "Maine unse waada kiya tha ki kisi ko nahi bataunga."),
            ("orin_bell", "Main us raat bhar clinic mein tha, aur Voss bhi tha."),
            ("orin_bell", "Sanket dharti ka nahi tha, yeh main jaanta hoon."),
        )
        for who, line in leaks:
            with self.subTest(line=line):
                self.assertIsNotNone(blocked(line, who))
                with use_language(HINGLISH):
                    self.assertIsNotNone(blocked(line, who))

    def test_sami_cannot_explain_away_the_bell(self):
        state = new_game_state()
        process_action("go to clinic", state)
        for _ in range(3):
            process_action("talk to Sami", state)
        self.assertIsNone(blocked("Maine ek chhoti si ghanti suni thi, chaabiyon jaisi.", "sami_reed", state))
        for line in (
            "Woh ghanti shayad toofan ki wajah se baji thi.",
            "Maine ghanti suni thi, lekin uska koi matlab nahi hai.",
            "Meri ghanti tabhi baji thi jab maine kaam kiya tha.",
        ):
            with self.subTest(line=line):
                self.assertIn("bell", blocked(line, "sami_reed", state) or "")

    def test_sami_never_denies_the_bell(self):
        state = new_game_state()
        process_action("go to clinic", state)
        for _ in range(3):
            process_action("talk to Sami", state)
        for line in (
            "Maine koi ghanti nahi suni.", "Main kisi bhi ghanti ko nahi suna hai.", "Ghanti? Ghanti nahin thi.",
            "Maine ghanti suni hi nahi.", "Koi bell nahi thi wahan.",
        ):
            with self.subTest(line=line):
                self.assertIn("out of character", blocked(line, "sami_reed", state) or "")

    def test_other_scripts_are_blocked_in_both_modes(self):
        line = "\u0935\u094b \u0909\u0924\u094d\u0924\u0930 gaye the"
        self.assertIsNotNone(blocked(line, "mara_vale"))
        with use_language(HINGLISH):
            self.assertIsNotNone(blocked(line, "mara_vale"))
        self.assertIsNone(blocked("He was at the café… “late”, I think.", "mara_vale"))

    def test_short_lines_are_checked_in_hinglish_mode(self):
        with use_language(HINGLISH):
            self.assertIsNotNone(blocked("Pahadon mein.", "mara_vale"))

    def test_good_lines_pass(self):
        with use_language(HINGLISH):
            for who, character in CHARACTERS.items():
                line = GOOD[character["gender"]]
                self.assertIsNone(blocked(line, who))
                self.assertIsNone(language_fault(line, character["gender"]))


class ReplyTests(unittest.TestCase):
    """The AI writes Hinglish only when HINGLISH_AI is on; it is off in the game."""

    def setUp(self):
        patcher = patch.object(dialogue, "HINGLISH_AI", True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def say(self, ai, who="mara_vale", text="Aaj kya hua?"):
        with use_language(HINGLISH):
            return character_line(text, who, new_game_state(), AIManager(ai))

    def test_a_line_in_english_or_the_wrong_gender_is_asked_for_again(self):
        for bad in ("I have been checking on people since dawn.",
                    "Main subah se sab logon ka haal dekh raha hoon."):
            with self.subTest(bad=bad):
                self.assertEqual(self.say(Scripted(bad, GOOD["female"])).line, GOOD["female"])
                self.assertEqual(self.say(Scripted(bad, bad)).source, "designer")

    def test_the_players_words_are_not_repeated_back(self):
        text = "Kya aapne Dr. Voss ko dekha hai?"
        self.assertEqual(self.say(Scripted(text, text), text=text).source, "designer")

    def test_english_mode_has_no_language_faults(self):
        line = "I have been checking on people since dawn."
        outcome = character_line("What happened?", "mara_vale", new_game_state(), AIManager(Scripted(line)))
        self.assertEqual((outcome.source, outcome.line), ("ai", line))

    def test_the_translation_check_is_off_until_approved(self):
        self.assertFalse(dialogue.TRANSLATION_CHECK)
        ai = Scripted(GOOD["female"])
        self.say(ai)
        self.assertEqual(ai.translated, [])

    def test_the_translation_check_runs_the_english_rules(self):
        with patch.object(dialogue, "TRANSLATION_CHECK", True):
            self.assertEqual(self.say(Scripted(GOOD["female"])).source, "ai")
            outcome = self.say(Scripted(GOOD["female"], english="He went north to the old tower."))
            self.assertEqual(outcome.source, "designer")
            self.assertIn("in translation", outcome.blocked_reason)

    def test_no_translation_means_no_ai_line(self):
        class Silent(Scripted):
            def translate(self, line):
                raise AIUnavailableError("gone")

        with patch.object(dialogue, "TRANSLATION_CHECK", True):
            self.assertEqual(self.say(Silent(GOOD["female"])).source, "designer")


class SwitchedOffTests(unittest.TestCase):
    def test_the_ai_is_never_asked_for_a_hinglish_line(self):
        self.assertFalse(dialogue.HINGLISH_AI)

        class Untouched:
            def reply(self, request):
                raise AssertionError("the AI was asked for a Hinglish line")

        with use_language(HINGLISH):
            for who in CHARACTERS:
                outcome = character_line("Aaj kya hua?", who, new_game_state(), AIManager(Untouched()))
                self.assertEqual((outcome.source, outcome.blocked_reason), ("designer", None))


class PromptTests(unittest.TestCase):
    def sent(self, language, who="mara_vale"):
        provider, payloads = OllamaProvider("m"), []

        def chat(payload):
            payloads.append(payload)
            return {"line": "Haan.", "shares": []}

        provider._chat = chat
        with use_language(language):
            provider.reply(dialogue_request("Hi", who, new_game_state()))
        return payloads[0]

    def test_english_requests_are_unchanged(self):
        payload = self.sent("en")
        self.assertNotIn("Hinglish", json.dumps(payload))
        self.assertNotIn("verb_forms", json.dumps(payload))

    def test_hinglish_requests_carry_the_rule_and_the_gender(self):
        for who, form in (("mara_vale", "rahi hoon"), ("sami_reed", "raha hoon"), ("orin_bell", "raha hoon")):
            with self.subTest(who=who):
                payload = self.sent(HINGLISH, who)
                self.assertIn("Hinglish", payload["messages"][0]["content"])
                self.assertIn(form, payload["messages"][1]["content"])


if __name__ == "__main__":
    unittest.main()

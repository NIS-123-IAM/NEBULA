"""Milestone 3.3 Part G: raw input kept, AI facts, unsure fallbacks, Sami's third talk."""

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from game.ai.contracts import AIRequest, DialogueReply, DialogueRequest
from game.ai.ollama_provider import DIALOGUE_TEMPERATURE, OllamaProvider
from game.content import CHARACTERS, LOCATIONS, SECRETS, STORY_BEATS
from game.dialogue import blocked_reason, character_facts, dialogue_request
from game.engine import process_action, record_story_beat
from game.models import ActionRecord
from game.session import InputSession
from game.state import new_game_state
from game.state_store import load_game, save_game
from game.story import beat_happened

STORY_FILE = Path(__file__).resolve().parent.parent / "NEBULA-story.md"


class RawInputTests(unittest.TestCase):
    def test_corrected_verb_keeps_the_typed_text(self) -> None:
        state = new_game_state()
        record = process_action("tlak to mara", state)
        self.assertEqual(record.raw_text, "tlak to mara")
        self.assertEqual(record.interpreted_text, "talk to mara")
        self.assertEqual(state.action_history[-1], record)
        self.assertEqual(record.response, CHARACTERS["mara_vale"]["dialogue"])

    def test_uncorrected_input_has_no_interpreted_text(self) -> None:
        state = new_game_state()
        for text in ("talk to mara", "look around", "where is everyone?", "blah"):
            with self.subTest(text=text):
                record = process_action(text, state)
                self.assertEqual(record.raw_text, text)
                self.assertIsNone(record.interpreted_text)

    def test_name_typo_confirmed_with_yes_keeps_the_typed_text(self) -> None:
        for typed in ("talk to mra", "tlak to mra"):
            with self.subTest(typed=typed):
                state = new_game_state()
                session = InputSession(state)
                session.handle(typed)
                self.assertEqual(state.action_history[-1].raw_text, typed)
                session.handle("yes")
                record = state.action_history[-1]
                self.assertEqual(record.kind, "talk")
                self.assertEqual(record.raw_text, typed)
                self.assertEqual(record.interpreted_text, "talk to mara")

    def test_raw_and_interpreted_text_survive_save_and_load(self) -> None:
        state = new_game_state()
        process_action("investgate", state)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            save_game(state, path)
            loaded = load_game(path)
        self.assertEqual(loaded.action_history[-1].raw_text, "investgate")
        self.assertEqual(loaded.action_history[-1].interpreted_text, "investigate")

    def test_records_saved_without_interpreted_text_still_load(self) -> None:
        old = {
            "raw_text": "look", "kind": "look", "target": None, "accepted": True,
            "reason": "ok", "response": "Town Square.", "knowledge_id": None,
        }
        self.assertIsNone(ActionRecord.from_dict(old).interpreted_text)


class FactTests(unittest.TestCase):
    def test_every_character_has_facts_in_the_dialogue_context(self) -> None:
        for character_id in CHARACTERS:
            state = new_game_state()
            context = json.loads(dialogue_request("hello", character_id, state).context_json)
            self.assertTrue(context["facts"])
            self.assertEqual(context["facts"], character_facts(state, character_id))

    def test_story_facts_named_in_the_request_are_present(self) -> None:
        mara = " ".join(character_facts(new_game_state(), "mara_vale")).lower()
        self.assertIn("old maps", mara)
        sami = " ".join(character_facts(new_game_state(), "sami_reed")).lower()
        self.assertIn("back room", sami)
        self.assertIn("never saw dr. voss leave", sami)
        self.assertIn("never lie", sami)
        orin = " ".join(character_facts(new_game_state(), "orin_bell")).lower()
        self.assertIn("cover story", orin)

    def test_orins_cover_story_ends_with_his_confession(self) -> None:
        state = new_game_state()
        record_story_beat(state, "orin_confession")
        facts = " ".join(character_facts(state, "orin_bell")).lower()
        self.assertNotIn("cover story", facts)
        self.assertIn("catalog every signal", facts)

    def test_facts_never_give_away_a_secret(self) -> None:
        location_terms = next(secret for secret in SECRETS if secret["id"] == "voss_location")["terms"]
        names = sorted((location["name"].lower() for location in LOCATIONS.values()), key=len, reverse=True)
        for character_id, character in CHARACTERS.items():
            for fact in (*character["facts"], *character.get("cover_facts", ())):
                with self.subTest(fact=fact):
                    text = fact.lower()
                    for name in names:
                        text = text.replace(name, " ")
                    for term in location_terms:
                        self.assertIsNone(re.search(rf"\b{re.escape(term)}\b", text), term)
                    for beat in STORY_BEATS.values():
                        self.assertNotIn(beat["text"].lower()[:40], fact.lower())

    def test_mara_denying_the_old_maps_is_blocked(self) -> None:
        state = new_game_state()
        for line in ("I don't have any old maps.", "Never been one for old maps.",
                     "We're working with digital maps now.",
                     # Found in the Part G live run:
                     "I've seen the old maps, but I don't know what they show.",
                     "I can show you the maps, but I don't recall any specific details.",
                     "I have maps of the town, but I've never been to Lumen."):
            with self.subTest(line=line):
                self.assertIsNotNone(blocked_reason(DialogueReply(line), "mara_vale", state))

    def test_mara_may_speak_of_the_maps_without_denying_them(self) -> None:
        reply = DialogueReply("I've studied the old maps. I'd need a reason to dig them out.")
        self.assertIsNone(blocked_reason(reply, "mara_vale", new_game_state()))

    def test_sami_claiming_voss_never_left_is_blocked(self) -> None:
        # Found in the Part G live run: Sami can't know that, so it would be a lie.
        state = new_game_state()
        for line in ("I just know he didn't leave.", "He never left, I'm sure.", "He was still here.",
                     "We were in the back room together during the blackout."):
            with self.subTest(line=line):
                self.assertIsNotNone(blocked_reason(DialogueReply(line), "sami_reed", state))

    @patch("game.ai.ollama_provider.urlopen")
    def test_dialogue_temperature_is_moderate(self, mocked) -> None:
        # NPC variety Part 4: 0.5 for dialogue, kept because live secret probes leaked nothing.
        self.assertEqual(DIALOGUE_TEMPERATURE, 0.5)
        mocked.side_effect = OSError("offline")
        try:
            OllamaProvider("llama3.2:3b").reply(DialogueRequest("sami_reed", "hi", "{}"))
        except Exception:
            pass
        payload = json.loads(mocked.call_args.args[0].data)
        self.assertEqual(payload["options"]["temperature"], DIALOGUE_TEMPERATURE)
        self.assertIn("facts", payload["messages"][0]["content"])

    @patch("game.ai.ollama_provider.urlopen")
    def test_interpretation_temperature_stays_zero(self, mocked) -> None:
        mocked.side_effect = OSError("offline")
        try:
            OllamaProvider("llama3.2:3b").interpret(AIRequest("go to the clinic", "{}"))
        except Exception:
            pass
        self.assertEqual(json.loads(mocked.call_args.args[0].data)["options"]["temperature"], 0)


class UnsureLineTests(unittest.TestCase):
    def test_unsure_lines_come_from_the_story_file(self) -> None:
        story = STORY_FILE.read_text(encoding="utf-8")
        for character in CHARACTERS.values():
            for line in character["unsure_lines"]:
                self.assertIn(f'"{line}"', story)

    def test_unsure_lines_pass_their_own_validation(self) -> None:
        for character_id, character in CHARACTERS.items():
            for line in character["unsure_lines"]:
                reply = DialogueReply(line)
                self.assertIsNone(blocked_reason(reply, character_id, new_game_state()))


class SamiThirdTalkTests(unittest.TestCase):
    def test_trust_needs_three_calm_talks(self) -> None:
        self.assertEqual(STORY_BEATS["sami_confession"]["trigger"]["calm_conversations"], 3)
        state = new_game_state()
        state.player_location = "clinic"
        process_action("talk to sami", state)
        process_action("Sami, how are you?", state)
        self.assertFalse(beat_happened(state, "sami_confession"))
        record = process_action("talk to sami", state)
        self.assertTrue(beat_happened(state, "sami_confession"))
        self.assertIn(STORY_BEATS["sami_confession"]["text"], record.response)

    def test_clinic_log_still_brings_the_confession_at_once(self) -> None:
        for command in ("show sami the clinic log", "confront sami with the log"):
            with self.subTest(command=command):
                state = new_game_state()
                state.player_location = "clinic"
                process_action("investigate", state)
                record = process_action(command, state)
                self.assertTrue(beat_happened(state, "sami_confession"))
                self.assertIn(STORY_BEATS["sami_confession"]["text"], record.response)


if __name__ == "__main__":
    unittest.main()

"""Memory context keeps the original claimant of a passed-on claim (Part G)."""

import json
import unittest

from game.content import CHARACTERS
from game.engine import _ai_request, apply_action, process_action
from game.models import Action
from game.state import character_memory_context, new_game_state


class ClaimContextTests(unittest.TestCase):
    def test_passed_on_claim_names_original_claimant_and_messenger(self) -> None:
        for claimant_id, claimant in CHARACTERS.items():
            for listener_id, listener in CHARACTERS.items():
                if listener_id == claimant_id:
                    continue
                with self.subTest(claimant=claimant_id, listener=listener_id):
                    state = new_game_state()
                    state.player_location = claimant["location"]
                    self.assertTrue(process_action(f"talk to {claimant['name']}", state).accepted)
                    claim_id = state.player_knowledge_ids[0]

                    state.player_location = listener["location"]
                    # The typed share parser cannot name a claim that mentions a second
                    # character, so pass it on through the engine's validated inform action.
                    apply_action(Action("tell", "inform", listener_id, claim_id), state)
                    self.assertEqual(
                        [m.knowledge_id for m in state.character_memories.for_character(listener_id)],
                        [claim_id],
                    )

                    context = character_memory_context(state, listener_id)
                    entry = next(item for item in context if item["knowledge_id"] == claim_id)
                    self.assertEqual(entry["source_character_id"], claimant_id)
                    self.assertEqual(entry["source_actor_id"], "player")
                    self.assertEqual(entry["learning_method"], "informed")

                    request = _ai_request(f"talk to {listener['name']}", state)
                    memories = json.loads(request.context_json)["character_memory"]["memories"]
                    sent = next(item for item in memories if item["knowledge_id"] == claim_id)
                    self.assertEqual(sent["source_character_id"], claimant_id)

    def test_facts_have_no_claimant(self) -> None:
        state = new_game_state()
        process_action("investigate", state)
        process_action("tell Mara about the square notice", state)
        context = character_memory_context(state, "mara_vale")
        self.assertEqual(len(context), 1)
        self.assertIsNone(context[0]["source_character_id"])

    def test_own_claim_names_the_character_themself(self) -> None:
        for character_id, character in CHARACTERS.items():
            with self.subTest(character=character_id):
                state = new_game_state()
                state.player_location = character["location"]
                process_action(f"talk to {character['name']}", state)
                context = character_memory_context(state, character_id)
                self.assertEqual(context[0]["source_character_id"], character_id)
                self.assertIsNone(context[0]["source_actor_id"])


if __name__ == "__main__":
    unittest.main()

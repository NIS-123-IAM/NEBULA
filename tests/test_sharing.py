"""Information is shared only on a clear, affirmative request (Part B)."""

import unittest

from tests.content_sets import SEARCHABLE
from game.ai.contracts import ActionProposal, Interpretation
from game.content import CHARACTERS, LOCATIONS
from game.engine import GENERAL_FALLBACK, NOTHING_SHARED, QUESTION_REPLY, process_action
from game.state import new_game_state

REJECTED_PHRASINGS = (
    "What if I tell {name} about the {item}?",
    "what if I tell {name} about the {item}",
    "Does {name} know about the {item}?",
    "Should I tell {name} about the {item}",
    "Could I let {name} know about the {item}",
    "If I show {name} the {item}, will that help",
    "Maybe tell {name} about the {item}",
    "I wonder whether to tell {name} about the {item}",
    "Tell {name} about the {item}?",
    "Don't tell {name} about the {item}",
    "Never let {name} know about the {item}",
    "Do not show {name} the {item}",
)
ACCEPTED_PHRASINGS = (
    "Tell {name} about the {item}",
    "Please tell {name} about the {item}.",
    "Let {name} know about the {item}",
    "Show {name} the {item}",
)


class ShareProposalManager:
    """Fake AI that always proposes sharing one item, whatever the player said."""

    def __init__(self, character_id: str, knowledge_id: str) -> None:
        self.result = Interpretation(
            "action", "inform", character_id,
            actions=(ActionProposal("inform", character_id, knowledge_id),),
        )
        self.requests = []

    def interpret(self, request):
        self.requests.append(request)
        return self.result


def state_knowing_every_clue():
    state = new_game_state()
    for location_id in SEARCHABLE:
        state.player_location = location_id
        record = process_action("investigate", state)
        assert record.accepted, record.reason
    return state


def world_snapshot(state) -> dict:
    data = state.to_dict()
    data.pop("action_history")
    return data


def share_cases():
    """Every character paired with every clue the player can learn, by label."""
    for character_id, character in CHARACTERS.items():
        for location in SEARCHABLE.values():
            yield character_id, character["name"], location["clue_id"]


def knowledge_id_for(state, label: str) -> str:
    return next(item.knowledge_id for item in state.knowledge_items if item.label == label)


class ShareRequestTests(unittest.TestCase):
    def test_questions_hypotheticals_and_negations_share_nothing(self) -> None:
        for character_id, name, label in share_cases():
            for template in REJECTED_PHRASINGS:
                text = template.format(name=name, item=label.replace("_", " "))
                for with_ai in (False, True):
                    with self.subTest(text=text, with_ai=with_ai):
                        state = state_knowing_every_clue()
                        state.player_location = CHARACTERS[character_id]["location"]
                        knowledge_id = knowledge_id_for(state, label)
                        before = world_snapshot(state)
                        manager = ShareProposalManager(character_id, knowledge_id) if with_ai else None
                        record = process_action(text, state, manager)
                        self.assertFalse(record.accepted)
                        self.assertEqual(world_snapshot(state), before)
                        self.assertEqual(state.character_memories.for_character(character_id), ())

    def test_affirmative_requests_share_exactly_one_item(self) -> None:
        for character_id, name, label in share_cases():
            for template in ACCEPTED_PHRASINGS:
                text = template.format(name=name, item=label.replace("_", " "))
                with self.subTest(text=text):
                    state = state_knowing_every_clue()
                    state.player_location = CHARACTERS[character_id]["location"]
                    knowledge_id = knowledge_id_for(state, label)
                    record = process_action(text, state)
                    self.assertTrue(record.accepted, record.reason)
                    # Milestone 3.3: a share can set off a story beat (Sami's confession,
                    # Mara's deduction), which adds the speaker's own claim; exactly one
                    # item is still learned from the player.
                    memories = [
                        memory for memory in state.character_memories.for_character(character_id)
                        if memory.learning_method == "informed"
                    ]
                    self.assertEqual([memory.knowledge_id for memory in memories], [knowledge_id])
                    for other in CHARACTERS:
                        if other != character_id:
                            self.assertEqual(state.character_memories.for_character(other), ())

    def test_questions_never_reach_the_ai_and_explain_themselves(self) -> None:
        # Part H3: questions are refused before the AI. Part H4: share phrasings are
        # told "Nothing was shared"; other questions get the question reply.
        cases = (
            ("Does Mara know about the notice?", QUESTION_REPLY),
            ("Should I tell Mara about the square notice?", NOTHING_SHARED),
            ("What if I let Mara know about the notice", NOTHING_SHARED),
        )
        for text, expected in cases:
            with self.subTest(text=text):
                state = state_knowing_every_clue()
                state.player_location = "town_square"
                manager = ShareProposalManager("mara_vale", knowledge_id_for(state, "square_notice"))
                before = world_snapshot(state)
                record = process_action(text, state, manager)
                self.assertEqual(manager.requests, [])
                self.assertFalse(record.accepted)
                self.assertNotEqual(record.kind, "clarification")
                self.assertEqual(record.response, expected)
                self.assertEqual(world_snapshot(state), before)

    def test_ai_share_proposal_without_a_share_verb_gets_the_general_fallback(self) -> None:
        # Live llama3.2:3b runs proposed inform for text that never asked to share,
        # with any status. Part H4: show the general fallback, not "Nothing was shared".
        # Milestone 3.3: "Mara, about that damp notice" now speaks to Mara, so it is a
        # conversation (see test_words_addressed_to_a_character_never_share).
        for text in ("the square notice for Mara",):
            for status in ("action", "clarification", "unknown"):
                with self.subTest(text=text, status=status):
                    state = state_knowing_every_clue()
                    state.player_location = "town_square"
                    knowledge_id = knowledge_id_for(state, "square_notice")
                    result = Interpretation(
                        status, "inform", "mara_vale", question=text,
                        actions=(ActionProposal("inform", "mara_vale", knowledge_id),),
                    )

                    class Manager:
                        def interpret(self, request):
                            return result

                    before = world_snapshot(state)
                    record = process_action(text, state, Manager())
                    self.assertFalse(record.accepted)
                    self.assertEqual(record.response, GENERAL_FALLBACK)
                    self.assertEqual(world_snapshot(state), before)

    def test_ai_share_proposal_for_an_affirmative_request_is_validated_and_applied(self) -> None:
        state = state_knowing_every_clue()
        state.player_location = "town_square"
        knowledge_id = state.knowledge_items[1].knowledge_id
        manager = ShareProposalManager("mara_vale", knowledge_id)
        record = process_action("Tell Mara what I found at the clinic", state, manager)
        self.assertTrue(record.accepted, record.reason)
        self.assertEqual(
            [memory.knowledge_id for memory in state.character_memories.for_character("mara_vale")],
            [knowledge_id],
        )

    def test_ai_cannot_add_an_action_kind_the_player_did_not_request(self) -> None:
        state = new_game_state()
        before = world_snapshot(state)

        class Manager:
            def interpret(self, request):
                return Interpretation("action", "unknown", actions=(
                    ActionProposal("move", "clinic"), ActionProposal("investigate"),
                ))

        # "head over to" reaches the AI; the player asked to move, not to search.
        record = process_action("I want to head over to the clinic", state, Manager())
        self.assertFalse(record.accepted)
        self.assertEqual(world_snapshot(state), before)

        # "Talk to" names the talk kind; a move the player never asked for is rejected.
        class TalkAndMove:
            def interpret(self, request):
                return Interpretation("action", "unknown", actions=(
                    ActionProposal("talk", "mara_vale"), ActionProposal("move", "clinic"),
                ))

        record = process_action("I'd like a word, talk with Mara please", state, TalkAndMove())
        self.assertFalse(record.accepted)
        self.assertEqual(world_snapshot(state), before)

    def test_ai_may_interpret_wording_python_does_not_recognize_but_never_as_sharing(self) -> None:
        state = state_knowing_every_clue()
        state.player_location = "town_square"
        before = world_snapshot(state)
        knowledge_id = state.knowledge_items[0].knowledge_id
        manager = ShareProposalManager("mara_vale", knowledge_id)
        record = process_action("the damp notice for Mara", state, manager)
        self.assertFalse(record.accepted)
        self.assertEqual(world_snapshot(state), before)

    def test_words_addressed_to_a_character_never_share(self) -> None:
        # Milestone 3.3 Part C: speaking to Mara is a conversation with her. Even if
        # the model would propose a share, nothing is shared and the AI never decides.
        for text in ("Mara, about that damp notice", "Mara, about that damp notice?"):
            with self.subTest(text=text):
                state = state_knowing_every_clue()
                state.player_location = "town_square"
                knowledge_id = knowledge_id_for(state, "square_notice")
                manager = ShareProposalManager("mara_vale", knowledge_id)
                record = process_action(text, state, manager)
                self.assertEqual(record.kind, "talk")
                self.assertTrue(record.accepted, record.reason)
                self.assertFalse(any(
                    event.event_type == "information_shared"
                    for event in state.event_history.snapshot()
                ))
                self.assertFalse(any(
                    memory.learning_method == "informed"
                    for memory in state.character_memories.for_character("mara_vale")
                ))


if __name__ == "__main__":
    unittest.main()

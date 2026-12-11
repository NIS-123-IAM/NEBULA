"""Echoed questions and character locations (Part H), from the play-test transcript."""

import unittest

from tests.content_sets import OPEN_AT_START, SEARCHABLE, open_connections_at_start
from game.ai.contracts import ActionProposal, Interpretation
from game.content import CHARACTERS, LOCATIONS, MISSING_PERSON
from game.engine import (
    GENERAL_FALLBACK,
    MISSING_PERSON_ANSWER,
    NOTHING_SHARED,
    QUESTION_REPLY,
    process_action,
)
from game.session import InputSession
from game.state import new_game_state


class EchoingManager:
    """Fake AI that behaves like the play-test: it repeats the player's text as a question."""

    def __init__(self, status: str = "clarification", actions=()) -> None:
        self.status = status
        self.actions = actions
        self.requests = []

    def interpret(self, request):
        self.requests.append(request)
        question = request.player_text.split("Player clarification: ")[-1]
        return Interpretation(self.status, "unknown", question=question, actions=self.actions)


class FixedQuestionManager:
    def __init__(self, question: str, status: str = "clarification") -> None:
        self.question = question
        self.status = status
        self.requests = []

    def interpret(self, request):
        self.requests.append(request)
        return Interpretation(self.status, "unknown", question=self.question)


def state_at(location_id: str):
    state = new_game_state()
    state.player_location = location_id
    return state


def world_snapshot(state) -> dict:
    data = state.to_dict()
    data.pop("action_history")
    return data


def location_name(character_id: str) -> str:
    return LOCATIONS[CHARACTERS[character_id]["location"]]["name"]


class PlayTestTranscriptTests(unittest.TestCase):
    def test_transcript_step_by_step(self) -> None:
        state = new_game_state()
        manager = EchoingManager()
        session = InputSession(state, manager)
        before = world_snapshot(state)

        self.assertEqual(session.handle("talk to sami").text,
                         "Sami Reed isn't here. Sami Reed is at North Clinic.")
        self.assertEqual(session.handle("then where is he?").text, "Sami Reed is at North Clinic.")
        self.assertIsNone(session.pending)
        self.assertEqual(session.handle("where is sami?").text, "Sami Reed is at North Clinic.")
        self.assertEqual(session.handle("what if I tell Sami about the notice").text,
                         "You don't know anything about the notice yet.")

        self.assertEqual(manager.requests, [])
        self.assertEqual(world_snapshot(state), before)
        self.assertEqual(state.player_knowledge_ids, [])
        for character_id in CHARACTERS:
            self.assertEqual(state.character_memories.for_character(character_id), ())


class UnknownItemTests(unittest.TestCase):
    PHRASES = (
        "what if I tell {name} about the {item}",
        "Tell {name} about the {item}",
        "Let {name} know about the {item}",
        "Show {name} the {item}",
        "Should I tell {name} about the {item}?",
    )

    def test_sharing_an_unknown_item_is_answered_deterministically(self) -> None:
        for character_id, character in CHARACTERS.items():
            for location in SEARCHABLE.values():
                item = location["clue_id"].replace("_", " ")
                for template in self.PHRASES:
                    text = template.format(name=character["name"].split()[0], item=item)
                    with self.subTest(text=text):
                        state = state_at(character["location"])
                        manager = EchoingManager("action", (ActionProposal("inform", character_id, "x"),))
                        before = world_snapshot(state)
                        record = process_action(text, state, manager)
                        self.assertEqual(record.response, f"You don't know anything about the {item} yet.")
                        self.assertFalse(record.accepted)
                        self.assertEqual(manager.requests, [])
                        self.assertEqual(world_snapshot(state), before)

    def test_known_item_is_not_reported_unknown_but_another_is(self) -> None:
        state = new_game_state()
        process_action("investigate", state)  # learns the square notice only
        record = process_action("tell Mara about the clinic log", state)
        self.assertEqual(record.response, "You don't know anything about the clinic log yet.")
        self.assertEqual(state.character_memories.for_character("mara_vale"), ())
        record = process_action("tell Mara about the notice", state)
        self.assertTrue(record.accepted, record.reason)

    def test_loosely_named_known_item_is_matched_without_the_ai(self) -> None:
        state = new_game_state()
        state.player_location = "clinic"
        process_action("investigate", state)
        state.player_location = "town_square"
        manager = FixedQuestionManager("Which item do you mean?")
        record = process_action("tell Mara about what I saw in the clinic", state, manager)
        self.assertEqual(manager.requests, [])
        self.assertTrue(record.accepted, record.reason)
        self.assertEqual(
            [m.knowledge_id for m in state.character_memories.for_character("mara_vale")],
            state.player_knowledge_ids,
        )


class EchoSuppressionTests(unittest.TestCase):
    def test_echoed_question_is_never_shown_for_any_status(self) -> None:
        # Questions never reach the AI (Part H3), so these are instructions.
        texts = ("take me somewhere quiet", "anyone around here", "the square at night")
        for status in ("clarification", "unknown", "action"):
            for text in texts:
                if status == "action" and "take me" not in text:
                    # An "action" result reaches the question only with a proposal of a
                    # requested kind that Python's own fallback did not already parse.
                    continue
                with self.subTest(status=status, text=text):
                    state = new_game_state()
                    actions = (ActionProposal("move", "clinic"),) if status == "action" else ()
                    manager = EchoingManager(status, actions)
                    session = InputSession(state, manager)
                    before = world_snapshot(state)
                    output = session.handle(text)
                    self.assertEqual(output.text, GENERAL_FALLBACK)
                    self.assertIsNone(session.pending)
                    self.assertEqual(world_snapshot(state), before)

    def test_near_identical_rewording_counts_as_an_echo(self) -> None:
        for question in ("Look around the square slowly?", "look around the square, slowly",
                         "Take me somewhere quiet?"):
            with self.subTest(question=question):
                text = "look around the square slowly" if "square" in question.lower() else "take me somewhere quiet"
                record = process_action(text, new_game_state(), FixedQuestionManager(question))
                self.assertEqual(record.response, GENERAL_FALLBACK)

    def test_echo_of_a_follow_up_answer_is_not_shown(self) -> None:
        state = new_game_state()
        session = InputSession(state, FixedQuestionManager("Which place do you mean?"))
        self.assertEqual(session.handle("take me there").text, "Which place do you mean?")
        session.ai_manager = EchoingManager()
        output = session.handle("the quiet place")
        self.assertNotIn("the quiet place", output.text)

    def test_a_real_question_is_still_shown(self) -> None:
        state = new_game_state()
        session = InputSession(state, FixedQuestionManager("Which place do you mean?"))
        self.assertEqual(session.handle("take me there").text, "Which place do you mean?")
        self.assertEqual(session.pending, "take me there")


class ShortItemNameTests(unittest.TestCase):
    def test_short_name_matching_one_known_item_shares_it(self) -> None:
        for location_id, location in SEARCHABLE.items():
            short = location["clue_id"].split("_")[-1]
            for character_id, character in CHARACTERS.items():
                with self.subTest(item=short, character=character_id):
                    state = state_at(location_id)
                    process_action("investigate", state)
                    state.player_location = character["location"]
                    record = process_action(f"tell {character['name'].split()[0]} about the {short}", state)
                    self.assertTrue(record.accepted, record.reason)
                    memories = state.character_memories.for_character(character_id)
                    self.assertEqual([m.knowledge_id for m in memories], state.player_knowledge_ids)

    def test_short_name_matching_several_items_asks_which_one(self) -> None:
        state = new_game_state()
        for character in CHARACTERS.values():
            state.player_location = character["location"]
            process_action(f"talk to {character['name']}", state)
        claimants = list(CHARACTERS)
        listener = claimants[0]
        state.player_location = CHARACTERS[listener]["location"]
        before = world_snapshot(state)
        session = InputSession(state, EchoingManager())
        output = session.handle(f"tell {CHARACTERS[listener]['name']} about the statement")
        self.assertTrue(output.text.startswith("Which do you mean: "))
        for character_id in claimants:
            self.assertIn(f"{CHARACTERS[character_id]['name']}'s statement", output.text)
        self.assertNotIn("the Mara", output.text)
        self.assertEqual(world_snapshot(state), before)

        # The one follow-up answer picks the item.
        other = CHARACTERS[claimants[1]]
        output = session.handle(f"{other['name'].split()[0]}'s")
        self.assertIsNone(session.pending)
        known_by_listener = [
            state._knowledge_base.get(m.knowledge_id).source_character_id
            for m in state.character_memories.for_character(listener)
        ]
        self.assertIn(claimants[1], known_by_listener)


class QuestionsNeverActTests(unittest.TestCase):
    QUESTIONS = {
        "move": ("Should I go to the {place}", "could I go to the {place}", "what if I go to the {place}",
                 "do I go to the {place}", "go to the {place}?", "I might go to the {place}"),
        "talk": ("Should I talk to {person}", "could I talk to {person}", "what if I talk to {person}",
                 "do I talk to {person}", "talk to {person}?", "maybe talk to {person}"),
        "look": ("should I look around", "could I look around"),
        "investigate": ("Should I look for something", "could I investigate", "what if I search here",
                        "do I investigate", "investigate?", "perhaps search for clues"),
    }

    def test_questions_never_change_world_state_on_any_path(self) -> None:
        for location_id in OPEN_AT_START:
            place = next(LOCATIONS[c]["aliases"][0] for c in open_connections_at_start(location_id))
            person = next(c["name"] for c in CHARACTERS.values() if c["location"] == location_id)
            for kind, templates in self.QUESTIONS.items():
                proposal = {
                    "move": ActionProposal("move", LOCATIONS[location_id]["connections"][0]),
                    "talk": ActionProposal("talk", next(
                        cid for cid, c in CHARACTERS.items() if c["location"] == location_id)),
                    "look": ActionProposal("look"),
                    "investigate": ActionProposal("investigate"),
                }[kind]
                for template in templates:
                    text = template.format(place=place, person=person)
                    for status in ("action", "clarification", "unknown"):
                        with self.subTest(location=location_id, text=text, status=status):
                            state = state_at(location_id)
                            manager = EchoingManager(status, (proposal,))
                            before = world_snapshot(state)
                            record = process_action(text, state, manager)
                            self.assertFalse(record.accepted)
                            self.assertEqual(record.response, QUESTION_REPLY)
                            self.assertEqual(manager.requests, [])
                            self.assertEqual(world_snapshot(state), before)

    def test_dropped_case_should_i_look_for_something_does_not_investigate(self) -> None:
        # Restored from the Part H echo test: the AI proposed investigate with an
        # echoed question, and the matching fallback used to run the search.
        state = new_game_state()
        manager = EchoingManager("action", (ActionProposal("investigate"),))
        session = InputSession(state, manager)
        before = world_snapshot(state)
        output = session.handle("Should I look for something")
        self.assertEqual(output.text, QUESTION_REPLY)
        self.assertEqual(state.discovered_clues, [])
        self.assertEqual(state.player_knowledge_ids, [])
        self.assertEqual(world_snapshot(state), before)

    def test_question_as_a_follow_up_answer_does_not_act(self) -> None:
        state = new_game_state()
        session = InputSession(state, FixedQuestionManager("Which place do you mean?"))
        session.handle("take me there")
        session.ai_manager = EchoingManager("action", (ActionProposal("move", "clinic"),))
        before = world_snapshot(state)
        output = session.handle("the clinic?")
        self.assertEqual(output.text, QUESTION_REPLY)
        self.assertEqual(world_snapshot(state), before)

    def test_share_question_gets_nothing_shared(self) -> None:
        state = new_game_state()
        process_action("investigate", state)
        record = process_action("Should I tell Mara about the notice?", state, EchoingManager())
        self.assertEqual(record.response, NOTHING_SHARED)
        self.assertEqual(state.character_memories.for_character("mara_vale"), ())

    def test_instructions_and_where_am_i_still_work(self) -> None:
        state = new_game_state()
        self.assertTrue(process_action("where am i", state).accepted)
        self.assertTrue(process_action("do the search", state, EchoingManager(
            "action", (ActionProposal("investigate"),))).accepted)
        self.assertTrue(process_action("I would like to go to the clinic", state, EchoingManager(
            "action", (ActionProposal("move", "clinic"),))).accepted)


class CharacterLocationTests(unittest.TestCase):
    def test_talk_target_elsewhere_says_where_they_are(self) -> None:
        for character_id, character in CHARACTERS.items():
            for origin in LOCATIONS:
                if origin == character["location"]:
                    continue
                with self.subTest(character=character_id, origin=origin):
                    state = state_at(origin)
                    record = process_action(f"talk to {character['name']}", state)
                    self.assertFalse(record.accepted)
                    self.assertEqual(
                        record.response,
                        f"{character['name']} isn't here. {character['name']} is at {location_name(character_id)}.",
                    )

    def test_where_questions_for_every_character_from_every_location(self) -> None:
        forms = ("where is {}?", "Where's {}", "where can I find {}?", "Where could we find {}")
        for character_id, character in CHARACTERS.items():
            for origin in LOCATIONS:
                for alias in (character["name"], *character["aliases"]):
                    for form in forms:
                        text = form.format(alias)
                        with self.subTest(origin=origin, text=text):
                            state = state_at(origin)
                            manager = EchoingManager()
                            before = world_snapshot(state)
                            record = process_action(text, state, manager)
                            self.assertEqual(record.kind, "where")
                            self.assertEqual(record.target, character_id)
                            place = location_name(character_id)
                            if origin == character["location"]:
                                expected = f"{character['name']} is here at {place}."
                            else:
                                expected = f"{character['name']} is at {place}."
                            self.assertEqual(record.response, expected)
                            self.assertEqual(manager.requests, [])
                            self.assertEqual(world_snapshot(state), before)

    def test_pronouns_mean_the_last_character_the_player_tried_to_talk_to(self) -> None:
        for character_id, character in CHARACTERS.items():
            for pronoun in ("he", "she", "they", "him", "her", "them"):
                with self.subTest(character=character_id, pronoun=pronoun):
                    state = new_game_state()
                    process_action(f"talk to {character['name']}", state)
                    process_action("look around", state)
                    record = process_action(f"where can I find {pronoun}?", state, EchoingManager())
                    self.assertEqual(record.target, character_id)
                    self.assertIn(location_name(character_id), record.response)

    def test_pronoun_with_no_earlier_talk_asks_for_a_name(self) -> None:
        manager = EchoingManager()
        record = process_action("where is he?", new_game_state(), manager)
        self.assertIn("I'm not sure who you mean", record.response)
        self.assertEqual(manager.requests, [])

    def test_missing_person_location_is_never_revealed(self) -> None:
        forms = ("where is {}?", "where can I find {}", "where did {} go?", "where's {}")
        for origin in LOCATIONS:
            for alias in (MISSING_PERSON["name"], MISSING_PERSON["short_name"], *MISSING_PERSON["aliases"]):
                for form in forms:
                    text = form.format(alias)
                    with self.subTest(origin=origin, text=text):
                        state = state_at(origin)
                        manager = EchoingManager()
                        before = world_snapshot(state)
                        record = process_action(text, state, manager)
                        self.assertEqual(record.response, MISSING_PERSON_ANSWER)
                        self.assertIsNone(record.target)
                        for location in LOCATIONS.values():
                            self.assertNotIn(location["name"], record.response)
                        self.assertEqual(manager.requests, [])
                        self.assertEqual(world_snapshot(state), before)
        self.assertEqual(
            MISSING_PERSON_ANSWER,
            "Nobody knows where Dr. Voss is — that's what you're here to find out.",
        )

    def test_where_question_replaces_a_pending_clarification(self) -> None:
        state = new_game_state()
        manager = FixedQuestionManager("Which place do you mean?")
        session = InputSession(state, manager)
        session.handle("take me there")
        self.assertEqual(session.handle("where is Orin?").text, "Orin Bell is at Hilltop Observatory.")
        self.assertIsNone(session.pending)
        self.assertEqual(len(manager.requests), 1)


if __name__ == "__main__":
    unittest.main()

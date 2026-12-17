"""Godot G1 Part D: bridge additions for the walkable world (talk, show, hint, spots)."""

import unittest
from pathlib import Path

from game.content import CHARACTERS, LOCATIONS, MISSING_PERSON, OBJECTIVE, OPENING, PORTRAITS
from game.engine import CASE_SOLVED_REPLY, process_action
from game.session import HELP_TEXT
from game.state import new_game_state
from game.story import beat_happened, unlock_path
from tests.test_bridge import GOAL, START, BridgeTestCase

HERE = next(cid for cid, c in CHARACTERS.items() if c["location"] == START)
AWAY = next(cid for cid, c in CHARACTERS.items() if c["location"] != START)


def tone_of(state, index=-1):
    events = [e for e in state.event_history.snapshot() if e.event_type == "character_conversation"]
    return events[index].details.get("tone")


class WorldStateTests(BridgeTestCase):
    def test_places_carry_descriptions_and_spots_from_the_content(self) -> None:
        for place in self.ok("GET", "/state")["state"]["locations"]:
            location = LOCATIONS[place["id"]]
            self.assertEqual(place["description"], location["description"])
            expected = []
            if location["clue_id"]:
                expected.append((location["clue_id"], location["clue_spot"], "investigate"))
            expected.extend((d["id"], d["spot"], "look") for d in location["details"])
            self.assertEqual([(s["id"], s["label"], s["action"]) for s in place["spots"]], expected)
            self.assertFalse(any(s["found"] for s in place["spots"]))

    def test_a_spot_is_marked_found_once_its_clue_is_known(self) -> None:
        reply = self.click("investigate")
        here = next(p for p in reply["state"]["locations"] if p["id"] == START)
        self.assertTrue(here["spots"][0]["found"])

    def test_everyone_in_an_open_place_is_listed(self) -> None:
        state = self.ok("GET", "/state")["state"]
        self.assertEqual(
            state["characters"],
            [
                {"id": cid, "name": c["name"], "location": c["location"], "gender": c["gender"],
                 "expression": PORTRAITS[cid]["default"]}
                for cid, c in CHARACTERS.items()
            ],
        )
        self.assertNotIn("missing_person", state)

    def test_notebook_lists_what_the_player_can_show(self) -> None:
        self.assertEqual(self.ok("GET", "/state")["state"]["notebook"], [])
        notebook = self.click("investigate")["state"]["notebook"]
        self.assertEqual(len(notebook), 1)
        self.assertEqual(notebook[0]["text"], LOCATIONS[START]["clue_text"])
        self.assertEqual(notebook[0]["name"], LOCATIONS[START]["clue_id"].replace("_", " ").capitalize())
        self.click("talk", HERE)
        names = [entry["name"] for entry in self.ok("GET", "/state")["state"]["notebook"]]
        self.assertIn(f"{CHARACTERS[HERE]['name']}'s statement", names)

    def test_the_station_and_its_spots_stay_hidden_until_it_opens(self) -> None:
        state = self.ok("GET", "/state")["state"]
        self.assertNotIn(GOAL, [p["id"] for p in state["locations"]])
        self.assertNotIn(LOCATIONS[GOAL]["name"].lower(), str(state).lower())
        reply = play_path_b_structured(self)
        self.assertIn(GOAL, [p["id"] for p in reply["state"]["locations"]])
        self.assertEqual(
            reply["state"]["missing_person"],
            {"name": MISSING_PERSON["name"], "location": MISSING_PERSON["location"]},
        )


class OpeningTests(BridgeTestCase):
    def test_opening_has_no_typed_command_help(self) -> None:
        opening = self.ok("GET", "/intro")["opening"]
        self.assertEqual(opening, f"{OBJECTIVE}\n{OPENING}")
        self.assertNotIn(HELP_TEXT, opening)

    def test_new_game_opening_names_the_backup(self) -> None:
        self.click("investigate")
        self.ok("POST", "/new-game")
        reply = self.ok("POST", "/new-game/answer", {"answer": "yes"})
        backup = next(p.name for p in Path(self.temp.name).iterdir() if p.name != "game_state.json")
        self.assertEqual(reply["opening"], f"Your previous game is kept as {backup}.\n{OBJECTIVE}\n{OPENING}")


class TalkTests(BridgeTestCase):
    def test_a_typed_line_is_the_same_as_speaking_to_the_character(self) -> None:
        line = "what did you see that night?"
        typed_state = new_game_state()
        typed = process_action(f"{CHARACTERS[HERE]['name'].split()[0]}, {line}", typed_state)
        reply = self.ok("POST", "/talk", {"character_id": HERE, "text": line})
        record = self.history()[-1]
        self.assertEqual(reply["text"], typed.response)
        self.assertEqual((record.kind, record.target, record.accepted), ("talk", HERE, True))
        self.assertEqual(record.raw_text, line)
        self.assertIsNone(record.interpreted_text)
        self.assertEqual(tone_of(self.bridge.state), tone_of(typed_state))

    def test_tone_comes_from_the_words(self) -> None:
        self.ok("POST", "/talk", {"character_id": HERE, "text": "You're lying to me."})
        typed_state = new_game_state()
        process_action(f"{CHARACTERS[HERE]['name'].split()[0]}, You're lying to me.", typed_state)
        self.assertEqual(tone_of(self.bridge.state), tone_of(typed_state))

    def test_someone_who_is_not_here_is_refused_by_the_engine(self) -> None:
        typed = process_action(f"talk to {CHARACTERS[AWAY]['name']}", new_game_state())
        reply = self.ok("POST", "/talk", {"character_id": AWAY, "text": "hello"})
        self.assertEqual(reply["text"], typed.response)
        self.assertFalse(self.history()[-1].accepted)
        self.assertEqual(self.history()[-1].raw_text, "hello")

    def test_bad_talk_requests_change_nothing(self) -> None:
        for body in (
            {"character_id": "nobody", "text": "hi"},
            {"character_id": HERE, "text": "   "},
            {"character_id": HERE},
            {"character_id": HERE, "text": 5},
            {"text": "hi"},
            {"character_id": MISSING_PERSON["location"], "text": "hi"},
        ):
            with self.subTest(body=body):
                self.assertEqual(self.request("POST", "/talk", body)[0], 400)
        self.assertEqual(self.history(), [])
        self.assertFalse(self.save_path.exists())


class ShowTests(BridgeTestCase):
    def signal_at_the_square(self) -> str:
        self.click("move", "clinic")
        self.click("move", "observatory")
        reply = self.click("investigate")
        self.click("move", "clinic")
        self.click("move", "town_square")
        clue = LOCATIONS["observatory"]["clue_id"]
        return next(e["id"] for e in reply["state"]["notebook"] if e["name"].lower() == clue.replace("_", " "))

    def test_showing_is_the_same_as_telling(self) -> None:
        item_id = self.signal_at_the_square()
        typed_state = new_game_state()
        for command in ("go to clinic", "go to observatory", "investigate", "go to clinic", "go to square"):
            process_action(command, typed_state)
        typed = process_action(f"tell {CHARACTERS[HERE]['name']} about the signal", typed_state)
        reply = self.ok("POST", "/show", {"character_id": HERE, "item_id": item_id})
        record = self.history()[-1]
        self.assertEqual(reply["text"], typed.response)
        self.assertEqual(
            (record.kind, record.target, record.accepted, record.knowledge_id),
            ("inform", HERE, True, item_id),
        )
        self.assertEqual(record.raw_text, f"[click] show the observatory signal to {CHARACTERS[HERE]['name']}")
        self.assertEqual(record.interpreted_text, f"tell {CHARACTERS[HERE]['name']} about the observatory signal")
        self.assertEqual(unlock_path(self.bridge.state, GOAL), unlock_path(typed_state, GOAL))

    def test_impossible_shows_are_refused_by_the_engine_and_recorded(self) -> None:
        item_id = self.signal_at_the_square()
        before = len(self.history())
        reply = self.ok("POST", "/show", {"character_id": AWAY, "item_id": item_id})
        self.assertFalse(self.history()[-1].accepted)
        self.assertEqual(reply["text"], "That person is not at your current location.")
        self.ok("POST", "/show", {"character_id": HERE, "item_id": item_id})
        reply = self.ok("POST", "/show", {"character_id": HERE, "item_id": item_id})
        self.assertEqual(reply["text"], "That person already knows this information.")
        self.assertEqual(len(self.history()), before + 3)

    def test_bad_show_requests_change_nothing(self) -> None:
        self.click("talk", HERE)
        statement = self.ok("GET", "/state")["state"]["notebook"][0]["id"]
        before = len(self.history())
        for body in (
            {"character_id": HERE, "item_id": "not-an-id"},
            {"character_id": "nobody", "item_id": statement},
            {"character_id": HERE},
            {"character_id": HERE, "item_id": 3},
            {"item_id": statement},
        ):
            with self.subTest(body=body):
                self.assertEqual(self.request("POST", "/show", body)[0], 400)
        self.assertEqual(len(self.history()), before)

    def test_an_unknown_clue_cannot_be_shown(self) -> None:
        other = new_game_state()
        process_action("investigate", other)
        foreign = other.player_knowledge_ids[0]
        self.assertEqual(self.request("POST", "/show", {"character_id": HERE, "item_id": foreign})[0], 400)
        self.assertEqual(self.history(), [])


class ActionSourceTests(BridgeTestCase):
    def test_walk_and_interact_are_recorded_as_such(self) -> None:
        self.ok("POST", "/action", {"kind": "move", "target": "clinic", "via": "walk"})
        self.ok("POST", "/action", {"kind": "investigate", "via": "interact"})
        self.assertEqual(
            [r.raw_text for r in self.history()],
            ["[walk] go to North Clinic", "[interact] investigate"],
        )
        self.assertEqual([r.interpreted_text for r in self.history()], ["go to North Clinic", "investigate"])

    def test_unknown_sources_are_rejected(self) -> None:
        for via in ("typed", "", None, 3):
            with self.subTest(via=via):
                self.assertEqual(self.request("POST", "/action", {"kind": "look", "via": via})[0], 400)
        self.assertEqual(self.history(), [])


class HintTests(BridgeTestCase):
    def test_hint_button(self) -> None:
        reply = self.ok("POST", "/hint")
        self.assertTrue(reply["text"].startswith("Hint: "))
        self.assertEqual(self.history(), [])
        self.assertFalse(self.save_path.exists())

    def test_hint_after_the_win(self) -> None:
        play_path_b_structured(self)
        before = len(self.history())
        self.assertEqual(self.ok("POST", "/hint")["text"], CASE_SOLVED_REPLY)
        self.assertEqual(len(self.history()), before)


def play_path_b_structured(case: BridgeTestCase) -> dict:
    """Path B with clicks and Show only: nothing typed."""
    case.click("move", "clinic")
    case.click("move", "observatory")
    reply = case.click("investigate")
    signal = next(e["id"] for e in reply["state"]["notebook"] if "signal" in e["name"].lower())
    case.click("move", "clinic")
    case.click("move", "town_square")
    case.ok("POST", "/show", {"character_id": HERE, "item_id": signal})
    case.click("move", "clinic")
    case.click("move", "observatory")
    return case.click("move", GOAL)


class StructuredPathTests(BridgeTestCase):
    def test_path_b_without_typing(self) -> None:
        reply = play_path_b_structured(self)
        self.assertTrue(reply["state"]["case_solved"])
        self.assertEqual(unlock_path(self.bridge.state, GOAL), "B")
        self.assertTrue(all(r.raw_text.startswith("[click] ") for r in self.history()))

    def test_path_a_with_clicks_talk_and_show(self) -> None:
        self.click("investigate")
        self.click("move", "clinic")
        self.click("investigate")
        sami = next(cid for cid, c in CHARACTERS.items() if c["location"] == "clinic")
        self.click("talk", sami)
        self.ok("POST", "/talk", {"character_id": sami, "text": "Are you all right?"})
        self.ok("POST", "/talk", {"character_id": sami, "text": "Take your time."})
        self.assertTrue(beat_happened(self.bridge.state, "sami_confession"))
        self.click("move", "observatory")
        self.click("look")
        orin = next(cid for cid, c in CHARACTERS.items() if c["location"] == "observatory")
        notebook = self.ok("GET", "/state")["state"]["notebook"]
        log = next(e["id"] for e in notebook if e["name"].lower() == "clinic log")
        self.ok("POST", "/show", {"character_id": orin, "item_id": log})
        self.assertTrue(beat_happened(self.bridge.state, "orin_confession"))
        reply = self.click("move", GOAL)
        self.assertTrue(reply["state"]["case_solved"])
        self.assertEqual(unlock_path(self.bridge.state, GOAL), "A")


if __name__ == "__main__":
    unittest.main()

"""Godot G1 Part A: the local JSON bridge between a game screen and the Python game."""

import contextlib
import http.client
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import main
import server
from game.bridge import MAX_BODY_BYTES, QUIT_TEXT, BridgeServer, GameBridge, is_bindable_loopback
from game.content import CHARACTERS, ENDING, LOCATIONS, OBJECTIVE, OPENING
from game.engine import CASE_SOLVED_REPLY, NEW_GAME_PROMPT, process_action
from game.frontend import start_text
from game.save_lock import ALREADY_RUNNING, SaveLock, SaveLockError
from game.session import HELP_TEXT, NEW_GAME_KEPT, NEW_GAME_QUESTION
from game.state import new_game_state
from game.state_store import load_game, save_game

LOCKED = [place for place, location in LOCATIONS.items() if location.get("locked")]
GOAL = LOCKED[0]
START = new_game_state().player_location


def locked_words(place: str) -> list[str]:
    return [LOCATIONS[place]["name"].lower(), place.replace("_", " ")]


class BridgeTestCase(unittest.TestCase):
    """A real server on a free loopback port, saving into a temporary folder."""

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.save_path = Path(self.temp.name) / "game_state.json"
        self.start_server(GameBridge(new_game_state(), self.save_path))

    def start_server(self, bridge: GameBridge) -> None:
        self.bridge = bridge
        self.server = BridgeServer("127.0.0.1", 0, bridge)
        self.port = self.server.server_address[1]
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method: str, path: str, body=None, headers=None, raw: bytes | None = None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(connection.close)
        sent = dict(headers or {})
        data = raw
        if body is not None:
            data = json.dumps(body).encode("utf-8")
        if data is not None:
            sent.setdefault("Content-Type", "application/json")
        connection.request(method, path, body=data, headers=sent)
        response = connection.getresponse()
        return response.status, json.loads(response.read().decode("utf-8"))

    def ok(self, method: str, path: str, body=None) -> dict:
        if method == "POST" and body is None:
            body = {}
        status, payload = self.request(method, path, body)
        self.assertEqual(status, 200, payload)
        return payload

    def click(self, kind: str, target: str | None = None) -> dict:
        return self.ok("POST", "/action", {"kind": kind, "target": target})

    def say(self, text: str) -> dict:
        return self.ok("POST", "/say", {"text": text})

    def history(self) -> list:
        return self.bridge.state.action_history


class StateEndpointTests(BridgeTestCase):
    def test_fresh_state(self) -> None:
        state = self.ok("GET", "/state")["state"]
        self.assertEqual(state["location"], {"id": START, "name": LOCATIONS[START]["name"]})
        self.assertEqual(state["objective"], OBJECTIVE)
        self.assertEqual(
            [place["id"] for place in state["locations"]],
            [place for place in LOCATIONS if place not in LOCKED],
        )
        current = [place["id"] for place in state["locations"] if place["current"]]
        self.assertEqual(current, [START])
        self.assertEqual(
            state["characters_here"],
            [{"id": cid, "name": c["name"]} for cid, c in CHARACTERS.items() if c["location"] == START],
        )
        self.assertEqual(state["clues"], [])
        self.assertFalse(state["case_solved"])
        self.assertIsNone(state["awaiting"])
        self.assertFalse(state["ai_available"])

    def test_connections_match_the_content(self) -> None:
        for place in self.ok("GET", "/state")["state"]["locations"]:
            expected = [other for other in LOCATIONS[place["id"]]["connections"] if other not in LOCKED]
            self.assertEqual(place["connections"], expected)

    def test_known_clues_are_listed(self) -> None:
        reply = self.click("investigate")
        clue_id = LOCATIONS[START]["clue_id"]
        self.assertIn({"id": clue_id, "text": LOCATIONS[START]["clue_text"]}, reply["state"]["clues"])

    def test_intro_matches_the_terminal_start_text(self) -> None:
        reply = self.ok("GET", "/intro")
        self.assertEqual(reply["text"], start_text(self.bridge.state, resumed=False))
        self.assertIn(OPENING, reply["text"])
        self.assertIn(HELP_TEXT, reply["text"])

    def test_resumed_intro(self) -> None:
        state = new_game_state()
        self.start_server(GameBridge(state, self.save_path, resumed=True))
        text = self.ok("GET", "/intro")["text"]
        self.assertIn(f"You resume your search in {LOCATIONS[START]['name']}.", text)
        self.assertNotIn(OPENING, text)

    def test_intro_carries_the_story_for_screens(self) -> None:
        # Godot G1 Part G: the opening panel, and the Story button that reshows it.
        reply = self.ok("GET", "/intro")
        self.assertFalse(reply["resumed"])
        self.assertEqual(reply["story"], f"{OBJECTIVE}\n{OPENING}")
        self.assertEqual(reply["opening"], reply["story"])
        state = new_game_state()
        self.start_server(GameBridge(state, self.save_path, resumed=True))
        reply = self.ok("GET", "/intro")
        self.assertTrue(reply["resumed"])
        self.assertEqual(reply["story"], f"{OBJECTIVE}\n{OPENING}")
        self.assertEqual(reply["opening"], f"{OBJECTIVE}\nYou resume your search in {LOCATIONS[START]['name']}.")


class ClickTests(BridgeTestCase):
    def test_move_click_travels_records_and_saves(self) -> None:
        target = LOCATIONS[START]["connections"][0]
        reply = self.click("move", target)
        self.assertEqual(reply["text"], f"You travel to {LOCATIONS[target]['name']}.")
        self.assertEqual(reply["state"]["location"]["id"], target)
        self.assertEqual(load_game(self.save_path).player_location, target)
        record = self.history()[-1]
        self.assertEqual(record.raw_text, f"[click] go to {LOCATIONS[target]['name']}")
        self.assertEqual(record.interpreted_text, f"go to {LOCATIONS[target]['name']}")
        self.assertEqual((record.kind, record.target, record.accepted), ("move", target, True))

    def test_clicks_match_the_typed_commands(self) -> None:
        here = [cid for cid, c in CHARACTERS.items() if c["location"] == START][0]
        cases = (
            ("move", LOCATIONS[START]["connections"][0], f"go to {LOCATIONS[LOCATIONS[START]['connections'][0]]['name']}"),
            ("look", None, "look around"),
            ("investigate", None, "investigate"),
            ("talk", here, f"talk to {CHARACTERS[here]['name']}"),
        )
        for kind, target, typed in cases:
            with self.subTest(kind=kind):
                typed_state = new_game_state()
                typed_record = process_action(typed, typed_state)
                bridge = GameBridge(new_game_state(), Path(self.temp.name) / f"{kind}.json")
                reply = bridge.click(kind, target)
                click_record = bridge.state.action_history[-1]
                self.assertEqual(reply["text"], typed_record.response)
                for field in ("kind", "target", "accepted", "reason", "response", "knowledge_id"):
                    self.assertEqual(getattr(click_record, field), getattr(typed_record, field), field)
                self.assertEqual(bridge.state.player_location, typed_state.player_location)
                self.assertEqual(bridge.state.discovered_clues, typed_state.discovered_clues)
                self.assertEqual(
                    [e.event_type for e in bridge.state.event_history.snapshot()],
                    [e.event_type for e in typed_state.event_history.snapshot()],
                )
                self.assertTrue(click_record.raw_text.startswith("[click] "))

    def test_impossible_clicks_are_refused_by_the_engine_and_recorded(self) -> None:
        far = next(
            place for place in LOCATIONS
            if place not in LOCKED and place != START and place not in LOCATIONS[START]["connections"]
        )
        typed = process_action(f"go to {LOCATIONS[far]['name']}", new_game_state())
        reply = self.click("move", far)
        self.assertEqual(reply["text"], typed.response)
        self.assertIn(f"To reach the {LOCATIONS[far]['name']}, go to", reply["text"])
        self.assertEqual(reply["state"]["location"]["id"], START)
        self.assertFalse(self.history()[-1].accepted)

        away = next(cid for cid, c in CHARACTERS.items() if c["location"] != START)
        typed = process_action(f"talk to {CHARACTERS[away]['name']}", new_game_state())
        reply = self.click("talk", away)
        self.assertEqual(reply["text"], typed.response)
        self.assertFalse(self.history()[-1].accepted)
        self.assertEqual(len(self.history()), 2)

        reply = self.click("move", START)
        self.assertEqual(reply["text"], f"You're already at {LOCATIONS[START]['name']}.")

    def test_invalid_clicks_are_rejected_and_nothing_is_recorded(self) -> None:
        bad = (
            {"kind": "fly", "target": None},
            {"kind": "move", "target": "nowhere"},
            {"kind": "move", "target": None},
            {"kind": "move", "target": GOAL},
            {"kind": "talk", "target": "dr_elian_voss"},
            {"kind": "talk", "target": LOCATIONS[START]["name"]},
            {"kind": "look", "target": START},
            {"kind": "investigate", "target": "x"},
            {"kind": 3},
            {"kind": "move", "target": ["clinic"]},
            {"target": START},
            {"kind": "inform", "target": None},
            {"kind": "confront", "target": None},
        )
        for body in bad:
            with self.subTest(body=body):
                status, payload = self.request("POST", "/action", body)
                self.assertEqual(status, 400)
                self.assertIn("error", payload)
        self.assertEqual(self.history(), [])
        self.assertFalse(self.save_path.exists())
        self.assertEqual(self.bridge.state.player_location, START)

    def test_a_locked_place_is_refused_like_an_unknown_one(self) -> None:
        _, unknown = self.request("POST", "/action", {"kind": "move", "target": "nowhere"})
        _, locked = self.request("POST", "/action", {"kind": "move", "target": GOAL})
        self.assertEqual(locked, unknown)

    def test_a_click_after_the_win_says_the_case_is_solved(self) -> None:
        play_path_b(self)
        before = len(self.history())
        reply = self.click("look")
        self.assertEqual(reply["text"], CASE_SOLVED_REPLY)
        self.assertEqual(len(self.history()), before + 1)
        self.assertFalse(self.history()[-1].accepted)


class SayTests(BridgeTestCase):
    def test_typed_input_uses_the_terminal_session(self) -> None:
        target = LOCATIONS[START]["connections"][0]
        reply = self.say(f"go to {LOCATIONS[target]['name']}")
        self.assertEqual(reply["state"]["location"]["id"], target)
        self.assertEqual(self.history()[-1].raw_text, f"go to {LOCATIONS[target]['name']}")
        self.assertTrue(self.save_path.exists())

    def test_did_you_mean_follow_up(self) -> None:
        target = LOCATIONS[START]["connections"][0]
        name = LOCATIONS[target]["name"]
        typo = name.split()[-1][:-1] + "x"
        reply = self.say(f"go to {typo}")
        self.assertIn(f"Did you mean {name}?", reply["text"])
        self.assertEqual(reply["state"]["awaiting"], "clarification")
        reply = self.say("yes")
        self.assertEqual(reply["state"]["location"]["id"], target)
        self.assertIsNone(reply["state"]["awaiting"])

    def test_a_valid_click_drops_a_pending_question_and_an_invalid_one_does_not(self) -> None:
        self.say("go to " + LOCATIONS[LOCATIONS[START]["connections"][0]]["name"].split()[-1][:-1] + "x")
        self.request("POST", "/action", {"kind": "fly"})
        self.assertEqual(self.ok("GET", "/state")["state"]["awaiting"], "clarification")
        reply = self.click("look")
        self.assertIsNone(reply["state"]["awaiting"])

    def test_blank_help_hint_and_quit(self) -> None:
        self.assertEqual(self.say("   ")["text"], "")
        self.assertEqual(self.say("help")["text"], HELP_TEXT)
        self.assertTrue(self.say("hint")["text"].startswith("Hint: "))
        self.assertFalse(self.save_path.exists())
        reply = self.say("quit")
        self.assertEqual(reply["text"], QUIT_TEXT)
        self.assertTrue(self.save_path.exists())

    def test_text_must_be_text(self) -> None:
        for body in ({}, {"text": None}, {"text": 5}):
            status, _ = self.request("POST", "/say", body)
            self.assertEqual(status, 400)
        self.assertEqual(self.history(), [])


class NewGameTests(BridgeTestCase):
    def test_no_keeps_the_game(self) -> None:
        self.click("investigate")
        saved = self.save_path.read_bytes()
        reply = self.ok("POST", "/new-game")
        self.assertEqual(reply["text"], NEW_GAME_QUESTION)
        self.assertEqual(reply["state"]["awaiting"], "new_game")
        reply = self.ok("POST", "/new-game/answer", {"answer": "no"})
        self.assertEqual(reply["text"], NEW_GAME_KEPT)
        self.assertIsNone(reply["state"]["awaiting"])
        self.assertEqual(self.save_path.read_bytes(), saved)
        self.assertEqual(sorted(p.name for p in Path(self.temp.name).iterdir()), ["game_state.json"])

    def test_yes_backs_up_and_starts_fresh(self) -> None:
        self.click("move", LOCATIONS[START]["connections"][0])
        saved = self.save_path.read_bytes()
        self.ok("POST", "/new-game")
        reply = self.ok("POST", "/new-game/answer", {"answer": "yes"})
        self.assertTrue(reply["new_game"])
        backups = [p for p in Path(self.temp.name).iterdir() if p.name != "game_state.json"]
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), saved)
        self.assertIn(f"Your previous game is kept as {backups[0].name}.", reply["text"])
        self.assertIn(OPENING, reply["text"])
        self.assertEqual(reply["story"], f"{OBJECTIVE}\n{OPENING}")
        self.assertFalse(reply["resumed"])
        self.assertEqual(reply["state"]["location"]["id"], START)
        self.assertEqual(load_game(self.save_path).to_dict(), self.bridge.state.to_dict())
        self.assertEqual(self.bridge.state.action_history, [])

    def test_typed_new_game_and_yes_work_too(self) -> None:
        self.click("investigate")
        self.assertEqual(self.say("new game")["text"], NEW_GAME_QUESTION)
        reply = self.say("yes")
        self.assertTrue(reply["new_game"])
        self.assertEqual(reply["state"]["clues"], [])

    def test_answers_are_checked(self) -> None:
        status, _ = self.request("POST", "/new-game/answer", {"answer": "yes"})
        self.assertEqual(status, 409)
        self.ok("POST", "/new-game")
        status, _ = self.request("POST", "/new-game/answer", {"answer": "maybe"})
        self.assertEqual(status, 400)
        self.assertEqual(self.ok("GET", "/state")["state"]["awaiting"], "new_game")
        self.assertFalse(self.save_path.exists())

    def test_new_game_after_the_win(self) -> None:
        play_path_b(self)
        self.ok("POST", "/new-game")
        reply = self.ok("POST", "/new-game/answer", {"answer": "yes"})
        self.assertFalse(reply["state"]["case_solved"])
        self.assertEqual(reply["state"]["location"]["id"], START)


def play_path_b(case: BridgeTestCase) -> dict:
    """The scripted Path B win, by clicks, plus typed words to Mara."""
    case.click("move", "clinic")
    case.click("move", "observatory")
    case.click("investigate")
    case.click("move", "clinic")
    case.click("move", "town_square")
    case.say("tell mara about the signal")
    case.click("move", "clinic")
    case.click("move", "observatory")
    return case.click("move", GOAL)


class PathBTests(BridgeTestCase):
    def test_locked_place_stays_hidden_until_path_b_unlocks_it(self) -> None:
        def mentions_goal(payload) -> bool:
            text = json.dumps(payload).lower()
            return GOAL in text or any(word in text for word in locked_words(GOAL))

        self.assertFalse(mentions_goal(self.ok("GET", "/state")))
        self.assertFalse(mentions_goal(self.ok("GET", "/intro")))
        for kind, target in (("move", "clinic"), ("move", "observatory"), ("investigate", None)):
            self.assertFalse(mentions_goal(self.click(kind, target)["state"]))
        self.click("move", "clinic")
        self.click("move", "town_square")
        reply = self.say("tell mara about the signal")
        self.assertTrue(mentions_goal(reply["state"]))
        goal = [place for place in reply["state"]["locations"] if place["id"] == GOAL]
        self.assertEqual(goal[0]["connections"], list(LOCATIONS[GOAL]["connections"]))

    def test_full_path_b_win_through_the_bridge(self) -> None:
        reply = play_path_b(self)
        self.assertIn(ENDING["solved"], reply["text"])
        self.assertIn(NEW_GAME_PROMPT, reply["text"])
        self.assertTrue(reply["state"]["case_solved"])
        self.assertEqual(reply["state"]["location"]["id"], GOAL)
        saved = load_game(self.save_path)
        self.assertEqual(saved.to_dict(), self.bridge.state.to_dict())
        clicks = [r for r in saved.action_history if r.raw_text.startswith("[click] ")]
        self.assertEqual(len(clicks), len(saved.action_history) - 1)


class SecurityTests(BridgeTestCase):
    def test_only_ipv4_loopback_can_be_bound(self) -> None:
        for host in ("0.0.0.0", "192.168.1.5", "10.0.0.1", "::", "::1", "example.com", ""):
            with self.subTest(host=host):
                self.assertFalse(is_bindable_loopback(host))
                with self.assertRaises(ValueError):
                    BridgeServer(host, 0, self.bridge)
        for host in ("127.0.0.1", "localhost", "127.0.0.2"):
            self.assertTrue(is_bindable_loopback(host))

    def test_non_loopback_clients_are_refused(self) -> None:
        with patch("game.bridge.is_loopback_host", return_value=False):
            status, _ = self.request("POST", "/action", {"kind": "look"})
        self.assertEqual(status, 403)
        self.assertEqual(self.history(), [])

    def test_foreign_host_and_web_origin_are_refused(self) -> None:
        for headers in ({"Host": "evil.example:80"}, {"Host": f"evil.example:{self.port}"},
                        {"Origin": "http://evil.example"}):
            with self.subTest(headers=headers):
                status, _ = self.request("POST", "/action", {"kind": "look"}, headers=headers)
                self.assertEqual(status, 403)
        status, _ = self.request("GET", "/state", headers={"Host": f"localhost:{self.port}"})
        self.assertEqual(status, 200)
        self.assertEqual(self.history(), [])

    def test_bodies_must_be_small_json_objects(self) -> None:
        cases = (
            ({"Content-Type": "text/plain"}, b'{"kind": "look"}', 415),
            ({}, b"not json", 400),
            ({}, b'["look"]', 400),
            ({}, b"\xff\xfe", 400),
            ({}, b"{" + b" " * (MAX_BODY_BYTES + 1) + b"}", 413),
        )
        for headers, raw, expected in cases:
            with self.subTest(expected=expected, raw=raw[:20]):
                status, _ = self.request("POST", "/action", headers=headers, raw=raw)
                self.assertEqual(status, expected)
        self.assertEqual(self.history(), [])

    def test_unknown_paths_and_methods(self) -> None:
        self.assertEqual(self.request("GET", "/nope")[0], 404)
        self.assertEqual(self.request("GET", "/action")[0], 405)
        self.assertEqual(self.request("POST", "/state", {})[0], 405)

    def test_an_internal_error_is_reported_and_the_server_keeps_running(self) -> None:
        with patch.object(self.bridge, "view", side_effect=RuntimeError("boom")), \
                contextlib.redirect_stderr(io.StringIO()):
            status, payload = self.request("GET", "/state")
        self.assertEqual(status, 500)
        self.assertIn("error", payload)
        self.assertEqual(self.request("GET", "/state")[0], 200)


class SaveLockTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.save_path = Path(self.temp.name) / "game_state.json"

    def test_only_one_holder_at_a_time(self) -> None:
        first = SaveLock(self.save_path).acquire()
        with self.assertRaises(SaveLockError) as error:
            SaveLock(self.save_path).acquire()
        self.assertEqual(str(error.exception), ALREADY_RUNNING)
        first.release()
        with SaveLock(self.save_path) as second:
            self.assertTrue(second.held)
        self.assertFalse(second.held)
        self.assertFalse(self.save_path.exists())

    def test_terminal_refuses_to_start_while_the_save_is_locked(self) -> None:
        save_game(new_game_state(), self.save_path)
        saved = self.save_path.read_bytes()
        output = io.StringIO()
        with SaveLock(self.save_path), patch.object(main, "SAVE_PATH", self.save_path), \
                patch.object(main, "setup_ai", side_effect=AssertionError("must not start")), \
                patch("builtins.input", side_effect=AssertionError("must not prompt")), \
                contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit) as exit_info:
                main.main()
        self.assertEqual(exit_info.exception.code, 1)
        self.assertIn(ALREADY_RUNNING, output.getvalue())
        self.assertEqual(self.save_path.read_bytes(), saved)

    def test_server_refuses_to_start_while_the_save_is_locked(self) -> None:
        output = io.StringIO()
        with SaveLock(self.save_path), patch.object(main, "SAVE_PATH", self.save_path), \
                patch.object(main, "setup_ai", side_effect=AssertionError("must not start")), \
                contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit):
                server.run(["--port", "0"])
        self.assertIn(ALREADY_RUNNING, output.getvalue())
        self.assertFalse(self.save_path.exists())

    def test_terminal_releases_the_lock_when_it_quits(self) -> None:
        with patch.object(main, "SAVE_PATH", self.save_path), \
                patch.object(main, "setup_ai", return_value=None), \
                patch("builtins.input", return_value="quit"), \
                contextlib.redirect_stdout(io.StringIO()):
            main.main()
        with SaveLock(self.save_path) as lock:
            self.assertTrue(lock.held)


class ServerStartTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.save_path = Path(self.temp.name) / "game_state.json"

    def run_server(self, argv) -> str:
        output = io.StringIO()
        with patch.object(main, "SAVE_PATH", self.save_path), \
                patch.object(main, "setup_ai", side_effect=AssertionError("must not start")), \
                contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit) as exit_info:
                server.run(argv)
        self.assertEqual(exit_info.exception.code, 1)
        return output.getvalue()

    def test_non_loopback_host_is_refused_before_the_save_is_touched(self) -> None:
        for host in ("0.0.0.0", "192.168.1.5"):
            text = self.run_server(["--host", host, "--port", "0"])
            self.assertIn("only listens on loopback", text)
        self.assertEqual(list(Path(self.temp.name).iterdir()), [])

    def test_an_unreadable_save_is_left_untouched(self) -> None:
        raw = b'{"schema_version": 99, "state": {}}'
        self.save_path.write_bytes(raw)
        text = self.run_server(["--port", "0"])
        self.assertIn("It has not been changed", text)
        self.assertEqual(self.save_path.read_bytes(), raw)

    def test_server_loads_the_save_and_serves_it(self) -> None:
        state = new_game_state()
        process_action("go to clinic", state)
        save_game(state, self.save_path)
        bridges = []

        def fake_serve(self_server):
            bridges.append(self_server.bridge)
            raise KeyboardInterrupt

        with patch.object(main, "SAVE_PATH", self.save_path), \
                patch.object(main, "setup_ai", return_value=None), \
                patch.object(BridgeServer, "serve_forever", fake_serve), \
                contextlib.redirect_stdout(io.StringIO()):
            server.run(["--port", "0"])
        self.assertTrue(bridges[0].resumed)
        self.assertEqual(bridges[0].state.player_location, "clinic")
        with SaveLock(self.save_path) as lock:
            self.assertTrue(lock.held)


class TerminalOutputTests(unittest.TestCase):
    def test_start_text_is_unchanged(self) -> None:
        state = new_game_state()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main.show_start(state, resumed=False)
        expected = (
            "\nNEBULA: Lumen\n\n"
            f"{OBJECTIVE}\n{OPENING}\n"
            f"{main.locations_line(state)}\n"
            "Characters: " + ", ".join(c["name"] for c in CHARACTERS.values()) + "\n"
            f"{HELP_TEXT}\n"
            "If asked to clarify an action, answer with the missing place or person, or type 'cancel'.\n"
        )
        self.assertEqual(output.getvalue(), expected)


if __name__ == "__main__":
    unittest.main()

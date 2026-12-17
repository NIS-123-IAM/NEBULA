"""A local JSON bridge between a game screen (Godot) and the Python game.

Python owns all game truth: the screen sends clicks and typed text, and draws
what comes back. Every request goes through the same InputSession and engine
path as the terminal game, and the game is saved after each action.

Only loopback is served. Requests are handled one at a time, so two clicks can
never change the game at once.
"""

import ipaddress
import json
import sys
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

from game.ai.manager import AIManager
from game.content import CHARACTERS, GAME_TITLE, LOCATIONS, MISSING_PERSON, OBJECTIVE
from game.engine import InvalidClick, item_display_name, show_items
from game.frontend import ending_view, opening_text, start_new_game, start_text, story_text
from game.knowledge import CLUE_IDS
from game.language import tr, use_language
from game.models import GameState
from game.portraits import expression_for
from game.session import NEW_GAME_WORDS, InputSession, SessionOutput
from game.state_store import save_game
from game.story import case_solved, open_connections, open_locations
from game.updates import UpdateCheck
from game.version import VERSION

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
MAX_BODY_BYTES = 16 * 1024
# A refused body is read and dropped up to this size, so the client still gets the reply.
_MAX_DISCARD_BYTES = 1024 * 1024
QUIT_TEXT = "Game saved. You can close the game window."
# Sent by GET /hello, so a screen can tell a NEBULA server from anything else on a port.
SERVER_NAME = "NEBULA"
# The language the player chose on the screen ("en" or "hi"), sent with every request.
LANGUAGE_HEADER = "X-Nebula-Language"


class BridgeError(Exception):
    """A request the bridge refuses; nothing in the game changed."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


class GameBridge:
    """The game behind the endpoints, without any networking."""

    def __init__(
        self,
        state: GameState,
        save_path: str | Path,
        ai_manager: AIManager | None = None,
        resumed: bool = False,
        updates: UpdateCheck | None = None,
    ) -> None:
        self.save_path = Path(save_path)
        self.resumed = resumed
        # The update check, or None where there is none (tests, a server started by hand).
        self.update_check = updates
        self.session = InputSession(state, ai_manager)

    @property
    def state(self) -> GameState:
        return self.session.state

    def set_ai(self, ai_manager: AIManager | None) -> None:
        self.session.ai_manager = ai_manager

    # Read-only views.

    def view(self) -> dict[str, Any]:
        """What a screen may draw. Locked places are left out until they unlock."""
        state = self.state
        here = state.player_location
        clues: dict[str, str] = {}
        for item in state.knowledge_items:
            if item.label in CLUE_IDS and state.player_knows(item.knowledge_id):
                clues.setdefault(item.label, tr(item.content))
        places = open_locations(state)
        view = {
            "objective": tr(OBJECTIVE),
            "location": {"id": here, "name": LOCATIONS[here]["name"]},
            "locations": [
                {
                    "id": place,
                    "name": LOCATIONS[place]["name"],
                    "description": tr(LOCATIONS[place]["description"]),
                    "connections": list(open_connections(state, place)),
                    "current": place == here,
                    "spots": _spots(place, clues),
                }
                for place in places
            ],
            "characters_here": [
                {"id": person_id, "name": person["name"]}
                for person_id, person in CHARACTERS.items()
                if person["location"] == here
            ],
            # Everyone standing in an open place, so a screen can show them there,
            # with the face they show before anything is said (no reply events, so
            # never a face that belongs to one reply, such as Mara's deduction).
            "characters": [
                {
                    "id": person_id, "name": person["name"], "location": person["location"],
                    "gender": person["gender"],
                    "expression": expression_for(state, person_id),
                }
                for person_id, person in CHARACTERS.items()
                if person["location"] in places
            ],
            "clues": [{"id": label, "text": text} for label, text in clues.items()],
            # What the player knows and can show someone, by knowledge ID: clues
            # (facts found) and statements (what someone said, with who said it).
            "notebook": [_notebook_entry(item) for item in show_items(state)],
            "case_solved": case_solved(state),
            "awaiting": self.session.awaiting,
            "ai_available": self.session.ai_manager is not None,
        }
        if view["case_solved"]:
            view["missing_person"] = {
                "name": MISSING_PERSON["name"],
                "location": MISSING_PERSON["location"],
            }
            view["ending"] = ending_view(state)
        return view

    def hello(self) -> dict[str, Any]:
        """Who is answering, and whether the local AI is on; nothing about the game."""
        return {"server": SERVER_NAME, "ai": self.session.ai_manager is not None}

    def title(self) -> dict[str, Any]:
        """What a title screen shows: the game's name and version, and whether a save can be continued."""
        save_exists = self.save_path.exists()
        return {
            "title": GAME_TITLE,
            "version": VERSION,
            "save_exists": save_exists,
            "place": LOCATIONS[self.state.player_location]["name"] if save_exists else None,
            "case_solved": case_solved(self.state),
            "ai": self.session.ai_manager is not None,
            "state": self.view(),
        }

    def updates(self, check: Any) -> dict[str, Any]:
        """Whether a newer release is out. The check starts only when the screen asks
        (its setting is on), runs in the background, and never downloads anything."""
        if check is not True or self.update_check is None:
            return {"state": "off", "available": False}
        self.update_check.start()
        return self.update_check.status()

    def resume(self) -> dict[str, Any]:
        """Continue the saved game: where the search resumes, for the centred panel."""
        if not self.save_path.exists():
            raise BridgeError(409, "There is no saved game to continue.")
        return {
            "text": start_text(self.state, resumed=True),
            "opening": opening_text(self.state, resumed=True),
            "story": story_text(),
            "resumed": True,
            "state": self.view(),
        }

    def intro(self) -> dict[str, Any]:
        return {
            "text": start_text(self.state, self.resumed),
            "opening": opening_text(self.state, self.resumed),
            "story": story_text(),
            "resumed": self.resumed,
            "state": self.view(),
        }

    # Actions.

    def click(self, kind: Any, target: Any = None, via: Any = "click") -> dict[str, Any]:
        if (
            not isinstance(kind, str)
            or not (target is None or isinstance(target, str))
            or not isinstance(via, str)
        ):
            raise BridgeError(400, "An action needs a text 'kind', an optional text 'target' and 'via'.")
        mark = self._mark()
        try:
            output = self.session.handle_click(kind, target, via)
        except InvalidClick as exc:
            raise BridgeError(400, str(exc)) from None
        return self._finish(output, mark)

    def talk(self, character_id: Any, text: Any) -> dict[str, Any]:
        if not isinstance(character_id, str) or not isinstance(text, str):
            raise BridgeError(400, "Talking needs a text 'character_id' and 'text'.")
        mark = self._mark()
        try:
            output = self.session.handle_speech(character_id, text)
        except InvalidClick as exc:
            raise BridgeError(400, str(exc)) from None
        return self._finish(output, mark)

    def show(self, character_id: Any, item_id: Any) -> dict[str, Any]:
        if not isinstance(character_id, str) or not isinstance(item_id, str):
            raise BridgeError(400, "Showing needs a text 'character_id' and 'item_id'.")
        mark = self._mark()
        try:
            output = self.session.handle_show(character_id, item_id)
        except InvalidClick as exc:
            raise BridgeError(400, str(exc)) from None
        return self._finish(output, mark)

    def hint(self) -> dict[str, Any]:
        return self._finish(self.session.hint())

    def say(self, text: Any) -> dict[str, Any]:
        if not isinstance(text, str):
            raise BridgeError(400, "'text' must be text.")
        mark = self._mark()
        return self._finish(self.session.handle(text), mark)

    def ask_new_game(self) -> dict[str, Any]:
        return self._finish(self.session.handle(NEW_GAME_WORDS[0]))

    def answer_new_game(self, answer: Any) -> dict[str, Any]:
        if self.session.awaiting != "new_game":
            raise BridgeError(409, "No new game question is waiting for an answer.")
        if answer not in ("yes", "no"):
            raise BridgeError(400, "The answer must be 'yes' or 'no'.")
        return self._finish(self.session.handle(answer))

    def _mark(self) -> tuple[int, int]:
        """How much history there is before a request, to find what it added."""
        return len(self.state.event_history.snapshot()), len(self.state.action_history)

    def _expression(self, mark: tuple[int, int]) -> dict[str, str] | None:
        """The face of the character this request involved, if it involved one."""
        events_before, records_before = mark
        person = next(
            (
                record.target for record in reversed(self.state.action_history[records_before:])
                if record.accepted and record.kind in ("talk", "inform", "confront")
                and record.target in CHARACTERS
            ),
            None,
        )
        if person is None:
            return None
        events = self.state.event_history.snapshot()[events_before:]
        return {"character_id": person, "expression": expression_for(self.state, person, events)}

    def _finish(self, output: SessionOutput, mark: tuple[int, int] | None = None) -> dict[str, Any]:
        if output.new_game:
            state, backup = start_new_game(self.save_path)
            self.session = InputSession(state, self.session.ai_manager)
            self.resumed = False
            text = start_text(state, resumed=False)
            if backup is not None:
                text = f"{_backup_line(backup)}\n{text}"
            opening = opening_text(state, resumed=False)
            if backup is not None:
                opening = f"{_backup_line(backup)}\n{opening}"
            return {"text": text, "opening": opening, "story": story_text(), "resumed": False,
                    "state": self.view(), "new_game": True}
        if output.quit:
            save_game(self.state, self.save_path)
            return {"text": tr(QUIT_TEXT), "state": self.view()}
        if output.save:
            save_game(self.state, self.save_path)
        reply = {"text": output.text or "", "state": self.view()}
        expression = self._expression(mark) if mark is not None else None
        if expression is not None:
            reply["expression"] = expression
        return reply


def _backup_line(backup: Path) -> str:
    return tr("Your previous game is kept as {name}.", name=backup.name)


def _notebook_entry(item) -> dict[str, Any]:
    source = item.source_character_id
    return {
        "id": item.knowledge_id,
        "name": item_display_name(item),
        "text": tr(item.content),
        "kind": "statement" if item.kind == "claim" else "clue",
        "source": CHARACTERS[source]["name"] if source in CHARACTERS else None,
    }


def _spots(place: str, known: dict[str, str]) -> list[dict[str, Any]]:
    """The objects a screen shows in a place, each doing what its typed command does."""
    location = LOCATIONS[place]
    spots = []
    if location.get("clue_id") and location.get("clue_spot"):
        spots.append({
            "id": location["clue_id"], "label": tr(location["clue_spot"]),
            "action": "investigate", "found": location["clue_id"] in known,
        })
    for detail in location["details"]:
        if detail.get("spot"):
            spots.append({
                "id": detail["id"], "label": tr(detail["spot"]),
                "action": "look", "found": detail["id"] in known,
            })
    return spots


def is_loopback_host(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def is_bindable_loopback(host: str) -> bool:
    """The server binds IPv4 loopback only (127.0.0.0/8), or 'localhost' as 127.0.0.1."""
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.version == 4 and address.is_loopback


class _Handler(BaseHTTPRequestHandler):
    server: "BridgeServer"
    # HTTP/1.0 closes each connection after its reply, so an idle client can't
    # hold the single-threaded server.
    protocol_version = "HTTP/1.0"
    server_version = "NEBULA-bridge"
    sys_version = ""

    def do_GET(self) -> None:
        self._serve("GET")

    def do_POST(self) -> None:
        self._serve("POST")

    def _serve(self, method: str) -> None:
        self._body_read = False
        try:
            self._check_caller()
            body = self._read_json() if method == "POST" else {}
            with use_language(self.headers.get(LANGUAGE_HEADER)):
                payload = self._route(method, body)
        except BridgeError as exc:
            self._discard_body()
            self._reply(exc.status, {"error": exc.message})
            return
        except Exception:
            traceback.print_exc(file=sys.stderr)
            self._reply(500, {"error": "The game hit an internal error; nothing was saved for this request."})
            return
        self._reply(200, payload)

    def _check_caller(self) -> None:
        if not is_loopback_host(self.client_address[0]):
            raise BridgeError(403, "Only this computer may use the NEBULA server.")
        # Guards against a web page reaching the server: browsers send Origin, and a
        # DNS trick would arrive with a foreign Host name. Godot sends neither.
        if self.headers.get("Origin") is not None:
            raise BridgeError(403, "Requests from web pages are refused.")
        port = self.server.server_address[1]
        allowed = {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}
        if (self.headers.get("Host") or "").lower() not in allowed:
            raise BridgeError(403, "Unexpected Host header.")

    def _read_json(self) -> dict[str, Any]:
        content_type = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if content_type != "application/json":
            raise BridgeError(415, "Send JSON with Content-Type: application/json.")
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            raise BridgeError(400, "Bad Content-Length.") from None
        if length < 0 or length > MAX_BODY_BYTES:
            raise BridgeError(413, "Request body too large.")
        raw = self.rfile.read(length) if length else b"{}"
        self._body_read = True
        try:
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise BridgeError(400, "The body is not valid JSON.") from None
        if not isinstance(body, dict):
            raise BridgeError(400, "The body must be a JSON object.")
        return body

    def _discard_body(self) -> None:
        """Read an unread body before refusing, so the client gets the reply.

        Closing a socket with unread data resets the connection on some systems.
        """
        if self._body_read:
            return
        self._body_read = True
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            return
        remaining = min(length, _MAX_DISCARD_BYTES)
        while remaining > 0:
            chunk = self.rfile.read(min(remaining, 64 * 1024))
            if not chunk:
                return
            remaining -= len(chunk)

    def _route(self, method: str, body: dict[str, Any]) -> dict[str, Any]:
        bridge = self.server.bridge
        routes = {
            ("GET", "/hello"): bridge.hello,
            ("GET", "/state"): lambda: {"state": bridge.view(), "story": story_text()},
            ("GET", "/intro"): bridge.intro,
            ("GET", "/title"): bridge.title,
            ("POST", "/continue"): bridge.resume,
            ("POST", "/action"): lambda: bridge.click(
                body.get("kind"), body.get("target"), body.get("via", "click")
            ),
            ("POST", "/say"): lambda: bridge.say(body.get("text")),
            ("POST", "/talk"): lambda: bridge.talk(body.get("character_id"), body.get("text")),
            ("POST", "/show"): lambda: bridge.show(body.get("character_id"), body.get("item_id")),
            ("POST", "/hint"): bridge.hint,
            ("POST", "/updates"): lambda: bridge.updates(body.get("check")),
            ("POST", "/new-game"): bridge.ask_new_game,
            ("POST", "/new-game/answer"): lambda: bridge.answer_new_game(body.get("answer")),
        }
        path = self.path.split("?", 1)[0]
        handler = routes.get((method, path))
        if handler is None:
            if any(route_path == path for _, route_path in routes):
                raise BridgeError(405, f"{method} is not allowed for {path}.")
            raise BridgeError(404, f"No endpoint {path}.")
        return handler()

    def _reply(self, status: int, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format: str, *args: Any) -> None:
        if self.server.verbose:
            super().log_message(format, *args)


class BridgeServer(HTTPServer):
    """Single-threaded on purpose: one request at a time keeps changes in order."""

    # On Windows, address reuse would let a second server share the port.
    allow_reuse_address = False

    def __init__(self, host: str, port: int, bridge: GameBridge, verbose: bool = False) -> None:
        if not is_bindable_loopback(host):
            raise ValueError(f"The NEBULA server only listens on loopback (127.0.0.1), not {host!r}.")
        self.bridge = bridge
        self.verbose = verbose
        super().__init__(("127.0.0.1" if host == "localhost" else host, port), _Handler)

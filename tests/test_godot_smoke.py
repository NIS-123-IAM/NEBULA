"""Godot G1 Parts B, D and F: the walkable Godot screen, headless, against real test servers.

Runs the Godot console build when it can be found: set NEBULA_GODOT to its
path, or keep it in D:/Tools/Godot or the Downloads folder. Otherwise skipped.
"""

import glob
import json
import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

from game.bridge import BridgeServer, GameBridge
from game.content import (
    CHARACTERS, ENDING_SCREEN, GAME_TITLE, LOCATIONS, MISSING_PERSON_PORTRAIT, OBJECTIVE, OPENING, PORTRAITS,
)
from game.credits import BUILT_WITH, SOUNDS, TEAM
from game.engine import CASE_SOLVED_REPLY, process_action
from game.language import CATALOG
from game.save_lock import ALREADY_RUNNING, SaveLock
from game.session import NEW_GAME_QUESTION
from game.state import new_game_state
from game.state_store import save_game
from game.portraits import expression_for
from game.story import beat_happened, unlock_path
from game.updates import FEED_ENV, UpdateCheck
from game.version import VERSION
from tests.test_story_logic import PATH_A

REPO = Path(__file__).resolve().parent.parent
PROJECT = REPO / "godot"
PERSONAL_SAVE = REPO / "saves" / "game_state.json"
_PATTERNS = (
    "D:/Tools/Godot/**/Godot_v4*_console.exe",
    str(Path.home() / "Downloads" / "**" / "Godot_v4*_console.exe"),
)
START = new_game_state().player_location
GOAL = next(place for place, location in LOCATIONS.items() if location.get("locked"))
SIGNAL_AT_SQUARE = ("go to clinic", "go to observatory", "investigate", "go to clinic", "go to square")
PATH_B = (*SIGNAL_AT_SQUARE, "tell mara about the signal", "go to clinic", "go to observatory", f"go to {LOCATIONS[GOAL]['name']}")


def find_godot() -> str | None:
    configured = os.environ.get("NEBULA_GODOT")
    if configured:
        return configured if Path(configured).is_file() else None
    for pattern in _PATTERNS:
        found = sorted(glob.glob(pattern, recursive=True))
        if found:
            return found[-1]
    return None


GODOT = find_godot()
_FEED_BEFORE = os.environ.get(FEED_ENV)


def setUpModule() -> None:
    # Servers these tests start (and those the Godot launcher starts) never ask
    # GitHub: their update check reads a file that isn't there and finds nothing.
    os.environ[FEED_ENV] = str(REPO / "build-cache" / "no-such-releases-feed.json")


def tearDownModule() -> None:
    if _FEED_BEFORE is None:
        os.environ.pop(FEED_ENV, None)
    else:
        os.environ[FEED_ENV] = _FEED_BEFORE


def run_godot(*args: str, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(
        [GODOT, "--headless", "--path", str(PROJECT), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
    )


def errors_in(output: str) -> list[str]:
    return [line for line in output.splitlines() if "ERROR" in line or "Parse Error" in line]


def tiny_png() -> bytes:
    """A valid 2x2 grey PNG, for portrait tests."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\x00" + b"\x80\x80\x80" * 2 for _ in range(2))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def pid_running(pid: int) -> bool:
    """Whether a process is alive, without signalling it (os.kill would end it on Windows)."""
    if os.name == "nt":
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def start_server_process(save: Path) -> tuple[subprocess.Popen, int]:
    """server.py in its own process on a free port, as the Godot launcher starts it."""
    process = subprocess.Popen(
        [sys.executable, str(REPO / "server.py"), "--port", "0", "--exit-with-stdin", "--save-path", str(save)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
    )
    for line in process.stdout:
        if line.startswith("NEBULA-READY "):
            return process, int(line.split('"port": ', 1)[1].split(",", 1)[0])
    raise AssertionError("server.py never got ready")


def stop_server_process(process: subprocess.Popen) -> int:
    process.stdin.close()
    code = process.wait(timeout=10)
    process.stdout.close()
    return code


def personal_save_stamp():
    return PERSONAL_SAVE.stat().st_mtime_ns if PERSONAL_SAVE.exists() else None


def played(*commands: str):
    state = new_game_state()
    for command in commands:
        process_action(command, state)
    return state


@unittest.skipIf(GODOT is None, "Godot console build not found; set NEBULA_GODOT to run")
class GodotScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        # Registers the scripts' class names and imports the art into the
        # (git-ignored) .godot cache.
        result = run_godot("--import", timeout=300)
        cls.import_output = result.stdout + result.stderr

    def scenario(self, name: str, state=None, resumed: bool = False, launch: bool = False,
                 saved: bool = False, updates: UpdateCheck | None = None, settings: str | None = None,
                 **options: str) -> GameBridge:
        """Run one smoke.gd scenario against a real server; return its bridge.

        launch: let the launcher start a server (on an unused temporary save) if
        it found none; otherwise starting one is off. saved: write the state to
        the temporary save first, so there is a game to continue. updates: the
        server's update check. settings: the screen's settings file to start
        with (the screen always uses a temporary one, never the player's). The
        files left in the save folder are kept in self.save_files.
        """
        with tempfile.TemporaryDirectory() as temp_dir:
            state = state or new_game_state()
            if saved:
                save_game(state, Path(temp_dir) / "game_state.json")
            bridge = GameBridge(state, Path(temp_dir) / "game_state.json", resumed=resumed or saved,
                                updates=updates)
            server = BridgeServer("127.0.0.1", 0, bridge)
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            thread.start()
            unused = Path(temp_dir) / "unused" / "game_state.json"
            args = [f"--port={server.server_address[1]}", f"--scenario={name}"]
            args += [f"--save-path={unused}", f"--python={sys.executable}"] if launch else ["--no-launch"]
            options.setdefault("notebook-file", (Path(temp_dir) / "notebook.cfg").as_posix())
            settings_file = Path(temp_dir) / "settings.cfg"
            if settings is not None:
                settings_file.write_text(settings, encoding="utf-8")
            options.setdefault("settings-file", settings_file.as_posix())
            args += [f"--{key}={value}" for key, value in options.items()]
            try:
                result = run_godot("--script", "res://tests/smoke.gd", "--", *args)
            finally:
                server.shutdown()
                server.server_close()
            self.assertFalse(unused.parent.exists(), "the launcher started a server")
            self.save_files = sorted(p.name for p in Path(temp_dir).iterdir()
                                     if p.is_file() and p.name.startswith("game_state"))
        output = result.stdout + result.stderr
        self.assertIn("SMOKE OK", output, output)
        self.assertEqual(result.returncode, 0, output)
        self.assertEqual(errors_in(output), [], output)
        return bridge

    def test_a_newer_release_shows_on_the_title_with_its_download_page(self) -> None:
        url = "https://github.com/NIS-123-IAM/NEBULA/releases/tag/v9.0.0"
        check = UpdateCheck(lambda: [{"tag_name": "v9.0.0", "html_url": url}])
        self.scenario("updates", updates=check, version="9.0.0", url=url)
        self.assertEqual(check.status()["version"], "9.0.0")

    def test_the_language_can_be_switched_on_the_title_and_in_the_pause_menu(self) -> None:
        with patch.dict(CATALOG, {OBJECTIVE: "Dr. Voss ko dhoondhiye."}):
            bridge = self.scenario("language", english=OBJECTIVE, hinglish="Dr. Voss ko dhoondhiye.", opening=OPENING)
        self.assertEqual(bridge.state.action_history, [])

    def test_with_the_update_check_off_nothing_is_asked(self) -> None:
        asked = []
        check = UpdateCheck(lambda: asked.append(1) or [{"tag_name": "v9.0.0"}])
        self.scenario("updates", updates=check, settings="[updates]\ncheck=false\n", off="true")
        self.assertEqual(asked, [])
        self.assertEqual(check.status()["state"], "off")

    def test_project_imports_and_loads_without_errors(self) -> None:
        self.assertEqual(errors_in(self.import_output), [], self.import_output)
        result = run_godot("--quit-after", "30")
        self.assertEqual(errors_in(result.stdout + result.stderr), [], result.stdout + result.stderr)

    def test_player_spawns_where_python_says(self) -> None:
        self.scenario("load")
        self.scenario("load", played("go to clinic", "go to observatory"))

    def test_walking_into_the_next_place_sends_a_move(self) -> None:
        bridge = self.scenario("walk", **{"from": "20,18", "to": "clinic", "to_name": "North Clinic"})
        record = bridge.state.action_history[-1]
        self.assertEqual((record.kind, record.target, record.accepted), ("move", "clinic", True))
        self.assertEqual(record.raw_text, "[walk] go to North Clinic")
        self.assertEqual(bridge.state.player_location, "clinic")

    def test_a_refused_move_keeps_the_player_in_place(self) -> None:
        # After the win every move is refused by the engine.
        bridge = self.scenario("refused", played(*PATH_B), **{"from": "68,-3", "reply": "Case solved"})
        moves = [r for r in bridge.state.action_history if r.raw_text.startswith("[walk] ")]
        self.assertEqual(len(moves), 1)
        self.assertFalse(moves[0].accepted)
        self.assertEqual(moves[0].response, CASE_SOLVED_REPLY)
        self.assertEqual(bridge.state.player_location, GOAL)

    def test_debris_blocks_the_ridge_until_it_opens(self) -> None:
        state = played("go to clinic", "go to observatory")
        before = len(state.action_history)
        bridge = self.scenario("ridge", state, **{"from": "68,8", "blocked_at": "68,5"})
        self.assertEqual(len(bridge.state.action_history), before)

    def test_showing_evidence_clears_the_debris(self) -> None:
        mara = next(cid for cid, c in CHARACTERS.items() if c["location"] == "town_square")
        bridge = self.scenario(
            "unlock", played(*SIGNAL_AT_SQUARE),
            person=mara, show="Observatory signal", hidden_id=GOAL, hidden_name=LOCATIONS[GOAL]["name"],
        )
        self.assertEqual(unlock_path(bridge.state, GOAL), "B")
        self.assertEqual(bridge.state.action_history[-1].kind, "inform")

    def test_talking_opens_the_dialogue_and_typed_lines_get_replies(self) -> None:
        mara = next(cid for cid, c in CHARACTERS.items() if c["location"] == "town_square")
        bridge = self.scenario("dialogue", person=mara)
        records = bridge.state.action_history
        self.assertEqual([r.kind for r in records], ["talk", "talk"])
        self.assertEqual(records[-1].raw_text, "Have you seen Dr. Voss?")

    def test_new_game_from_the_menu(self) -> None:
        start = new_game_state().player_location
        with tempfile.TemporaryDirectory() as temp_dir:
            save = Path(temp_dir) / "game_state.json"
            state = played("go to clinic", "go to observatory")
            bridge = GameBridge(state, save)
            save_game(state, save)
            server = BridgeServer("127.0.0.1", 0, bridge)
            threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
            try:
                result = run_godot("--script", "res://tests/smoke.gd", "--",
                                   f"--port={server.server_address[1]}", "--scenario=newgame", f"--start={start}",
                                   "--no-launch")
            finally:
                server.shutdown()
                server.server_close()
            backups = [p.name for p in Path(temp_dir).iterdir() if p.name.startswith("game_state_")]
        output = result.stdout + result.stderr
        self.assertIn("SMOKE OK", output, output)
        self.assertEqual(len(backups), 1)
        self.assertEqual(bridge.state.player_location, start)

    def test_storm_night_scene_has_lights_rain_and_fog(self) -> None:
        mara = next(cid for cid, c in CHARACTERS.items() if c["location"] == "town_square")
        self.scenario("atmosphere", person=mara)

    def test_dialogue_shows_a_portrait_with_neutral_fallback(self) -> None:
        mara = next(cid for cid, c in CHARACTERS.items() if c["location"] == "town_square")
        other = next(cid for cid in CHARACTERS if cid != mara)
        with tempfile.TemporaryDirectory() as portraits:
            for expression in ("neutral", "nervous"):
                (Path(portraits) / f"{mara}_{expression}.png").write_bytes(tiny_png())
            bridge = self.scenario("portraits", person=mara, without=other, portraits=Path(portraits).as_posix())
        self.assertEqual([r.kind for r in bridge.state.action_history], ["talk"])

    def test_a_fidgeting_person_glances_at_their_place(self) -> None:
        state = played("go to clinic")
        here = [cid for cid, c in CHARACTERS.items() if c["location"] == "clinic"]
        self.scenario("glance", state, person=here[0])

    def test_spot_labels_fade_with_distance_and_show_done(self) -> None:
        mara = next(cid for cid, c in CHARACTERS.items() if c["location"] == "town_square")
        start = LOCATIONS[START]
        bridge = self.scenario(
            "labels", person=mara, spot=start["clue_id"], spot_name=start["clue_spot"],
            hidden_id=GOAL, hidden_name=LOCATIONS[GOAL]["name"],
        )
        record = bridge.state.action_history[-1]
        self.assertEqual(record.kind, "investigate")
        self.assertTrue(record.raw_text.startswith("[interact] "), record.raw_text)
        known = [item.label for item in bridge.state.knowledge_items if bridge.state.player_knows(item.knowledge_id)]
        self.assertIn(start["clue_id"], known)

    def test_opening_panel_blocks_movement_and_reopens(self) -> None:
        story = f"{OBJECTIVE}\n{OPENING}"
        self.scenario("story", expect=OPENING, button="Begin", story=OBJECTIVE)
        resume = f"You resume your search in {LOCATIONS[START]['name']}."
        self.scenario("story", resumed=True, expect=resume, button="Close", story=OPENING)
        self.assertIn(OPENING, story)

    # Part G3-B: the title screen.

    def test_title_without_a_save_offers_only_a_new_game(self) -> None:
        # U1 Part A: the title also shows the version Python reports.
        self.scenario("title", title=GAME_TITLE, version=VERSION, **{"continue": "false", "choose": "New Game"},
                      expect=OPENING, button="Begin")

    def test_title_buttons_answer_a_tap(self) -> None:
        self.scenario("title", title=GAME_TITLE, **{"continue": "false", "choose": "New Game"},
                      expect=OPENING, button="Begin", touch="true")

    def test_title_continue_resumes_the_saved_game(self) -> None:
        state = played("go to clinic")
        resume = f"You resume your search in {LOCATIONS['clinic']['name']}."
        bridge = self.scenario("title", state, saved=True, title=GAME_TITLE,
                               **{"continue": "true", "choose": "Continue"}, expect=resume, button="Close")
        self.assertEqual(bridge.state.player_location, "clinic")
        self.assertEqual(self.save_files, ["game_state.json"])

    def test_title_new_game_asks_first_and_keeps_a_backup(self) -> None:
        bridge = self.scenario("title", played("go to clinic"), saved=True, title=GAME_TITLE,
                               **{"continue": "true", "choose": "New Game"}, question=NEW_GAME_QUESTION,
                               expect=OPENING, button="Begin")
        self.assertEqual(bridge.state.player_location, START)
        self.assertEqual(len([n for n in self.save_files if n.startswith("game_state_")]), 1, self.save_files)

    # Part G3-C: the ending screen.

    def test_winning_shows_the_ending_screen_and_play_again_starts_fresh(self) -> None:
        state = played(*PATH_B[:-1])
        with tempfile.TemporaryDirectory() as portraits:
            (Path(portraits) / "voss_neutral.png").write_bytes(tiny_png())
            bridge = self.scenario(
                "ending", state, saved=True, **{"from": "68,8"}, title=ENDING_SCREEN["title"],
                path_line=ENDING_SCREEN["path_b"], team=TEAM, author=SOUNDS[0]["author"],
                built_with=BUILT_WITH, portraits=Path(portraits).as_posix(), voss="voss_neutral.png",
            )
        self.assertEqual(bridge.state.player_location, START)
        self.assertFalse(bridge.state.action_history)
        backups = [name for name in self.save_files if name.startswith("game_state_")]
        self.assertEqual(len(backups), 1, self.save_files)

    def test_the_ending_shows_no_portrait_without_the_file(self) -> None:
        with tempfile.TemporaryDirectory() as portraits:
            self.scenario(
                "ending", played(*PATH_B[:-1]), saved=True, **{"from": "68,8"}, title=ENDING_SCREEN["title"],
                path_line=ENDING_SCREEN["path_b"], team=TEAM, author=SOUNDS[0]["author"],
                built_with=BUILT_WITH, portraits=Path(portraits).as_posix(), voss="none",
            )

    # Part G2-D: expressions.

    def test_dialogue_portrait_follows_the_servers_expression(self) -> None:
        # Holding Orin's evidence makes him uneasy; showing him the key ring makes
        # him confess (ashamed), and with no ashamed file the neutral one is used.
        state = played(*PATH_A[:-2])
        with tempfile.TemporaryDirectory() as portraits:
            for expression in ("neutral", "uneasy"):
                (Path(portraits) / f"orin_bell_{expression}.png").write_bytes(tiny_png())
            bridge = self.scenario(
                "expressions", state, person="orin_bell", show="Belled key ring",
                first="orin_bell_uneasy.png", after="orin_bell_neutral.png", portraits=Path(portraits).as_posix(),
            )
        self.assertTrue(beat_happened(bridge.state, "orin_confession"))
        self.assertEqual(expression_for(bridge.state, "orin_bell"), "ashamed")

    def opening_portrait(self, state, person: str, expected: str) -> None:
        with tempfile.TemporaryDirectory() as portraits:
            for expression in ("neutral", expected):
                (Path(portraits) / f"{person}_{expression}.png").write_bytes(tiny_png())
            self.scenario("opening", state, person=person, opening=f"{person}_{expected}.png",
                          portraits=Path(portraits).as_posix())

    def test_sami_opens_nervous_without_a_neutral_flash(self) -> None:
        self.opening_portrait(played("go to clinic"), "sami_reed", "nervous")

    def test_orin_opens_uneasy_once_two_of_his_evidence_are_held(self) -> None:
        state = played("go to clinic", "go to observatory", "investigate", "look around")
        self.assertEqual(expression_for(state, "orin_bell"), "uneasy")
        self.opening_portrait(state, "orin_bell", "uneasy")

    def test_real_portraits_cover_every_expression(self) -> None:
        folder = PROJECT / "assets" / "portraits"
        for character_id, portrait in PORTRAITS.items():
            for expression in {portrait["default"], *(rule["expression"] for rule in portrait["rules"])}:
                self.assertTrue((folder / f"{character_id}_{expression}.png").is_file(), (character_id, expression))
        self.assertTrue((folder / f"{MISSING_PERSON_PORTRAIT['id']}_{MISSING_PERSON_PORTRAIT['expression']}.png").is_file())

    # Part G3-D: the notebook.

    def test_notebook_shows_sections_and_marks_new_entries(self) -> None:
        state = played("go to clinic", "investigate", "go to square", "talk to mara")
        mara = next(cid for cid, c in CHARACTERS.items() if c["location"] == "town_square")
        square = LOCATIONS[START]
        with tempfile.TemporaryDirectory() as notes:
            seen_file = Path(notes) / "notebook.cfg"
            bridge = self.scenario(
                "notebook", state, clue="Clinic log", statement=f"{CHARACTERS[mara]['name']}'s statement",
                source=CHARACTERS[mara]["name"], hidden_name=LOCATIONS[GOAL]["name"], objective=OBJECTIVE,
                spot=square["clue_id"], spot_name="Square notice", **{"notebook-file": seen_file.as_posix()},
            )
            self.assertTrue(seen_file.exists())
        self.assertEqual(bridge.state.action_history[-1].kind, "investigate")

    # The Show list and the HUD buttons, pressed with real clicks and taps.

    def show_by(self, via: str) -> None:
        state = played("go to clinic", "investigate", "go to square")
        clue = next(e for e in GameBridge(state, Path("unused.json")).view()["notebook"] if e["kind"] == "clue")
        person = next(cid for cid, c in CHARACTERS.items() if c["location"] == START)
        bridge = self.scenario("showinput", state, person=person, item_name=clue["name"], via=via)
        # The /show request reached Python and was played as an action.
        shows = [r for r in bridge.state.action_history if r.raw_text.startswith("[click] show ")]
        self.assertEqual(len(shows), 1, [r.raw_text for r in bridge.state.action_history])
        self.assertTrue(shows[0].accepted)
        self.assertIn(CHARACTERS[person]["name"], shows[0].raw_text)

    def test_show_works_with_the_mouse(self) -> None:
        self.show_by("click")

    def test_show_works_with_a_finger(self) -> None:
        self.show_by("tap")

    def hud_buttons_by(self, via: str) -> None:
        person = next(cid for cid, c in CHARACTERS.items() if c["location"] == START)
        bridge = self.scenario("hudbuttons", person=person, via=via)
        kinds = [r.kind for r in bridge.state.action_history]
        self.assertIn("talk", kinds)

    def test_hud_buttons_work_with_the_mouse(self) -> None:
        self.hud_buttons_by("click")

    def test_hud_buttons_work_with_a_finger(self) -> None:
        self.hud_buttons_by("tap")

    # Part G3-A: the launcher.

    def launch(self, scenario: str, save: Path, *args: str) -> str:
        result = run_godot("--script", "res://tests/smoke.gd", "--", f"--port={free_port()}",
                           f"--scenario={scenario}", f"--save-path={save}", *args)
        output = result.stdout + result.stderr
        self.assertIn("SMOKE OK", output, output)
        self.assertEqual(result.returncode, 0, output)
        self.assertEqual(errors_in(output), [], output)
        return output

    def test_launcher_starts_its_own_server_and_stops_only_that_one(self) -> None:
        before = personal_save_stamp()
        with tempfile.TemporaryDirectory() as temp_dir:
            save = Path(temp_dir) / "game" / "game_state.json"
            other, _ = start_server_process(Path(temp_dir) / "other" / "game_state.json")
            try:
                output = self.launch("launcher", save, f"--python={sys.executable}", "--ai_text=Local AI")
                pid = int(output.split("SERVER PID=", 1)[1].split()[0])
                self.assertFalse(pid_running(pid))
                self.assertIsNone(other.poll(), "the other server was stopped")
                self.assertNotEqual(pid, other.pid)
            finally:
                self.assertEqual(stop_server_process(other), 0)
            with SaveLock(save) as lock:
                self.assertTrue(lock.held)
        self.assertEqual(personal_save_stamp(), before)

    def test_launcher_uses_a_server_that_is_already_running(self) -> None:
        self.scenario("reuse", launch=True)

    def test_a_missing_python_gives_a_friendly_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            save = Path(temp_dir) / "game_state.json"
            self.launch("launchfail", save, "--python=C:/nope/python.exe", "--expect=Python wasn't found")
            self.assertFalse(save.exists())

    def test_a_locked_save_says_the_other_game_is_running(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            save = Path(temp_dir) / "game_state.json"
            with SaveLock(save):
                self.launch("launchfail", save, f"--python={sys.executable}", f"--expect={ALREADY_RUNNING}")
            self.assertFalse(save.exists())

    # Part B1-A: an exported build's own folders.

    def build_paths(self, build: Path, *args: str) -> dict:
        result = run_godot("--script", "res://tests/smoke.gd", "--", f"--port={free_port()}",
                           "--scenario=buildpaths", "--no-launch", f"--build-dir={build.as_posix()}", *args)
        output = result.stdout + result.stderr
        self.assertIn("SMOKE OK", output, output)
        self.assertEqual(errors_in(output), [], output)
        return {line.split("=", 1)[0]: line.split("=", 1)[1].strip()
                for line in output.splitlines() if line.startswith(("BUILD ", "USER DIR=", "PYTHON SETTING="))}

    def test_a_build_uses_its_own_python_and_game_folder_first(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            build = Path(temp_dir) / "NEBULA"
            python = build / "runtime" / "python" / "python.exe"
            server = build / "app" / "server.py"
            for path in (python, server):
                path.parent.mkdir(parents=True)
                path.write_text("")
            found = self.build_paths(build, f"--python={sys.executable}", f"--project={REPO}")
            self.assertEqual(Path(found["BUILD PYTHON"]), python)
            self.assertEqual(Path(found["BUILD PROJECT"]), server.parent)
            self.assertEqual(found["PYTHON SETTING"], "false", "a build shows the Python path setting")

    def test_a_build_without_its_own_python_falls_back_to_the_setting(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            found = self.build_paths(Path(temp_dir), f"--python={sys.executable}")
            self.assertEqual(Path(found["BUILD PYTHON"]), Path(sys.executable))

    def test_a_build_keeps_its_save_in_the_per_user_folder(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            found = self.build_paths(Path(temp_dir))
        user_dir = Path(found["USER DIR"])
        self.assertEqual(user_dir.name, "NEBULA")
        self.assertNotIn("app_userdata", user_dir.parts)
        self.assertEqual(Path(found["BUILD SAVE"]), user_dir / "saves" / "game_state.json")
        self.assertNotIn(Path(temp_dir), Path(found["BUILD SAVE"]).parents)
        self.assertNotIn(REPO, Path(found["BUILD SAVE"]).parents)

    # Part B1-C: a build waits for its required AI.

    FAKE_BUILD_SERVER = """
import json, pathlib, sys, time
sys.stdout.reconfigure(encoding="utf-8")
pathlib.Path(__file__).with_name("args.json").write_text(json.dumps(
    {"argv": sys.argv[1:], "no_bytecode": sys.flags.dont_write_bytecode}))
def line(tag, **fields):
    print(tag, json.dumps(fields), flush=True)
line("NEBULA-PROGRESS", status="Starting the local AI…", completed=0, total=0)
line("NEBULA-PROGRESS", status="Downloading the AI model (first launch only)…",
     completed=500000000, total=2000000000)
time.sleep(3)
line("NEBULA-ERROR", kind=%r, message=%r)
"""

    def ai_wait(self, kind: str, message: str, expect: str) -> list:
        with tempfile.TemporaryDirectory() as temp_dir:
            build = Path(temp_dir) / "NEBULA"
            server_file = build / "app" / "server.py"
            server_file.parent.mkdir(parents=True)
            server_file.write_text(self.FAKE_BUILD_SERVER % (kind, message), encoding="utf-8")
            save = Path(temp_dir) / "user" / "saves" / "game_state.json"
            self.launch("aiwait", save, f"--build-dir={build.as_posix()}", f"--python={sys.executable}",
                        f"--expect={expect}")
            started = json.loads((server_file.parent / "args.json").read_text())
            args = started["argv"]
            self.assertFalse(save.exists())
            self.assertEqual(started["no_bytecode"], 1, "the build's Python may write caches into the build")
            self.assertEqual(list(build.rglob("__pycache__")), [])
        self.assertIn("--require-ai", args)
        self.assertEqual(Path(args[args.index("--ollama") + 1]), build / "runtime" / "ollama" / "ollama.exe")
        self.assertEqual(Path(args[args.index("--save-path") + 1]), save)
        return args

    def test_a_build_shows_the_model_download_then_a_failed_download(self) -> None:
        self.ai_wait("ai_download", "The AI model (llama3.2:3b) could not be downloaded: offline",
                     "The AI model couldn't be downloaded")

    def test_a_build_explains_when_its_ai_cannot_start(self) -> None:
        self.ai_wait("ai_start", "The local AI (Ollama) did not answer in time.", "The AI couldn't start")

    def test_a_build_explains_when_the_pc_lacks_ram_or_disk(self) -> None:
        self.ai_wait("ai_resources", "This model requires at least 8 GB RAM; detected 4 GB.",
                     "This PC doesn't meet the AI's needs")

    def test_a_build_missing_its_files_says_to_unzip_again(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            save = Path(temp_dir) / "game_state.json"
            self.launch("launchfail", save, f"--build-dir={Path(temp_dir).as_posix()}",
                        "--expect=Some of NEBULA's files are missing")

    def test_screen_explains_when_the_server_is_not_running(self) -> None:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            free_port = probe.getsockname()[1]
        result = run_godot("--script", "res://tests/smoke.gd", "--", f"--port={free_port}", "--scenario=offline", "--no-launch")
        output = result.stdout + result.stderr
        self.assertIn("SMOKE OK", output, output)
        self.assertEqual(result.returncode, 0, output)


if __name__ == "__main__":
    unittest.main()

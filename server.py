"""Run the NEBULA bridge server for the Godot game screen.

Python owns all game truth; Godot only draws it and sends what the player does.
Uses the same save file as main.py, and only one of the two may run at a time.

The Godot game can start this server itself. It then reads one status line
from stdout, NEBULA-READY or NEBULA-ERROR followed by JSON, and with
--exit-with-stdin the server stops when Godot closes its stdin (or exits).
"""

import argparse
import json
import sys
import threading
from pathlib import Path

import main
from game.bridge import DEFAULT_HOST, DEFAULT_PORT, BridgeServer, GameBridge, is_bindable_loopback
from game.save_lock import SaveLock, SaveLockError
from game.state import new_game_state
from game.state_store import load_game

READY = "NEBULA-READY"
ERROR = "NEBULA-ERROR"


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Serve NEBULA to the Godot game screen.")
    parser.add_argument("--host", default=DEFAULT_HOST, help="loopback address only (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT,
                        help=f"port (default {DEFAULT_PORT}; 0 picks a free one)")
    parser.add_argument("--save-path", type=Path, default=None,
                        help="the save file (default saves/game_state.json, the same as main.py)")
    parser.add_argument("--exit-with-stdin", action="store_true",
                        help="stop when stdin closes (used when the Godot game starts the server)")
    parser.add_argument("--verbose", action="store_true", help="log every request")
    return parser.parse_args(argv)


def status_line(tag: str, **fields) -> None:
    """One machine-readable line for the Godot launcher."""
    print(f"{tag} {json.dumps(fields, ensure_ascii=False)}", flush=True)


def fail(kind: str, message: str) -> None:
    print(message, flush=True)
    status_line(ERROR, kind=kind, message=message)
    raise SystemExit(1)


def stop_when_stdin_closes(server: BridgeServer, stdin=None) -> threading.Thread:
    """Shut the server down once stdin reaches its end (the parent closed it or exited)."""
    stream = stdin if stdin is not None else sys.stdin.buffer

    def watch() -> None:
        try:
            while stream.read(1024):
                pass
        except (OSError, ValueError):
            pass
        server.shutdown()

    thread = threading.Thread(target=watch, name="stdin-watch", daemon=True)
    thread.start()
    return thread


def run(argv=None) -> None:
    args = parse_args(argv)
    if args.exit_with_stdin:
        # Started by the Godot game: it reads these pipes as UTF-8, a line at a time.
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    if not is_bindable_loopback(args.host):
        # Checked before the save is locked or read.
        fail("host", f"The NEBULA server only listens on loopback (127.0.0.1), not {args.host!r}.")
    save_path = args.save_path if args.save_path is not None else main.SAVE_PATH
    try:
        lock = SaveLock(save_path).acquire()
    except SaveLockError as exc:
        fail("save_locked", str(exc))
    try:
        resumed = save_path.exists()
        if resumed:
            try:
                state = load_game(save_path)
                print("Loaded your saved game.")
            except (OSError, ValueError, KeyError, TypeError) as exc:
                # Never start over on top of an unreadable save: that would overwrite it.
                fail("save_unreadable", (
                    f"Your save could not be loaded: {exc}\n"
                    f"It has not been changed: {save_path}\n"
                    "Move or repair that file, then start NEBULA again."
                ))
        else:
            state = new_game_state()

        bridge = GameBridge(state, save_path, resumed=resumed)
        try:
            server = BridgeServer(args.host, args.port, bridge, verbose=args.verbose)
        except ValueError as exc:
            fail("host", str(exc))
        except OSError as exc:
            fail("port", f"Could not listen on port {args.port} ({exc}). Try: python server.py --port <another port>")

        try:
            bridge.set_ai(main.setup_ai())
            host, port = server.server_address[:2]
            print(f"NEBULA server running at http://{host}:{port}")
            if args.exit_with_stdin:
                stop_when_stdin_closes(server)
            else:
                print("Open godot/project.godot in Godot and press Play. Press Ctrl+C here to stop.")
            status_line(READY, port=port, ai=bridge.session.ai_manager is not None)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                print("\nServer stopped. Your game was saved after every action.")
        finally:
            server.server_close()
    finally:
        lock.release()


if __name__ == "__main__":
    run()

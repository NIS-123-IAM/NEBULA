"""Run the NEBULA bridge server for the Godot game screen.

Python owns all game truth; Godot only draws it and sends what the player does.
Uses the same save file as main.py, and only one of the two may run at a time.
"""

import argparse

import main
from game.bridge import DEFAULT_HOST, DEFAULT_PORT, BridgeServer, GameBridge, is_bindable_loopback
from game.save_lock import SaveLock, SaveLockError
from game.state import new_game_state
from game.state_store import load_game


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Serve NEBULA to the Godot game screen.")
    parser.add_argument("--host", default=DEFAULT_HOST, help="loopback address only (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"port (default {DEFAULT_PORT})")
    parser.add_argument("--verbose", action="store_true", help="log every request")
    return parser.parse_args(argv)


def run(argv=None) -> None:
    args = parse_args(argv)
    if not is_bindable_loopback(args.host):
        # Checked before the save is locked or read.
        print(f"The NEBULA server only listens on loopback (127.0.0.1), not {args.host!r}.")
        raise SystemExit(1)
    save_path = main.SAVE_PATH
    try:
        lock = SaveLock(save_path).acquire()
    except SaveLockError as exc:
        print(exc)
        raise SystemExit(1)
    try:
        resumed = save_path.exists()
        if resumed:
            try:
                state = load_game(save_path)
                print("Loaded your saved game.")
            except (OSError, ValueError, KeyError, TypeError) as exc:
                # Never start over on top of an unreadable save: that would overwrite it.
                print(f"Your save could not be loaded: {exc}")
                print(f"It has not been changed: {save_path}")
                print("Move or repair that file, then start NEBULA again.")
                raise SystemExit(1)
        else:
            state = new_game_state()

        bridge = GameBridge(state, save_path, resumed=resumed)
        try:
            server = BridgeServer(args.host, args.port, bridge, verbose=args.verbose)
        except ValueError as exc:
            print(exc)
            raise SystemExit(1)
        except OSError as exc:
            print(f"Could not listen on port {args.port} ({exc}). Try: python server.py --port <another port>")
            raise SystemExit(1)

        bridge.set_ai(main.setup_ai())
        host, port = server.server_address[:2]
        print(f"NEBULA server running at http://{host}:{port}")
        print("Open godot/project.godot in Godot and press Play. Press Ctrl+C here to stop.")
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

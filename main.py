"""Terminal entry point for the NEBULA prototype."""

from pathlib import Path

from game.content import CHARACTERS, LOCATIONS, OBJECTIVE, OPENING
from game.engine import process_action
from game.state import new_game_state
from game.state_store import load_game, save_game

SAVE_PATH = Path(__file__).parent / "saves" / "game_state.json"


def show_help() -> None:
    print("Try natural language actions such as 'look around', 'go to the clinic',")
    print("'talk to Mara', or 'investigate'. Type 'help' or 'quit'.")


def main() -> None:
    if SAVE_PATH.exists():
        try:
            state = load_game(SAVE_PATH)
            print("Loaded your saved game.")
        except (ValueError, KeyError, TypeError):
            state = new_game_state()
            print("The save could not be read; starting a new game.")
    else:
        state = new_game_state()

    print("\nNEBULA: Lumen\n")
    print(OBJECTIVE)
    print(OPENING)
    print("Locations:", ", ".join(location["name"] for location in LOCATIONS.values()))
    print("Characters:", ", ".join(person["name"] for person in CHARACTERS.values()))
    show_help()

    while True:
        try:
            raw_text = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            raw_text = "quit"
        if raw_text.lower() in ("quit", "exit"):
            save_game(state, SAVE_PATH)
            print("Game saved. See you in Lumen.")
            return
        if raw_text.lower() == "help":
            show_help()
            continue

        record = process_action(raw_text, state)
        print(record.response)
        save_game(state, SAVE_PATH)


if __name__ == "__main__":
    main()

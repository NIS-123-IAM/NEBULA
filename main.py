"""Terminal entry point for the NEBULA prototype."""

from pathlib import Path

from game.ai.manager import AIManager
from game.ai.model_manager import ModelConfig, ModelManagementError, OllamaModelManager
from game.ai.ollama_provider import OllamaProvider
from game.content import CHARACTERS, LOCATIONS, OBJECTIVE, OPENING
from game.engine import process_action
from game.state import new_game_state
from game.state_store import load_game, save_game

SAVE_PATH = Path(__file__).parent / "saves" / "game_state.json"
AI_CONFIG_PATH = Path(__file__).parent / "config" / "ai.json"


def show_help() -> None:
    print("Try natural language actions such as 'look around', 'go to the clinic',")
    print("'talk to Mara', or 'investigate'. Type 'help' or 'quit'.")
    print("If asked to clarify an action, answer with the missing place or person, or type 'cancel'.")


def _show_model_progress(event: dict) -> None:
    status = event.get("status", "Preparing local model")
    total = event.get("total")
    completed = event.get("completed")
    if total:
        percentage = int(100 * completed / total) if completed is not None else 0
        print(f"\rLocal model: {status} ({percentage}%)", end="", flush=True)
    else:
        print(f"Local model: {status}")


def setup_ai() -> AIManager | None:
    """Use the configured existing Ollama installation; never install the runtime."""
    try:
        config = ModelConfig.load(AI_CONFIG_PATH)
        model_manager = OllamaModelManager(config)
        installed = model_manager.ensure_model(progress=_show_model_progress)
        print(f"\nLocal AI ready ({installed.name}, {installed.digest}).")
        return AIManager(OllamaProvider(config.model, base_url=config.base_url))
    except KeyboardInterrupt:
        print("\nLocal model setup interrupted; it can resume next launch. Using deterministic commands.")
        return None
    except Exception as exc:
        print(f"Local AI unavailable ({exc}). Continuing with deterministic commands.")
        return None


def main() -> None:
    resumed = SAVE_PATH.exists()
    if resumed:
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
    if resumed:
        print(f"You resume your search in {LOCATIONS[state.player_location]['name']}.")
    else:
        print(OPENING)
    print("Locations:", ", ".join(location["name"] for location in LOCATIONS.values()))
    print("Characters:", ", ".join(person["name"] for person in CHARACTERS.values()))
    show_help()
    ai_manager = setup_ai()
    pending_action: str | None = None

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

        if pending_action is not None and raw_text.lower() in ("cancel", "never mind"):
            print("Clarification cancelled; no world state was changed.")
            pending_action = None
            continue

        if pending_action is not None:
            record = process_action(pending_action, state, ai_manager, clarification=raw_text)
        else:
            record = process_action(raw_text, state, ai_manager)
        print(record.response)
        save_game(state, SAVE_PATH)
        if record.kind == "clarification":
            if pending_action is None:
                pending_action = raw_text
            else:
                pending_action = f"{pending_action} [clarification: {raw_text}]"
        else:
            pending_action = None


if __name__ == "__main__":
    main()

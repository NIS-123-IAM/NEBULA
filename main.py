"""Terminal entry point for the NEBULA prototype."""

from pathlib import Path

from game.ai.manager import AIManager
from game.ai.model_manager import ModelConfig, ModelManagementError, OllamaModelManager
from game.ai.ollama_provider import OllamaProvider
from game.content import CHARACTERS, LOCATIONS, OBJECTIVE, OPENING
from game.session import HELP_TEXT, InputSession
from game.state import new_game_state
from game.story import open_locations
from game.state_store import backup_save, load_game, save_game

SAVE_PATH = Path(__file__).parent / "saves" / "game_state.json"
AI_CONFIG_PATH = Path(__file__).parent / "config" / "ai.json"


def show_help() -> None:
    print(HELP_TEXT)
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
        return AIManager(
            OllamaProvider(config.model, base_url=config.base_url),
            # A character's line can take a moment; the next print overwrites this.
            on_reply_start=lambda: print("…", end="\r", flush=True),
        )
    except KeyboardInterrupt:
        print("\nLocal model setup interrupted; it can resume next launch. Using deterministic commands.")
        return None
    except Exception as exc:
        print(f"Local AI unavailable ({exc}). Continuing with deterministic commands.")
        return None


def locations_line(state) -> str:
    """The startup list of places: open ones only, so a locked place stays unnamed."""
    return "Locations: " + ", ".join(LOCATIONS[place]["name"] for place in open_locations(state))


def start_new_game(save_path: Path):
    """Keep the current save as a dated backup (never deleted or overwritten), then start fresh."""
    backup = backup_save(save_path)
    state = new_game_state()
    save_game(state, save_path)
    return state, backup


def show_start(state, resumed: bool) -> None:
    print("\nNEBULA: Lumen\n")
    print(OBJECTIVE)
    if resumed:
        print(f"You resume your search in {LOCATIONS[state.player_location]['name']}.")
    else:
        print(OPENING)
    print(locations_line(state))
    print("Characters:", ", ".join(person["name"] for person in CHARACTERS.values()))
    show_help()


def main() -> None:
    resumed = SAVE_PATH.exists()
    if resumed:
        try:
            state = load_game(SAVE_PATH)
            print("Loaded your saved game.")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            # Never start over on top of an unreadable save: that would overwrite it.
            print(f"Your save could not be loaded: {exc}")
            print(f"It has not been changed: {SAVE_PATH}")
            print("Move or repair that file, then start NEBULA again.")
            raise SystemExit(1)
    else:
        state = new_game_state()

    show_start(state, resumed)
    ai_manager = setup_ai()
    session = InputSession(state, ai_manager)

    while True:
        try:
            raw_text = input("\n> ")
        except (EOFError, KeyboardInterrupt):
            raw_text = "quit"
        output = session.handle(raw_text)
        if output.new_game:
            state, backup = start_new_game(SAVE_PATH)
            if backup is not None:
                print(f"Your previous game is kept as {backup.name}.")
            session = InputSession(state, ai_manager)
            show_start(state, resumed=False)
            continue
        if output.quit:
            save_game(state, SAVE_PATH)
            print("Game saved. See you in Lumen.")
            return
        if output.text is not None:
            print(output.text)
        if output.save:
            save_game(state, SAVE_PATH)


if __name__ == "__main__":
    main()

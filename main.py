"""Terminal entry point for the NEBULA prototype."""

from pathlib import Path

from game.ai.manager import AIManager
from game.ai.model_manager import ModelConfig, ModelManagementError, OllamaModelManager
from game.ai.ollama_provider import OllamaProvider
from game.frontend import help_text, locations_line, start_new_game, start_text
from game.save_lock import SaveLock, SaveLockError
from game.session import InputSession
from game.state import new_game_state
from game.state_store import load_game, save_game

SAVE_PATH = Path(__file__).parent / "saves" / "game_state.json"
AI_CONFIG_PATH = Path(__file__).parent / "config" / "ai.json"


def show_help() -> None:
    print(help_text())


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


def show_start(state, resumed: bool) -> None:
    print(start_text(state, resumed))


def main() -> None:
    # One game process per save: the terminal and the bridge server can't both write it.
    try:
        lock = SaveLock(SAVE_PATH).acquire()
    except SaveLockError as exc:
        print(exc)
        raise SystemExit(1)
    try:
        _play()
    finally:
        lock.release()


def _play() -> None:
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

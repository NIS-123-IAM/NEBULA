"""Text and save steps shared by every front end: the terminal and the bridge server."""

from pathlib import Path

from game.content import CHARACTERS, GAME_TITLE, LOCATIONS, OBJECTIVE, OPENING
from game.models import GameState
from game.session import HELP_TEXT
from game.state import new_game_state
from game.state_store import backup_save, save_game
from game.story import open_locations

CLARIFY_HELP = "If asked to clarify an action, answer with the missing place or person, or type 'cancel'."


def help_text() -> str:
    return f"{HELP_TEXT}\n{CLARIFY_HELP}"


def locations_line(state: GameState) -> str:
    """The startup list of places: open ones only, so a locked place stays unnamed."""
    return "Locations: " + ", ".join(LOCATIONS[place]["name"] for place in open_locations(state))


def story_text() -> str:
    """The objective and the opening story, for a screen to show or reshow."""
    return f"{OBJECTIVE}\n{OPENING}"


def opening_text(state: GameState, resumed: bool) -> str:
    """The objective and the opening (or where the player resumes), without the
    terminal's typed-command help: for screens that are played with controls."""
    if resumed:
        return f"{OBJECTIVE}\nYou resume your search in {LOCATIONS[state.player_location]['name']}."
    return story_text()


def start_text(state: GameState, resumed: bool) -> str:
    """The text shown when a game starts or resumes."""
    lines = ["", GAME_TITLE, "", OBJECTIVE]
    if resumed:
        lines.append(f"You resume your search in {LOCATIONS[state.player_location]['name']}.")
    else:
        lines.append(OPENING)
    lines.append(locations_line(state))
    lines.append("Characters: " + ", ".join(person["name"] for person in CHARACTERS.values()))
    lines.append(help_text())
    return "\n".join(lines)


def start_new_game(save_path: Path) -> tuple[GameState, Path | None]:
    """Keep the current save as a dated backup (never deleted or overwritten), then start fresh."""
    backup = backup_save(save_path)
    state = new_game_state()
    save_game(state, save_path)
    return state, backup

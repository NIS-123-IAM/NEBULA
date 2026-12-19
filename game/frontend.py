"""Text and save steps shared by every front end: the terminal and the bridge server."""

from pathlib import Path

from game.content import (
    CHARACTERS, ENDING_SCREEN, EVIDENCE, GAME_TITLE, LOCATIONS, MISSING_PERSON_PORTRAIT, OBJECTIVE, OPENING,
)
from game.credits import credits
from game.engine import ending_lines
from game.language import tr
from game.models import GameState
from game.session import HELP_TEXT
from game.state import new_game_state
from game.state_store import backup_save, save_game
from game.story import open_locations, solved_path

CLARIFY_HELP = "If asked to clarify an action, answer with the missing place or person, or type 'cancel'."


def help_text() -> str:
    return f"{tr(HELP_TEXT)}\n{tr(CLARIFY_HELP)}"


def locations_line(state: GameState) -> str:
    """The startup list of places: open ones only, so a locked place stays unnamed."""
    return tr("Locations: ") + ", ".join(LOCATIONS[place]["name"] for place in open_locations(state))


def story_text() -> str:
    """The objective and the opening story, for a screen to show or reshow."""
    return f"{tr(OBJECTIVE)}\n{tr(OPENING)}"


def _resume_line(state: GameState) -> str:
    return tr("You resume your search in {place}.", place=LOCATIONS[state.player_location]["name"])


def opening_text(state: GameState, resumed: bool) -> str:
    """The objective and the opening (or where the player resumes), without the
    terminal's typed-command help: for screens that are played with controls."""
    if resumed:
        return f"{tr(OBJECTIVE)}\n{_resume_line(state)}"
    return story_text()


def start_text(state: GameState, resumed: bool) -> str:
    """The text shown when a game starts or resumes."""
    lines = ["", GAME_TITLE, "", tr(OBJECTIVE)]
    if resumed:
        lines.append(_resume_line(state))
    else:
        lines.append(tr(OPENING))
    lines.append(locations_line(state))
    lines.append(tr("Characters: ") + ", ".join(person["name"] for person in CHARACTERS.values()))
    lines.append(help_text())
    return "\n".join(lines)


def start_new_game(save_path: Path) -> tuple[GameState, Path | None]:
    """Keep the current save as a dated backup (never deleted or overwritten), then start fresh."""
    backup = backup_save(save_path)
    state = new_game_state()
    save_game(state, save_path)
    return state, backup


def ending_view(state: GameState) -> dict:
    """What the ending screen shows once the case is solved: the ending, a summary
    of how it went (path, evidence, actions) and the credits."""
    path = solved_path(state)
    known = {item.label for item in state.knowledge_items if state.player_knows(item.knowledge_id)}
    found = sum(1 for label in EVIDENCE if label in known)
    actions = sum(1 for record in state.action_history if record.accepted)
    summary = []
    if path and f"path_{path.lower()}" in ENDING_SCREEN:
        summary.append(tr(ENDING_SCREEN[f"path_{path.lower()}"]))
    summary.append(tr(ENDING_SCREEN["evidence"]).format(found=found, total=len(EVIDENCE)))
    summary.append(tr(ENDING_SCREEN["actions"]).format(count=actions))
    return {
        "title": tr(ENDING_SCREEN["title"]),
        "text": "\n".join(ending_lines(path)),
        "path": path,
        "evidence_found": found,
        "evidence_total": len(EVIDENCE),
        "actions": actions,
        "summary": summary,
        "credits": credits(),
        # Dr. Voss's portrait for the ending screen: <id>_<expression>.png.
        "portrait": dict(MISSING_PERSON_PORTRAIT),
    }

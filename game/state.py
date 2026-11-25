"""State creation and safe, explicit state mutations."""

from game.content import START_LOCATION
from game.models import ActionRecord, GameState


def new_game_state() -> GameState:
    return GameState(player_location=START_LOCATION)


def discover_clue(state: GameState, clue_id: str) -> None:
    if clue_id not in state.discovered_clues:
        state.discovered_clues.append(clue_id)


def complete_event(state: GameState, event_id: str) -> None:
    if event_id not in state.completed_events:
        state.completed_events.append(event_id)


def record_action(state: GameState, record: ActionRecord) -> None:
    state.action_history.append(record)

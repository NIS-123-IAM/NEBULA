"""Read-only story queries, worked out from the append-only event history.

Story progress (beats, unlocks, the win) is stored only as events, so these
functions never change state and need no extra save fields.
"""

from game.content import LOCATIONS
from game.models import GameState


def _events(state: GameState, event_type: str):
    return [event for event in state.event_history.snapshot() if event.event_type == event_type]


def is_location_open(state: GameState, location_id: str) -> bool:
    """A locked location opens only through a recorded unlock event."""
    if not LOCATIONS[location_id].get("locked"):
        return True
    return any(
        event.details.get("location_id") == location_id
        for event in _events(state, "location_unlocked")
    )


def open_connections(state: GameState | None, location_id: str) -> tuple[str, ...]:
    """Connections the player may use or be told about; locked places stay hidden."""
    return tuple(
        place for place in LOCATIONS[location_id]["connections"]
        if not LOCATIONS[place].get("locked") or (state is not None and is_location_open(state, place))
    )


def open_locations(state: GameState | None) -> tuple[str, ...]:
    return tuple(
        location_id for location_id, location in LOCATIONS.items()
        if not location.get("locked") or (state is not None and is_location_open(state, location_id))
    )


def beat_happened(state: GameState, beat_id: str) -> bool:
    return any(event.details.get("beat_id") == beat_id for event in _events(state, "story_beat"))


def unlock_path(state: GameState, location_id: str) -> str | None:
    """The path ("A" or "B") of the first unlock of a location, if any."""
    for event in _events(state, "location_unlocked"):
        if event.details.get("location_id") == location_id:
            return event.details.get("path")
    return None


def case_solved(state: GameState) -> bool:
    return bool(_events(state, "case_solved"))


def solved_path(state: GameState) -> str | None:
    """The path ("A" or "B") the case was solved by, as recorded when it was."""
    events = _events(state, "case_solved")
    return events[0].details.get("path") if events else None

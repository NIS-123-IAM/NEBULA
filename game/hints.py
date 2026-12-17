"""Tiered story hints, chosen deterministically from what the player has achieved.

The hint stage comes from the event history; how many hints were shown, and how
long the player has gone without progress, live only in this session (not saved).
"""

from game.content import HINT_AFTER_INPUTS, HINTS, LOCATIONS, MISSING_PERSON
from game.engine import show_items
from game.language import tr
from game.models import GameState
from game.story import beat_happened, case_solved, is_location_open, open_connections

NO_HINT = "There's nothing left to find. The case is solved."


def _go_to_goal_hint(state: GameState) -> str:
    """Once a path has opened the way, the hint may name the place (never before)."""
    goal = MISSING_PERSON["location"]
    gates = tr(" or ").join(LOCATIONS[place]["name"] for place in open_connections(state, goal))
    return tr(
        "Go to the {place} from {gates} to find {name}.",
        place=LOCATIONS[goal]["name"], gates=gates, name=MISSING_PERSON["short_name"],
    )


def _player_knows_label(state: GameState, label: str) -> bool:
    return any(
        item.label == label and state.player_knows(item.knowledge_id) for item in state.knowledge_items
    )


def _shared_anything(state: GameState) -> bool:
    return any(
        event.event_type == "information_shared" and event.details.get("speaker_id") == "player"
        for event in state.event_history.snapshot()
    )


def _condition_met(state: GameState, condition: dict) -> bool:
    if "holds_clue" in condition:
        return bool(show_items(state))
    if "shared_anything" in condition:
        return _shared_anything(state)
    if "knows_any" in condition:
        return any(_player_knows_label(state, label) for label in condition["knows_any"])
    if "beat" in condition:
        return beat_happened(state, condition["beat"])
    if "open" in condition:
        return is_location_open(state, condition["open"])
    raise ValueError(f"Unknown hint condition: {condition}")


def stage_done(state: GameState, stage: dict) -> bool:
    return any(_condition_met(state, condition) for condition in stage["done_when"])


def _fallback_ready(state: GameState, stage: dict) -> bool:
    return (
        bool(stage.get("fallback"))
        and not stage_done(state, stage)
        and all(_player_knows_label(state, label) for label in stage.get("requires", ()))
    )


def teach_ready(state: GameState, stage: dict) -> bool:
    return (
        bool(stage.get("teach"))
        and any(_condition_met(state, condition) for condition in stage["ready_when"])
        and not stage_done(state, stage)
    )


def current_stage(state: GameState) -> dict | None:
    """The first main stage not yet done, else the first ready fallback stage."""
    for stage in HINTS:
        if stage.get("teach"):
            continue
        if not stage.get("fallback") and not stage_done(state, stage):
            return stage
    return next((stage for stage in HINTS if _fallback_ready(state, stage)), None)


def progress_marker(state: GameState) -> tuple:
    """Changes whenever the player learns something or the story moves on."""
    story_events = sum(
        1 for event in state.event_history.snapshot()
        if event.event_type in ("story_beat", "location_unlocked", "case_solved")
    )
    return (len(state.player_knowledge_ids), story_events)


class HintTracker:
    """Session-only hint state: shown levels per stage and inputs without progress."""

    def __init__(self, state: GameState) -> None:
        self._marker = progress_marker(state)
        self._quiet_inputs = 0
        self._shown: dict[str, int] = {}

    def _stage(self, state: GameState) -> dict | None:
        # A teaching hint comes once, before the stage hint, while it still applies.
        for teach in HINTS:
            if teach_ready(state, teach) and self._shown.get(teach["id"], 0) < len(teach["levels"]):
                return teach
        stage = current_stage(state)
        if stage is None or stage.get("fallback"):
            return stage
        # Once every level of the current stage has been shown, offer the safety net.
        if self._shown.get(stage["id"], 0) >= len(stage["levels"]):
            for fallback in HINTS:
                if _fallback_ready(state, fallback):
                    return fallback
        return stage

    def next_hint(self, state: GameState) -> str:
        """The next level for the player's stage; the last level repeats."""
        self._quiet_inputs = 0
        if case_solved(state):
            return tr(NO_HINT)
        if is_location_open(state, MISSING_PERSON["location"]):
            # The way is open: the only thing left is to go there.
            return _go_to_goal_hint(state)
        stage = self._stage(state)
        if stage is None:
            return tr(NO_HINT)
        shown = self._shown.get(stage["id"], 0)
        self._shown[stage["id"]] = min(shown + 1, len(stage["levels"]))
        return tr(stage["levels"][min(shown, len(stage["levels"]) - 1)])

    def after_input(self, state: GameState) -> str | None:
        """Count one input; return a hint after a stretch without progress."""
        marker = progress_marker(state)
        if marker != self._marker:
            self._marker = marker
            self._quiet_inputs = 0
            return None
        if case_solved(state):
            return None
        self._quiet_inputs += 1
        if self._quiet_inputs >= HINT_AFTER_INPUTS:
            return self.next_hint(state)
        return None

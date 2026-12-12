"""Portrait expressions: which face a character shows, worked out by Python from
the story so far (story: Portraits and expressions). The AI never chooses one.

An expression is decided from saved story state plus the events of the current
reply, so a reloaded game shows the same faces.
"""

from typing import Iterable

from game.content import PORTRAITS
from game.models import GameEvent, GameState
from game.story import beat_happened


def expression_for(state: GameState, character_id: str, reply_events: Iterable[GameEvent] = ()) -> str:
    """The character's expression now; reply_events are the events this reply recorded."""
    portrait = PORTRAITS[character_id]
    events = tuple(reply_events)
    for rule in portrait["rules"]:
        if _applies(rule, state, character_id, events):
            return rule["expression"]
    return portrait["default"]


def _applies(rule: dict, state: GameState, character_id: str, events: tuple[GameEvent, ...]) -> bool:
    when = rule["when"]
    if when == "beat_done":
        return beat_happened(state, rule["beat"])
    if when == "beat_now":
        return any(
            event.event_type == "story_beat" and event.details.get("beat_id") == rule["beat"]
            for event in events
        )
    if when == "pressed":
        return (
            _pressed_now(state, character_id, rule["evidence"], events)
            or _evidence_held(state, rule["evidence"]) >= rule["held"]
        )
    raise ValueError(f"Unknown portrait rule: {when!r}")


def _pressed_now(state: GameState, character_id: str, evidence, events) -> bool:
    """Confronted in this reply: pressed in conversation, or shown one of the evidence."""
    labels = {item.knowledge_id: item.label for item in state.knowledge_items}
    for event in events:
        if (
            event.event_type == "character_conversation"
            and event.details.get("character_id") == character_id
            and event.details.get("tone") == "pressed"
        ):
            return True
        if (
            event.event_type == "information_shared"
            and character_id in event.knowledge_recipients
            and labels.get(event.details.get("knowledge_id")) in evidence
        ):
            return True
    return False


def _evidence_held(state: GameState, evidence) -> int:
    return len({
        item.label for item in state.knowledge_items
        if item.label in evidence and state.player_knows(item.knowledge_id)
    })

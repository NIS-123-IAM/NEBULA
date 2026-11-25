"""Action interpretation, world-rule validation, and story response handling."""

import re
from dataclasses import dataclass

from game.content import CHARACTERS, LOCATIONS
from game.models import Action, ActionRecord, GameState
from game.state import discover_clue, record_action


@dataclass(frozen=True)
class Validation:
    allowed: bool
    reason: str


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", text.lower()).strip()


def _match_alias(text: str, items: dict, alias_key: str) -> str | None:
    normalized = _normalize(text)
    matches = []
    for item_id, item in items.items():
        for alias in item[alias_key]:
            alias_normalized = _normalize(alias)
            if alias_normalized == normalized or alias_normalized in normalized:
                matches.append((len(alias_normalized), item_id))
    return max(matches)[1] if matches else None


def interpret_action(raw_text: str) -> Action:
    """Turn free-form input into a small deterministic action vocabulary."""
    text = _normalize(raw_text)
    if not text:
        return Action(raw_text, "unknown")

    if text.startswith(("go ", "move ", "travel ", "walk ", "head ")):
        target = _match_alias(text, LOCATIONS, "aliases")
        return Action(raw_text, "move", target)

    if text.startswith(("talk ", "speak ", "ask ", "question ")):
        target = _match_alias(text, CHARACTERS, "aliases")
        return Action(raw_text, "talk", target)

    if text in ("look", "look around", "where am i", "status"):
        return Action(raw_text, "look")

    if text.startswith(("investigate", "search", "examine", "inspect", "look at")):
        return Action(raw_text, "investigate")

    return Action(raw_text, "unknown")


def validate_action(action: Action, state: GameState) -> Validation:
    """Check world rules without changing state."""
    if action.kind == "move":
        if action.target not in LOCATIONS:
            return Validation(False, "I couldn't identify a destination in that request.")
        if action.target not in LOCATIONS[state.player_location]["connections"]:
            return Validation(False, "There is no direct route there from your current location.")
        return Validation(True, "The route is open.")

    if action.kind == "talk":
        if action.target not in CHARACTERS:
            return Validation(False, "I couldn't identify whom you want to speak with.")
        if CHARACTERS[action.target]["location"] != state.player_location:
            return Validation(False, "That person is not at your current location.")
        return Validation(True, "The person is here.")

    if action.kind == "look":
        return Validation(True, "You can observe your surroundings.")

    if action.kind == "investigate":
        clue_id = LOCATIONS[state.player_location]["clue_id"]
        if clue_id in state.discovered_clues:
            return Validation(False, "You have already searched this location thoroughly.")
        return Validation(True, "There is something here to examine.")

    return Validation(False, "That action is not understood yet. Try moving, talking, looking, or investigating.")


def apply_action(action: Action, state: GameState) -> None:
    """Apply a validated action's world effects. Call only after validation."""
    if action.kind == "move":
        state.player_location = action.target  # validated target and route
    elif action.kind == "investigate":
        location = LOCATIONS[state.player_location]
        discover_clue(state, location["clue_id"])


def generate_story_response(action: Action, validation: Validation, state: GameState) -> str:
    """Produce deterministic narrative text without changing game state."""
    if not validation.allowed:
        return validation.reason

    if action.kind == "move":
        return f"You travel to {LOCATIONS[state.player_location]['name']}."
    if action.kind == "talk":
        return CHARACTERS[action.target]["dialogue"]
    if action.kind == "look":
        location = LOCATIONS[state.player_location]
        return f"{location['name']}: {location['description']}"
    if action.kind == "investigate":
        location = LOCATIONS[state.player_location]
        return location["clue_text"]
    return validation.reason


def process_action(raw_text: str, state: GameState) -> ActionRecord:
    """Interpret, validate, apply only allowed actions, and record every attempt."""
    action = interpret_action(raw_text)
    validation = validate_action(action, state)
    if validation.allowed:
        apply_action(action, state)
    response = generate_story_response(action, validation, state)
    record = ActionRecord(
        raw_text=raw_text,
        kind=action.kind,
        target=action.target,
        accepted=validation.allowed,
        reason=validation.reason,
        response=response,
    )
    record_action(state, record)
    return record

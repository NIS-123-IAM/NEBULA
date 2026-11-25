"""Action interpretation, world-rule validation, and story response handling."""

import json
import re
from dataclasses import dataclass

from game.ai.contracts import AIRequest, AIUnavailableError, ActionProposal
from game.ai.manager import AIManager
from game.content import CHARACTERS, LOCATIONS, OBJECTIVE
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


def _ai_request(raw_text: str, state: GameState, clarification: str | None = None) -> AIRequest:
    location = LOCATIONS[state.player_location]
    context = {
        "objective": OBJECTIVE,
        "current_location": {"id": state.player_location, "name": location["name"]},
        "locations": [
            {
                "id": location_id,
                "name": item["name"],
                "aliases": list(item["aliases"]),
            }
            for location_id, item in LOCATIONS.items()
        ],
        "characters": [
            {
                "id": character_id,
                "name": item["name"],
                "role": item["role"],
                "aliases": list(item["aliases"]),
                "location_id": item["location"],
            }
            for character_id, item in CHARACTERS.items()
        ],
        "discovered_clues": list(state.discovered_clues),
    }
    player_text = raw_text
    if clarification:
        player_text = f"Original request: {raw_text}\nPlayer clarification: {clarification}"
    return AIRequest(player_text=player_text, context_json=json.dumps(context, separators=(",", ":")))


def _mentioned_ids(text: str, items: dict) -> set[str]:
    normalized = _normalize(text)
    matched = set()
    for item_id, item in items.items():
        aliases = (*item.get("aliases", ()), item["name"])
        for alias in aliases:
            normalized_alias = _normalize(alias)
            if re.search(rf"(?<![a-z0-9]){re.escape(normalized_alias)}(?![a-z0-9])", normalized):
                matched.add(item_id)
    return matched


_ACTION_WORDS = (
    r"enter(?:ing|ed)?|visit(?:ing|ed)?|go(?:ing)?|went|move(?:s|d|ing)?|"
    r"head(?:s|ed|ing)?|travel(?:s|ed|ing|led|ling)?|walk(?:s|ed|ing)?|"
    r"sneak(?:s|ed|ing)?|investigat(?:e|es|ed|ing)|search(?:es|ed|ing)?|"
    r"examin(?:e|es|ed|ing)|inspect(?:s|ed|ing)?|talk(?:s|ed|ing)?|"
    r"speak(?:s|ing|spoke|spoken)|ask(?:s|ed|ing)?|question(?:s|ed|ing)?|"
    r"interview(?:s|ed|ing)?|look(?:s|ed|ing)?"
)
_NEGATION = re.compile(
    r"\b(?:do\s+not(?!\s+mind\b)|don['’]?t(?!\s+mind\b)|"
    r"does\s+not(?!\s+mind\b)|doesn['’]?t(?!\s+mind\b)|did\s+not|didn['’]?t|"
    r"never|not(?!\s+only\b)|cannot(?!\s+wait\b)|can\s+not(?!\s+wait\b)|"
    r"can['’]?t(?!\s+wait\b)|will\s+not|won['’]?t|would\s+not|"
    r"wouldn['’]?t|should\s+not|shouldn['’]?t|must\s+not|mustn['’]?t|"
    r"avoid|refuse\s+to)\b",
    re.IGNORECASE,
)
_ACTION_WORD = re.compile(rf"\b(?:{_ACTION_WORDS})\b", re.IGNORECASE)


def _has_negated_action_intent(raw_text: str) -> bool:
    """Treat a negated action clause as uncertain and require player confirmation.

    Negation applies conservatively across coordinated actions in the same clause,
    so "do not enter ... and search" cannot fall through as a positive sequence.
    Sentence boundaries limit that scope; if any clause is negated, the whole request
    is held for clarification rather than partially executed.
    """
    clauses = re.split(r"[.!?;\n]+", raw_text)
    return any(_NEGATION.search(clause) and _ACTION_WORD.search(clause) for clause in clauses)


_FALLBACK_ACTION_PATTERNS = (
    ("move", r"\b(?:enter|visit|go\s+(?:to|inside|into)|get\s+(?:into|inside)|move\s+to|"
             r"head\s+(?:to|inside)|travel\s+to|walk\s+(?:to|into)|sneak\s+into)\b"),
    ("investigate", r"\b(?:investigate|search|examine|inspect)\b|\blook\s+for\b"),
    ("talk", r"\b(?:talk\s+to|speak\s+to|ask|question|interview)\b"),
    ("look", r"\blook\s+around\b"),
)


def _action_intent_kinds(raw_text: str) -> tuple[str, ...]:
    """Return recognized requested action kinds in their textual order."""
    text = _normalize(raw_text)
    intents = [
        (match.start(), kind)
        for kind, pattern in _FALLBACK_ACTION_PATTERNS
        for match in re.finditer(pattern, text)
    ]
    return tuple(kind for _, kind in sorted(intents))


def _proposals_cover_known_intents(
    proposals: tuple[ActionProposal, ...], requested_kinds: tuple[str, ...]
) -> bool:
    """Require every recognized request verb to appear in proposal order."""
    proposal_index = 0
    for requested_kind in requested_kinds:
        while proposal_index < len(proposals) and proposals[proposal_index].kind != requested_kind:
            proposal_index += 1
        if proposal_index == len(proposals):
            return False
        proposal_index += 1
    return True


def _has_unresolved_known_target(raw_text: str) -> bool:
    """Do not accept a model guess when a recognized verb names no unique entity."""
    text = _normalize(raw_text)
    has_movement = bool(re.search(_FALLBACK_ACTION_PATTERNS[0][1], text))
    has_talk = bool(re.search(_FALLBACK_ACTION_PATTERNS[2][1], text))
    return (
        (has_movement and len(_mentioned_ids(raw_text, LOCATIONS)) > 1)
        or (has_talk and len(_mentioned_ids(raw_text, CHARACTERS)) > 1)
    )


def _action_sequence_from_fallback(raw_text: str) -> tuple[ActionProposal, ...]:
    """Parse only fully specified, supported action clauses for safe fallback use."""
    if _has_negated_action_intent(raw_text):
        return ()

    text = _normalize(raw_text)
    intents: list[tuple[int, str, re.Match]] = []
    for kind, pattern in _FALLBACK_ACTION_PATTERNS:
        intents.extend((match.start(), kind, match) for match in re.finditer(pattern, text))
    intents.sort(key=lambda item: item[0])

    proposals: list[ActionProposal] = []
    seen: set[tuple[str, int]] = set()
    locations = _mentioned_ids(raw_text, LOCATIONS)
    characters = _mentioned_ids(raw_text, CHARACTERS)
    for _, kind, match in intents:
        marker = (kind, match.start())
        if marker in seen:
            continue
        seen.add(marker)
        if kind == "move":
            if len(locations) != 1:
                return ()
            proposals.append(ActionProposal("move", next(iter(locations))))
        elif kind == "talk":
            if len(characters) != 1:
                return ()
            proposals.append(ActionProposal("talk", next(iter(characters))))
        else:
            proposals.append(ActionProposal(kind))

    # A connector followed by another supported action means a one-step fallback
    # would silently omit part of the player's request.
    if re.search(r"\b(?:and|or|then|before|after|but|while)\b", text) and len(proposals) < 2:
        return ()
    return tuple(proposals)


def _natural_language_fallback(raw_text: str) -> tuple[ActionProposal, ...]:
    """Compatibility name for the conservative natural-language fallback parser."""
    return _action_sequence_from_fallback(raw_text)


def _clarification_record(raw_text: str, state: GameState, question: str) -> ActionRecord:
    action = Action(raw_text, "clarification")
    validation = Validation(False, "Clarification required; no world state was changed.")
    return _record_interpretation(raw_text, action, validation, question, state)


def _apply_proposals(raw_text: str, proposals: tuple[ActionProposal, ...], state: GameState) -> ActionRecord:
    if len(proposals) > 1:
        return _apply_sequence(raw_text, proposals, state)
    proposal = proposals[0]
    return _apply_interpretation(raw_text, Action(raw_text, proposal.kind, proposal.target), state)


def _record_interpretation(
    raw_text: str,
    action: Action,
    validation: Validation,
    response: str,
    state: GameState,
) -> ActionRecord:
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


def _apply_interpretation(raw_text: str, action: Action, state: GameState) -> ActionRecord:
    validation = validate_action(action, state)
    if validation.allowed:
        apply_action(action, state)
    response = generate_story_response(action, validation, state)
    record_text = raw_text
    if action.raw_text != raw_text:
        record_text = action.raw_text
    return _record_interpretation(record_text, action, validation, response, state)


def _apply_sequence(raw_text: str, proposed_actions: tuple, state: GameState) -> ActionRecord:
    """Validate ordered steps against a draft state, then commit them atomically."""
    draft = GameState(
        player_location=state.player_location,
        discovered_clues=list(state.discovered_clues),
        completed_events=list(state.completed_events),
    )
    responses = []
    for proposal in proposed_actions:
        action = Action(raw_text, proposal.kind, proposal.target)
        validation = validate_action(action, draft)
        if not validation.allowed:
            sequence_action = Action(raw_text, "sequence")
            return _record_interpretation(
                raw_text, sequence_action, validation, validation.reason, state
            )
        apply_action(action, draft)
        responses.append(generate_story_response(action, validation, draft))

    state.player_location = draft.player_location
    state.discovered_clues = draft.discovered_clues
    state.completed_events = draft.completed_events
    sequence_action = Action(raw_text, "sequence")
    validation = Validation(True, "Every proposed step passed world-rule validation.")
    return _record_interpretation(
        raw_text, sequence_action, validation, "\n".join(responses), state
    )


def process_action(
    raw_text: str,
    state: GameState,
    ai_manager: AIManager | None = None,
    clarification: str | None = None,
) -> ActionRecord:
    """Interpret, validate, apply only allowed actions, and record every attempt."""
    if _has_negated_action_intent(raw_text):
        return _clarification_record(
            raw_text,
            state,
            "I read a negation in that request, so I haven't taken any action. Please rephrase what you want to do.",
        )

    action = interpret_action(raw_text)
    if action.kind != "unknown":
        return _apply_interpretation(raw_text, action, state)

    result = None
    if ai_manager is not None:
        try:
            result = ai_manager.interpret(_ai_request(raw_text, state, clarification))
        except AIUnavailableError:
            result = None

    fallback = _natural_language_fallback(raw_text)
    if result is None:
        if fallback:
            return _apply_proposals(raw_text, fallback, state)
        return _apply_interpretation(raw_text, action, state)

    if result.status == "unknown":
        # Unknown is never upgraded on the strength of a partial model proposal.
        # A complete fallback must match the whole proposal sequence exactly.
        if result.actions and fallback and result.actions == fallback:
            return _apply_proposals(raw_text, fallback, state)
        if result.question.strip() or result.actions:
            question = result.question.strip() or "I could identify only part of that request. What would you like me to do?"
            return _clarification_record(raw_text, state, question)
        if fallback:
            return _apply_proposals(raw_text, fallback, state)
        return _apply_interpretation(raw_text, action, state)

    if result.status == "clarification":
        if result.actions and fallback and result.actions == fallback:
            return _apply_proposals(raw_text, fallback, state)
        if result.question.strip():
            return _clarification_record(raw_text, state, result.question)
        if fallback and not result.actions:
            return _apply_proposals(raw_text, fallback, state)
        return _clarification_record(
            raw_text, state, "I couldn't resolve every part of that request. Please clarify what you want to do."
        )

    if result.status == "action":
        proposals = result.actions or (ActionProposal(result.kind, result.target),)
        if result.question.strip():
            if fallback and proposals == fallback:
                return _apply_proposals(raw_text, fallback, state)
            return _clarification_record(raw_text, state, result.question)

        has_compound_connector = bool(
            re.search(r"\b(?:and|or|then|before|after|but|while)\b", _normalize(raw_text))
        )
        requested_kinds = _action_intent_kinds(raw_text)
        incomplete_known_intents = not _proposals_cover_known_intents(proposals, requested_kinds)
        conflicts_with_complete_fallback = bool(fallback and proposals != fallback)
        if (
            incomplete_known_intents
            or conflicts_with_complete_fallback
            or _has_unresolved_known_target(raw_text)
            or (has_compound_connector and not requested_kinds and len(proposals) < 2)
        ):
            return _clarification_record(
                raw_text,
                state,
                "I couldn't resolve every part of that request. Please clarify the complete action sequence.",
            )
        return _apply_proposals(raw_text, proposals, state)

    return _clarification_record(
        raw_text, state, "I couldn't interpret that request. Please clarify what you want to do."
    )

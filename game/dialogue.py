"""Character dialogue: the AI proposes one line, Python validates it or uses a designer line.

The AI receives one character's personality, speaking style, example lines and own
memories, plus the player's words as untrusted data, never the game state. Every
line is checked here before the player sees it, and a reply never grants knowledge:
knowledge comes only from story logic in the engine.
"""

import json
import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from game.ai.contracts import AIUnavailableError, DialogueReply, DialogueRequest
from game.ai.manager import AIManager
from game.content import CHARACTERS, LOCATIONS, MISSING_PERSON, SECRETS, STORY_BEATS
from game.language import tr
from game.models import GameState
from game.state import character_memory_context
from game.story import beat_happened, is_location_open, open_locations

MAX_LINE_LENGTH = 280
# How many of a character's own latest replies the AI sees, so it can say something new.
RECENT_REPLIES = 4
# A reply this close to one of the character's recent replies is turned down.
SIMILARITY_LIMIT = 0.7

# Ways of saying "I don't know"; with a character's known topic they contradict a fact.
_DENIALS = (
    "dont know", "do not know", "dont recall", "dont remember", "not sure", "no idea",
    "never seen", "havent seen", "never been", "dont have", "not familiar", "cant say",
)


@dataclass(frozen=True)
class DialogueOutcome:
    """The line shown, where it came from ("ai" or "designer"), and why if blocked."""

    line: str
    source: str
    blocked_reason: str | None = None


def _normalize(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", text.lower().replace("’", "'").replace("'", "")).split())


def _contains(text: str, phrase: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(_normalize(phrase))}(?![a-z0-9])", text) is not None


def _remembered_labels(state: GameState, character_id: str) -> set[str]:
    labels = set()
    for memory in state.character_memories.for_character(character_id):
        item = state._knowledge_base.get(memory.knowledge_id)
        if item is not None:
            labels.add(item.label)
    return labels


def _lines_available(state: GameState, character_id: str) -> bool:
    until = CHARACTERS[character_id].get("lines_until")
    return not (until and beat_happened(state, until))


def character_facts(state: GameState, character_id: str) -> list[str]:
    """Story facts the character's lines must stay consistent with; a cover story ends with it."""
    character = CHARACTERS[character_id]
    facts = list(character.get("facts", ()))
    if _lines_available(state, character_id):
        facts.extend(character.get("cover_facts", ()))
    for beat_id, later in character.get("facts_after", {}).items():
        if beat_happened(state, beat_id):
            facts.extend(later)
    return facts


def _conversations(state: GameState, character_id: str) -> int:
    return sum(
        1 for event in state.event_history.snapshot()
        if event.event_type == "character_conversation"
        and event.details.get("character_id") == character_id
    )


def fresh_line(lines: tuple[str, ...], character_id: str, state: GameState) -> str:
    """The next line in rotation that the character hasn't just said.

    A line not yet said in this game comes first; then one not close to any recent
    reply; failing that, any line but the very last reply; so a designer line never
    comes twice in a row.
    """
    lines = tuple(tr(line) for line in lines)
    everything = recent_replies(state, character_id, limit=len(state.action_history) + 1)
    start = _conversations(state, character_id)
    order = [lines[(start + step) % len(lines)] for step in range(len(lines))]
    for said in (everything, everything[:RECENT_REPLIES]):
        for line in order:
            if not any(too_similar(line, earlier) for earlier in said):
                return line
    last = everything[0] if everything else None
    return next((line for line in order if line != last), order[0])


def unsure_line(character_id: str, state: GameState) -> str:
    """Said when an AI line is blocked: the character's own way of not knowing."""
    lines = CHARACTERS[character_id].get("unsure_lines")
    return fresh_line(tuple(lines), character_id, state) if lines else designer_line(character_id, state)


def recent_replies(state: GameState, character_id: str, limit: int = RECENT_REPLIES) -> list[str]:
    """This character's own latest replies to the player, newest first, as they were shown."""
    replies: list[str] = []
    for record in reversed(state.action_history):
        if not (record.accepted and record.kind == "talk" and record.target == character_id):
            continue
        for line in reversed(record.response.splitlines()):
            line = clean_line(line, character_id)
            if line and line not in replies:
                replies.append(line)
            if len(replies) >= limit:
                return replies
    return replies


def dialogue_request(
    raw_text: str, character_id: str, state: GameState, avoid: tuple[str, ...] = ()
) -> DialogueRequest:
    """Bounded context: this character only, never another's memory or the world state.

    already_said holds the character's own latest lines (and any line just turned
    down for repeating them), so the AI can say something new. Live runs showed the
    small model echoing lines under a neutral label, so the label says what it means.
    """
    character = CHARACTERS[character_id]
    memories = [
        {"knowledge_id": memory["knowledge_id"], "content": memory["content"], "how": memory["learning_method"]}
        for memory in character_memory_context(state, character_id)
    ]
    context = {
        "character": {
            "name": character["name"],
            "role": character["role"],
            "personality": character["personality"],
            "speaking_style": character["speaking_style"],
        },
        "where": LOCATIONS[character["location"]]["name"],
        "facts": character_facts(state, character_id),
        "missing_person": MISSING_PERSON["short_name"],
        "memories": memories,
        "example_lines": list(character["lines"]) if _lines_available(state, character_id) else [],
        "already_said": [*avoid, *recent_replies(state, character_id)],
    }
    return DialogueRequest(
        character_id=character_id,
        player_text=raw_text,
        context_json=json.dumps(context, separators=(",", ":")),
    )


def blocked_reason(reply: DialogueReply, character_id: str, state: GameState) -> str | None:
    """Why a proposed line can't be shown, or None if it passes every check."""
    line = reply.line
    if not isinstance(line, str) or not line.strip():
        return "empty line"
    if len(line.strip()) > MAX_LINE_LENGTH:
        return "line too long"
    remembered_ids = {
        memory.knowledge_id for memory in state.character_memories.for_character(character_id)
    }
    if any(knowledge_id not in remembered_ids for knowledge_id in reply.shares):
        return "shares knowledge the character doesn't have"
    text = _normalize(line)
    # Names of places anyone can visit are not secrets, even when they contain a
    # term such as "north" ("North Clinic").
    for location_id in sorted(open_locations(state), key=lambda place: -len(LOCATIONS[place]["name"])):
        text = re.sub(
            rf"(?<![a-z0-9]){re.escape(_normalize(LOCATIONS[location_id]['name']))}(?![a-z0-9])", " ", text
        )
    for phrase in CHARACTERS[character_id].get("never_says", ()):
        if _contains(text, phrase):
            return f"out of character: {phrase!r}"
    for rule in CHARACTERS[character_id].get("unexplained", ()):
        if any(_contains(text, term) for term in rule["topic"]):
            for phrase in rule["explanations"]:
                if _contains(text, phrase):
                    return f"explains away {rule['id']}: {phrase!r}"
    topics = CHARACTERS[character_id].get("known_topics", ())
    if any(_contains(text, topic) for topic in topics) and any(_contains(text, d) for d in _DENIALS):
        return "denies something the character knows"
    remembered = _remembered_labels(state, character_id)
    for secret in SECRETS:
        if "until_open" in secret and is_location_open(state, secret["until_open"]):
            continue
        if remembered & set(secret.get("known_by", ())):
            continue
        for term in secret["terms"]:
            if _contains(text, term):
                return f"reveals {secret['id']}: {term!r}"
    for beat_id, beat in STORY_BEATS.items():
        if not beat_happened(state, beat_id) and _normalize(beat["text"])[:40] in text:
            return f"speaks {beat_id} before its beat"
    return None


def clean_line(line: str, character_id: str) -> str:
    """Tidy a proposed line: one paragraph, no wrapping quotes or speaker name."""
    line = " ".join(line.split()).strip()
    name = CHARACTERS[character_id]["name"]
    for prefix in (f"{name}:", f"{name.split()[0]}:"):
        if line.lower().startswith(prefix.lower()):
            line = line[len(prefix):].strip()
    if len(line) >= 2 and line[0] in "\"'“" and line[-1] in "\"'”":
        line = line[1:-1].strip()
    return line


def designer_line(character_id: str, state: GameState) -> str:
    """A designer line from the story file, rotating, never the one just said."""
    character = CHARACTERS[character_id]
    if not _lines_available(state, character_id):
        return tr("{name} has nothing more to add.", name=character["name"])
    return fresh_line(tuple(character["lines"]), character_id, state)


def _words(text: str) -> list[str]:
    return _normalize(text).split()


def too_similar(line: str, other: str) -> bool:
    """Two lines that say nearly the same thing: most of their words are shared."""
    first, second = _words(line), _words(other)
    if not first or not second:
        return False
    if first == second or SequenceMatcher(None, first, second).ratio() >= SIMILARITY_LIMIT:
        return True
    shorter = min(set(first), set(second), key=len)
    # Very short lines ("Yes.") share words with almost anything; compare them by order only.
    return len(shorter) >= 4 and len(set(first) & set(second)) / len(shorter) >= SIMILARITY_LIMIT


def repeats_recent(line: str, character_id: str, state: GameState) -> str | None:
    """The recent reply of this character that the line repeats, if any."""
    return next((recent for recent in recent_replies(state, character_id) if too_similar(line, recent)), None)


def _ai_line(
    raw_text: str, character_id: str, state: GameState, ai_manager: AIManager, avoid: tuple[str, ...]
) -> tuple[DialogueReply, str | None]:
    """One AI proposal, cleaned, and why the safety checks refuse it (None if it passes)."""
    reply = ai_manager.reply(dialogue_request(raw_text, character_id, state, avoid))
    cleaned = DialogueReply(clean_line(reply.line, character_id), reply.shares)
    return cleaned, blocked_reason(cleaned, character_id, state)


def character_line(
    raw_text: str, character_id: str, state: GameState, ai_manager: AIManager | None
) -> DialogueOutcome:
    """One validated line for the character: the AI's if it passes, else a designer line.

    A line that repeats one of the character's recent replies is turned down and the
    AI is asked once more, told which line to avoid; only then does a designer line
    stand in. Every proposal goes through the same safety checks.
    """
    if ai_manager is None or not callable(getattr(ai_manager, "reply", None)):
        return DialogueOutcome(designer_line(character_id, state), "designer")
    try:
        cleaned, reason = _ai_line(raw_text, character_id, state, ai_manager, ())
        if reason is not None:
            return DialogueOutcome(unsure_line(character_id, state), "designer", reason)
        if repeats_recent(cleaned.line, character_id, state) is None:
            return DialogueOutcome(cleaned.line, "ai")
        cleaned, reason = _ai_line(raw_text, character_id, state, ai_manager, (cleaned.line,))
    except AIUnavailableError:
        return DialogueOutcome(designer_line(character_id, state), "designer", "AI unavailable")
    if reason is not None:
        return DialogueOutcome(unsure_line(character_id, state), "designer", reason)
    if repeats_recent(cleaned.line, character_id, state) is not None:
        return DialogueOutcome(designer_line(character_id, state), "designer", "repeats a recent reply")
    return DialogueOutcome(cleaned.line, "ai")

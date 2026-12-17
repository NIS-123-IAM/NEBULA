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
from game.content import CHARACTERS, LOCATIONS, MISSING_PERSON, SECRETS, STORY_BEATS, TOPICS
from game.hinglish import has_term, language_fault, looks_hinglish, uses_other_letters
from game.language import current_language, is_hinglish, tr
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
_DENIALS_HI = (
    "nahi pata", "pata nahi", "nahi jaanti", "nahi jaanta", "yaad nahi", "nahi dekha", "nahi dekhe",
    "mere paas nahi", "nahi hain mere", "kabhi nahi suna",
)

# Whether the AI writes lines for players who read Hinglish. Off: llama3.2:3b's Hinglish
# was too often confused or a false clue, so Hinglish uses the designer lines only. For
# a better model, turn this on and judge tools/measure_dialogue.py --language hi.
HINGLISH_AI = False
# A second check on Hinglish AI lines: the local AI translates each into English and the
# English checks run on that too. Off: it costs a second AI call for every reply.
TRANSLATION_CHECK = False

# How each character speaks of themselves in Hindi (story: Gender).
_VERB_FORMS = {
    "female": "feminine endings: rahi hoon, sakti hoon, gayi thi, karungi",
    "male": "masculine endings: raha hoon, sakta hoon, gaya tha, karunga",
}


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
    if is_hinglish():
        context["character"]["verb_forms"] = _VERB_FORMS[character["gender"]]
        context["example_lines"] = [tr(line) for line in context["example_lines"]]
    return DialogueRequest(
        character_id=character_id,
        player_text=raw_text,
        context_json=json.dumps(context, separators=(",", ":")),
        language=current_language(),
    )


def _hinglish_reason(text: str, character_id: str, state: GameState) -> str | None:
    """The same rules as in English, with the Hinglish word lists; in any spelling."""
    character = CHARACTERS[character_id]
    never = character.get("never_says_hi", ())
    if _lines_available(state, character_id):
        never += character.get("cover_never_says_hi", ())
    for phrase in never:
        if has_term(text, phrase):
            return f"out of character: {phrase!r}"
    for rule in character.get("unexplained", ()):
        if any(has_term(text, term) for term in rule["topic_hi"]):
            for phrase in rule["explanations_hi"]:
                if has_term(text, phrase):
                    return f"explains away {rule['id']}: {phrase!r}"
    if any(_contains(text, topic) for topic in character.get("known_topics", ())):
        if any(has_term(text, denial) for denial in _DENIALS_HI):
            return "denies something the character knows"
    for secret in _closed_secrets(character_id, state):
        for term in secret["terms_hi"]:
            if has_term(text, term):
                return f"reveals {secret['id']}: {term!r}"
    return None


def _closed_secrets(character_id: str, state: GameState) -> list[dict]:
    """The secrets this character may not touch yet."""
    remembered = _remembered_labels(state, character_id)
    return [
        secret for secret in SECRETS
        if not ("until_open" in secret and is_location_open(state, secret["until_open"]))
        and not remembered & set(secret.get("known_by", ()))
    ]


def blocked_reason(reply: DialogueReply, character_id: str, state: GameState) -> str | None:
    """Why a proposed line can't be shown, or None if it passes every check.

    The English checks run on every line. A line for a player reading Hinglish, or any
    line with Hindi in it (a player can type it in English mode), must pass the
    Hinglish checks as well.
    """
    line = reply.line
    if not isinstance(line, str) or not line.strip():
        return "empty line"
    if len(line.strip()) > MAX_LINE_LENGTH:
        return "line too long"
    if uses_other_letters(line):
        return "uses letters the checks can't read"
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
    for secret in _closed_secrets(character_id, state):
        for term in secret["terms"]:
            if _contains(text, term):
                return f"reveals {secret['id']}: {term!r}"
    for beat_id, beat in STORY_BEATS.items():
        if not beat_happened(state, beat_id) and any(
            _normalize(said)[:40] in text for said in (beat["text"], tr(beat["text"]))
        ):
            return f"speaks {beat_id} before its beat"
    if is_hinglish() or looks_hinglish(line):
        return _hinglish_reason(text, character_id, state)
    return None


def _translated_reason(line: str, character_id: str, state: GameState, ai_manager: AIManager) -> str | None:
    """The second check: the line in English must pass the English checks too."""
    reason = blocked_reason(DialogueReply(ai_manager.translate(line)), character_id, state)
    return f"in translation, {reason}" if reason else None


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


def topic_line(raw_text: str, character_id: str, state: GameState) -> str | None:
    """A designer line about what the player mentioned, or None if the character has none.

    The player's words only choose among lines already written. Each line still goes
    through the checks an AI line does, in both languages, as a last safeguard.
    """
    character = CHARACTERS[character_id]
    if not _lines_available(state, character_id):
        return None
    for topic, terms in TOPICS.items():
        lines = character["topic_lines"].get(topic, ())
        needs = character.get("topics_after", {}).get(topic)
        if not lines or (needs and not beat_happened(state, needs)):
            continue
        if not any(has_term(raw_text, term) for term in terms):
            continue
        safe = tuple(
            line for line in lines
            if not any(blocked_reason(DialogueReply(said), character_id, state) for said in (line, tr(line)))
        )
        if safe:
            return fresh_line(safe, character_id, state)
    return None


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
    reason = blocked_reason(cleaned, character_id, state)
    if reason is None and is_hinglish() and TRANSLATION_CHECK:
        reason = _translated_reason(cleaned.line, character_id, state, ai_manager)
    return cleaned, reason


def _not_wanted(line: str, raw_text: str, character_id: str, state: GameState) -> str | None:
    """Why a safe line is still turned down: it repeats, or isn't good Hinglish."""
    if repeats_recent(line, character_id, state) is not None:
        return "repeats a recent reply"
    if is_hinglish():
        if too_similar(line, raw_text):
            return "repeats the player's words"
        return language_fault(line, CHARACTERS[character_id]["gender"])
    return None


def character_line(
    raw_text: str, character_id: str, state: GameState, ai_manager: AIManager | None
) -> DialogueOutcome:
    """One validated line for the character: the AI's if it passes, else a designer line.

    A line that repeats one of the character's recent replies is turned down and the
    AI is asked once more, told which line to avoid; only then does a designer line
    stand in. Every proposal goes through the same safety checks.
    """
    if is_hinglish() and not HINGLISH_AI:
        line = topic_line(raw_text, character_id, state) or designer_line(character_id, state)
        return DialogueOutcome(line, "designer")
    if ai_manager is None or not callable(getattr(ai_manager, "reply", None)):
        return DialogueOutcome(designer_line(character_id, state), "designer")
    try:
        cleaned, reason = _ai_line(raw_text, character_id, state, ai_manager, ())
        if reason is not None:
            return DialogueOutcome(unsure_line(character_id, state), "designer", reason)
        if _not_wanted(cleaned.line, raw_text, character_id, state) is None:
            return DialogueOutcome(cleaned.line, "ai")
        cleaned, reason = _ai_line(raw_text, character_id, state, ai_manager, (cleaned.line,))
    except AIUnavailableError:
        return DialogueOutcome(designer_line(character_id, state), "designer", "AI unavailable")
    if reason is not None:
        return DialogueOutcome(unsure_line(character_id, state), "designer", reason)
    fault = _not_wanted(cleaned.line, raw_text, character_id, state)
    if fault is not None:
        return DialogueOutcome(designer_line(character_id, state), "designer", fault)
    return DialogueOutcome(cleaned.line, "ai")

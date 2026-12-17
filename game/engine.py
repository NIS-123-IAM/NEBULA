"""Action interpretation, world-rule validation, and story response handling."""

import difflib
import json
import re
from contextvars import ContextVar
from dataclasses import dataclass

from game.ai.contracts import AIRequest, AIUnavailableError, ActionProposal, Interpretation
from game.ai.manager import AIManager
from game.content import (
    CHARACTERS,
    CONFRONTATIONAL_WORDS,
    CONFRONTATIONAL_WORDS_HI,
    ENDING,
    LOCATIONS,
    MISSING_PERSON,
    OBJECTIVE,
    START_LOCATION,
    STORY_BEATS,
)
from game.dialogue import character_line
from game.hinglish import has_negated_request, has_term
from game.knowledge import CLUE_IDS
from game.language import tr
from game.models import Action, ActionRecord, GameState
from game.story import (
    beat_happened,
    case_solved,
    is_location_open,
    open_connections,
    open_locations,
    unlock_path,
)
from game.state import (
    character_memory_context,
    create_event,
    create_knowledge_item,
    discover_clue,
    grant_player_knowledge,
    learn_character,
    record_action,
    record_event,
)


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


def _canonical_location_target(target: str | None) -> str | None:
    """Resolve an exact location ID, name, or alias without accepting invented places."""
    if not isinstance(target, str):
        return target
    normalized = _normalize(target)
    for location_id, location in LOCATIONS.items():
        candidates = {location_id.replace("_", " "), location["name"], *location["aliases"]}
        for candidate in candidates:
            candidate_normalized = _normalize(candidate)
            if normalized in (candidate_normalized, f"the {candidate_normalized}"):
                return location_id
    return target


def _canonicalize_action(action: Action) -> Action:
    if action.kind != "move":
        return action
    return Action(
        action.raw_text,
        action.kind,
        _canonical_location_target(action.target),
        action.knowledge_id,
    )


def _canonicalize_proposal(proposal: ActionProposal) -> ActionProposal:
    if proposal.kind != "move":
        return proposal
    return ActionProposal(
        proposal.kind,
        _canonical_location_target(proposal.target),
        proposal.knowledge_id,
    )


def _canonicalize_interpretation(result: Interpretation) -> Interpretation:
    actions = tuple(_canonicalize_proposal(action) for action in result.actions)
    target = _canonical_location_target(result.target) if result.kind == "move" else result.target
    return Interpretation(result.status, result.kind, target, result.question, actions)


def _no_route_reason(origin: str, target: str, state: GameState | None = None) -> str:
    """Explain a missing direct route and list the places reachable from here."""
    reachable = ", ".join(LOCATIONS[place]["name"] for place in open_connections(state, origin))
    message = tr(
        "There is no direct route to {place} from {here}.",
        place=LOCATIONS[target]["name"], here=LOCATIONS[origin]["name"],
    )
    route = shortest_route(origin, target, state) if is_location_open(state, target) else None
    if route:
        # The stops on the way; the destination itself is the last step.
        stops = tr(", then ").join(LOCATIONS[place]["name"] for place in route[:-1])
        return f"{message} " + tr("To reach the {place}, go to {stops}.", place=LOCATIONS[target]["name"], stops=stops)
    if reachable:
        return f"{message} " + tr("From here you can go to: {places}.", places=reachable)
    return f"{message} " + tr("There are no routes out of here.")


def shortest_route(origin: str, target: str, state: GameState | None = None) -> tuple[str, ...] | None:
    """Return the locations to travel through after origin, ending at target.

    A breadth-first search over the open connections in game/content.py (locked
    places count only once ``state`` records their unlock); returns an empty
    tuple when origin is target and None when no route exists.
    """
    if origin not in LOCATIONS or target not in LOCATIONS:
        return None
    previous: dict[str, str | None] = {origin: None}
    queue = [origin]
    while queue:
        current = queue.pop(0)
        if current == target:
            break
        for neighbour in open_connections(state, current):
            if neighbour not in previous:
                previous[neighbour] = current
                queue.append(neighbour)
    if target not in previous:
        return None
    path = []
    step: str | None = target
    while step is not None and step != origin:
        path.append(step)
        step = previous[step]
    return tuple(reversed(path))


_ROUTE_QUESTION = re.compile(
    r"\b(?:how\s+(?:(?:do|can|should|would|could|will|shall|might)\s+(?:i|we)\s+|to\s+)"
    r"(?:get|go|reach|travel|walk|head)|which\s+way|what(?:\s+is|\s+s)?\s+the\s+(?:way|route)"
    # "from which location (can) I go to X", "from where can I reach X"
    r"|from\s+(?:which|what|where)\b"
    r"|(?:which|what)\s+(?:location|place)s?\s+(?:leads?|goes|go|connects?)\s+to)\b"
)


def is_route_question(raw_text: str) -> bool:
    """Recognize a question about how to reach a place; it never moves the player."""
    return bool(_ROUTE_QUESTION.search(_normalize(raw_text)))


def _last_attempted_destination(state: GameState) -> str | None:
    for record in reversed(state.action_history):
        if record.kind == "move" and record.target in LOCATIONS:
            return record.target
    return None


def _route_answer(raw_text: str, state: GameState) -> tuple[str | None, str]:
    """Return (destination, answer) for a route question, read-only."""
    mentioned = _mentioned_ids(raw_text, LOCATIONS)
    if len(mentioned) > 1:
        return None, "Name one destination, for example 'how do I get to North Clinic?'"
    if mentioned:
        target = next(iter(mentioned))
    else:
        target = _last_attempted_destination(state)
        if target is None:
            return None, (
                "I don't know which place you mean. Name it, for example "
                "'how do I get to North Clinic?'"
            )
    if not is_location_open(state, target):
        # A locked place is never described or routed to before it opens.
        return None, LOCATIONS[target]["locked_message"]
    name = LOCATIONS[target]["name"]
    route = shortest_route(state.player_location, target, state)
    if route == ():
        return target, tr("You're already at {place}.", place=name)
    if route is None:
        return target, tr(
            "There is no route from {here} to {place}.", here=LOCATIONS[state.player_location]["name"], place=name
        )
    steps = [LOCATIONS[place]["name"] for place in route]
    return target, tr("Go to {stops}.", stops=tr(", then ").join(steps))


def _elsewhere_reason(character_id: str) -> str:
    name = CHARACTERS[character_id]["name"]
    place = LOCATIONS[CHARACTERS[character_id]["location"]]["name"]
    return tr("{name} isn't here. {name} is at {place}.", name=name, place=place)


def _character_location_answer(character_id: str, state: GameState) -> str:
    character = CHARACTERS[character_id]
    if character["location"] == state.player_location:
        text = "{name} is here at {place}."
    else:
        text = "{name} is at {place}."
    return tr(text, name=character["name"], place=LOCATIONS[character["location"]]["name"])


NEW_GAME_PROMPT = "Type 'new game' to play again."
CASE_SOLVED_REPLY = f"{ENDING['solved']} Type 'new game' to play again, or 'quit' to leave Lumen."

MISSING_PERSON_ANSWER = (
    f"Nobody knows where {MISSING_PERSON['short_name']} is — "
    "that's what you're here to find out."
)
_WHERE_QUESTION = re.compile(
    r"\bwhere(?:\s+(?:is|s|are|was|did|has|have)|"
    r"\s+(?:can|could|do|would|might|should)\s+(?:i|we)\s+find)\b"
)
_PRONOUN = re.compile(r"\b(?:he|she|they|him|her|them)\b")


def _missing_person_answer(state: GameState) -> str:
    location_id = MISSING_PERSON["location"]
    if is_location_open(state, location_id):
        return tr(
            "{name} should be at the {place}.",
            name=MISSING_PERSON["short_name"], place=LOCATIONS[location_id]["name"],
        )
    return MISSING_PERSON_ANSWER


def _mentions_missing_person(raw_text: str) -> bool:
    return bool(_mentioned_ids(raw_text, {"missing": MISSING_PERSON}))


def is_character_location_question(raw_text: str) -> bool:
    """A "where is X?" question about a known character, a pronoun, or the missing person."""
    text = _normalize(raw_text)
    if not _WHERE_QUESTION.search(text):
        return False
    return bool(
        _mentioned_ids(raw_text, CHARACTERS)
        or _mentions_missing_person(raw_text)
        or _PRONOUN.search(text)
    )


_EVERYONE = re.compile(r"\b(?:everyone|everybody|the\s+others|others|other\s+people|all\s+the\s+characters)\b")


def is_everyone_question(raw_text: str) -> bool:
    """ "Where is everyone?", "where are the others", "others location"."""
    text = _normalize(raw_text)
    return bool(_EVERYONE.search(text) and re.search(r"\b(?:where|location|locations)\b", text))


def _everyone_answer(state: GameState) -> str:
    # Characters only: the missing person is never listed.
    return " ".join(_character_location_answer(character_id, state) for character_id in CHARACTERS)


def is_standalone_question(raw_text: str) -> bool:
    """Questions answered deterministically; they never continue a clarification."""
    return (
        is_route_question(raw_text)
        or is_character_location_question(raw_text)
        or is_everyone_question(raw_text)
    )


def _last_talk_target(state: GameState) -> str | None:
    for record in reversed(state.action_history):
        if record.kind == "talk" and record.target in CHARACTERS:
            return record.target
    return None


def _character_location_reply(raw_text: str, state: GameState) -> tuple[str | None, str]:
    """Return (character_id, answer) for a "where is X?" question, read-only."""
    if _mentions_missing_person(raw_text):
        # Checked first: the missing person's whereabouts are never revealed
        # until a story path has opened the way there.
        return None, _missing_person_answer(state)
    mentioned = _mentioned_ids(raw_text, CHARACTERS)
    if len(mentioned) > 1:
        return None, tr("Ask about one person at a time, for example 'where is {name}?'", name=_example_name(0))
    if mentioned:
        character_id = next(iter(mentioned))
    else:
        character_id = _last_talk_target(state)
        if character_id is None:
            return None, tr("I'm not sure who you mean. Name them, for example 'where is {name}?'", name=_example_name(0))
    return character_id, _character_location_answer(character_id, state)


_STOPWORDS = frozenset({
    "about", "that", "this", "these", "those", "what", "with", "from", "found", "there",
    "their", "they", "them", "have", "know", "thing", "things", "something", "anything",
    "the", "and", "for", "saw", "you", "his", "her", "its", "our", "one", "all", "any",
    "did", "has", "was", "are", "but", "not", "out", "off", "new", "old",
})


def _significant_words(text: str) -> set[str]:
    return {
        word for word in _normalize(text.replace("_", " ")).split()
        if len(word) >= 3 and word not in _STOPWORDS
    }


def _known_shareable_items(state: GameState) -> list:
    return [
        item for item in state.knowledge_items
        if state.player_knows(item.knowledge_id) and item.permitted_to_share
    ]


def _best_matching_items(phrase: str, items: list) -> list:
    """Items whose label shares the most words with the phrase ("notice" -> square notice).

    Labels name an item; a clue's full text mentions other places, so it is not used.
    """
    words = _significant_words(phrase)
    scored = [(len(words & _significant_words(item.label)), item) for item in items]
    best = max((score for score, _ in scored), default=0)
    return [item for score, item in scored if best and score == best]


def _item_name(item) -> str:
    return item.label.replace("_", " ")


def _item_reference(item) -> str:
    """How the game names an item to the player: "the clinic log", "Mara Vale's statement"."""
    if item is None or not item.label:
        return "the information"
    return _item_name(item) if "'" in item.label else f"the {_item_name(item)}"


def _item_shown(item) -> str:
    """The same name in the player's language (the history keeps the English wording)."""
    return tr(_item_reference(item))


def _share_item_phrase(raw_text: str) -> str | None:
    """The thing the player wants to share, as typed: "about the notice", "show X the log"."""
    text = raw_text.strip().rstrip("?.! ")
    about = re.search(r"\babout\s+(.+)$", text, re.IGNORECASE)
    if about:
        return about.group(1).strip() or None
    show = re.search(r"\bshow\s+(.+)$", text, re.IGNORECASE)
    if show:
        rest = show.group(1)
        for character in CHARACTERS.values():
            for alias in sorted((character["name"], *character["aliases"]), key=len, reverse=True):
                match = re.match(rf"{re.escape(alias)}\b\s*(.+)$", rest, re.IGNORECASE)
                if match:
                    return match.group(1).strip() or None
    return None


def _unknown_share_item(raw_text: str, state: GameState) -> str | None:
    """Return the typed item when the player mentions sharing something they don't know."""
    if not re.search(_SHARE_PATTERN, _normalize(raw_text)):
        return None
    phrase = _share_item_phrase(raw_text)
    if phrase is None:
        return None
    known = _known_shareable_items(state)
    if not _significant_words(phrase):
        return phrase if not known else None
    return None if _best_matching_items(phrase, known) else phrase


def _echo_key(text: str) -> str:
    """Normalize text so a question that only restates the player's words compares equal."""
    swaps = {"you": "i", "your": "my", "yours": "mine", "inform": "tell", "share": "tell"}
    return " ".join(swaps.get(word, word) for word in _normalize(text).split())


def _is_echo(question: str, *player_texts: str | None) -> bool:
    """True when a model question just repeats (or nearly repeats) what the player typed."""
    asked = _echo_key(question)
    if not asked:
        return True
    for text in player_texts:
        typed = _echo_key(text or "")
        if not typed:
            continue
        if asked == typed or difflib.SequenceMatcher(None, asked, typed).ratio() >= 0.8:
            return True
    return False


def _example_name(index: int) -> str:
    names = [character["name"].split()[0] for character in CHARACTERS.values()]
    return names[index % len(names)]


def _example_place() -> str:
    place = next(location for location_id, location in LOCATIONS.items() if location_id != START_LOCATION)
    return place["aliases"][0]


GENERAL_FALLBACK = (
    f"I couldn't work out what you want to do. Try 'look around', 'talk to {_example_name(0)}', "
    f"'where is {_example_name(1)}?', or 'how do I get to the {_example_place()}?'."
)


_CANCEL_WORDS = ("cancel", "stop", "never mind", "nevermind", "back")
_QUIT_WORDS = ("q", "quit", "exit")
_TYPO_MIN_LENGTH = 5


def _within_one_edit(first: str, second: str) -> bool:
    """Optimal string alignment distance <= 1 (one insert, delete, swap, or transposition)."""
    if abs(len(first) - len(second)) > 1:
        return False
    rows = [list(range(len(second) + 1))]
    for i in range(1, len(first) + 1):
        row = [i] + [0] * len(second)
        for j in range(1, len(second) + 1):
            cost = 0 if first[i - 1] == second[j - 1] else 1
            row[j] = min(rows[i - 1][j] + 1, row[j - 1] + 1, rows[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and first[i - 1] == second[j - 2] and first[i - 2] == second[j - 1]:
                row[j] = min(row[j], rows[i - 2][j - 2] + 1)
        rows.append(row)
    return rows[-1][-1] <= 1


# Verbs whose close typos are corrected ("tlak" -> talk, "investgate" -> investigate).
# Only the first word is checked, only verbs of four or more letters, and never
# a word the game already understands or that could fit two verbs.
_CORE_VERBS = (
    "talk", "speak", "look", "investigate", "search", "examine", "inspect", "travel",
    "walk", "move", "head", "tell", "show", "inform", "confront", "accuse", "question", "hint",
)
_KNOWN_FIRST_WORDS = frozenset({
    "what", "whats", "when", "where", "which", "while", "have", "make", "take", "lock", "love",
    "more", "mode", "tale", "tall", "tail", "hear", "here", "held", "help", "hello", "heal",
    "well", "sell", "fell", "yell", "told", "took", "book", "cook", "hook", "shop", "stop",
    "snow", "shot", "shoe", "slow", "live", "give", "gave", "save", "seat", "search", "teach",
    "reach", "peach", "beach", "then", "than", "they", "them", "this", "that", "mind",
    "hunt", "hits", "hind", "mint", "info", "lead", "read", "dead", "tank", "task", "fact",
    "most", "mope", "mover", "salk", "peak", "speck", "quest", "inhale", "leak", "had",
})


def _correct_verb_typo(raw_text: str) -> str:
    match = re.match(r"\s*([A-Za-z]+)(.*)$", raw_text, re.DOTALL)
    if not match:
        return raw_text
    word, rest = match.group(1), match.group(2)
    lowered = word.lower()
    if len(lowered) < 3 or lowered in _CORE_VERBS or lowered in _KNOWN_FIRST_WORDS:
        return raw_text
    if lowered in _NAME_WORDS or any(
        lowered in _normalize(alias).split()
        for location in LOCATIONS.values()
        for alias in (location["name"], *location["aliases"])
    ):
        return raw_text
    close = [
        verb for verb in _CORE_VERBS
        if len(verb) >= 4 and _within_one_edit(lowered, verb)
        # A three-letter word is a typo only if it keeps the verb's ends ("lok", "tel"),
        # so "how" never becomes "show".
        and (len(lowered) > 3 or (lowered[0] == verb[0] and lowered[-1] == verb[-1]))
    ]
    if len(close) != 1:
        return raw_text
    return close[0] + rest


_NAME_SLOTS = (
    re.compile(r"^(?:talk|speak)\s+(?:to|with)\s+([a-z]+)\b"),
    re.compile(r"^(?:ask|question|confront|accuse|tell|show|inform|greet)\s+([a-z]+)\b"),
    re.compile(r"^where\s+(?:is|s)\s+([a-z]+)\b"),
    re.compile(r"^(?:hey|hi|hello)\s+([a-z]+)\b"),
)
_YES = frozenset({"yes", "y", "yeah", "yep", "yup", "sure", "correct", "right", "ok", "okay", "yes please"})


def _name_words() -> dict[str, set[str]]:
    words: dict[str, set[str]] = {}
    for character_id, character in CHARACTERS.items():
        for alias in (character["name"], *character["aliases"]):
            for word in _normalize(alias).split():
                if len(word) >= 4:
                    words.setdefault(word, set()).add(character_id)
    return words


_NAME_WORDS = _name_words()


def _name_typo(raw_text: str) -> tuple[str, set[str]] | None:
    """A misspelt name in a person slot ("talk to mra"): (typed word, candidate IDs)."""
    if _mentioned_ids(raw_text, CHARACTERS) or _mentions_missing_person(raw_text):
        return None
    text = _normalize(raw_text)
    words = [match.group(1) for pattern in _NAME_SLOTS if (match := pattern.match(text))]
    vocative = re.match(r"\s*([a-z]+)\s*,", raw_text.lower())
    if vocative:
        words.append(vocative.group(1))
    for word in words:
        if len(word) < 3 or word in _NAME_WORDS:
            continue
        candidates = {
            character_id
            for name_word, ids in _NAME_WORDS.items()
            if _within_one_edit(word, name_word)
            for character_id in ids
        }
        if candidates:
            return word, candidates
    return None


def _did_you_mean_record(
    raw_text: str,
    state: GameState,
    ai_manager,
    clarification: str | None,
    word: str,
    candidates: dict[str, str],
    ambiguous: str,
) -> ActionRecord:
    """Ask "Did you mean X?" for one candidate name and act on a yes; never pick between two.

    ``candidates`` maps each candidate's display name to the word that replaces the typo.
    """
    if len(candidates) > 1:
        answer = tr(
            f"I'm not sure which {ambiguous} you mean: {{names}}? Please use the name.",
            names=tr(" or ").join(sorted(candidates)),
        )
        return _record_interpretation(
            raw_text, Action(raw_text, "unknown"), Validation(False, answer), answer, state
        )
    name, replacement = next(iter(candidates.items()))
    if clarification is None:
        return _clarification_record(raw_text, state, tr("Did you mean {name}?", name=name))
    if " ".join(_normalize(clarification).split()) in _YES:
        corrected = re.sub(rf"(?i)\b{re.escape(word)}\b", replacement, raw_text, count=1)
        return process_action(corrected, state, ai_manager)
    answer = "All right, nothing was done."
    return _record_interpretation(raw_text, Action(raw_text, "unknown"), Validation(False, answer), answer, state)


def _name_typo_record(
    raw_text: str, state: GameState, ai_manager, clarification: str | None
) -> ActionRecord | None:
    """Ask "Did you mean Mara Vale?" and act on a yes; never guess between two people."""
    typo = _name_typo(raw_text)
    if typo is None:
        return None
    word, ids = typo
    candidates = {
        CHARACTERS[character_id]["name"]: _normalize(CHARACTERS[character_id]["name"]).split()[0]
        for character_id in ids
    }
    return _did_you_mean_record(raw_text, state, ai_manager, clarification, word, candidates, "person")


_MOVE_VERBS = r"(?:go|move|travel|walk|head|run|return)"
# Words in a move request that are never a place name, even if close to one.
_PLACE_FILLER = frozenset({
    "then", "back", "over", "into", "after", "that", "from", "reach", "which", "where",
    "place", "location", "there", "here", "have", "should", "could", "would", "with",
    "this", "next", "first", "straight", "please", "again", "towards", "toward",
})


def _place_typo(raw_text: str, state: GameState) -> tuple[str, dict[str, str]] | None:
    """A misspelt open place in a move or route request ("go to clinc").

    Only open places are suggested, so a typo never reveals a locked one.
    """
    text = _normalize(raw_text)
    if not (re.match(rf"{_MOVE_VERBS}\b", text) or is_route_question(raw_text)):
        return None
    known = {
        word
        for location in LOCATIONS.values()
        for alias in (location["name"], *location["aliases"])
        for word in _normalize(alias).split()
    }
    open_words: dict[str, set[str]] = {}
    for location_id in open_locations(state):
        location = LOCATIONS[location_id]
        for alias in (location["name"], *location["aliases"]):
            for word in _normalize(alias).split():
                if len(word) >= 4:
                    open_words.setdefault(word, set()).add(location_id)
    for word in text.split():
        if len(word) < 4 or word in known or word in _PLACE_FILLER or word in _NAME_WORDS:
            continue
        if word in _CORE_VERBS or word in _KNOWN_FIRST_WORDS:
            continue
        candidates: dict[str, str] = {}
        for place_word, ids in open_words.items():
            if _within_one_edit(word, place_word):
                for location_id in ids:
                    candidates.setdefault(LOCATIONS[location_id]["name"], place_word)
        if candidates:
            return word, candidates
    return None


def _place_typo_record(
    raw_text: str, state: GameState, ai_manager, clarification: str | None
) -> ActionRecord | None:
    typo = _place_typo(raw_text, state)
    if typo is None:
        return None
    word, candidates = typo
    return _did_you_mean_record(raw_text, state, ai_manager, clarification, word, candidates, "place")


_MOVE_SPLIT = re.compile(r"\s*\b(?:and\s+then|and|then|after\s+that)\b\s*")


def _move_sequence(raw_text: str) -> tuple[ActionProposal, ...]:
    """ "go to A and then (go) to B": every part a named place, else ()."""
    text = _normalize(raw_text)
    if not re.match(rf"{_MOVE_VERBS}\b", text):
        return ()
    parts = [part for part in _MOVE_SPLIT.split(text) if part.strip()]
    if len(parts) < 2:
        return ()
    proposals = []
    for part in parts:
        place = re.sub(
            rf"^(?:{_MOVE_VERBS}\s+)?(?:(?:back|over|on)\s+)?(?:(?:to|into)\s+)?", "", part.strip()
        ).strip()
        target = _canonical_location_target(place)
        if target not in LOCATIONS:
            return ()
        proposals.append(ActionProposal("move", target))
    return tuple(proposals)


def classify_control_word(raw_text: str) -> str | None:
    """Return 'cancel' or 'quit' when the whole input is a control word, else None.

    Words of five or more letters also match close typos ("cancle", "cancell");
    shorter words must match exactly so ordinary input is never swallowed.
    """
    text = " ".join(_normalize(raw_text).split())
    if text in _QUIT_WORDS:
        return "quit"
    if text in _CANCEL_WORDS:
        return "cancel"
    if any(
        len(word) >= _TYPO_MIN_LENGTH and _within_one_edit(text, word)
        for word in _CANCEL_WORDS
    ):
        return "cancel"
    return None


_CONFRONT_VERBS = ("confront ", "accuse ")

_CHARACTER_ALIASES = sorted(
    (
        (_normalize(alias), character_id)
        for character_id, character in CHARACTERS.items()
        for alias in (character["name"], *character["aliases"])
    ),
    key=lambda pair: -len(pair[0]),
)


def _addressed_character(raw_text: str) -> str | None:
    """The character the player speaks to directly, or None.

    "Sami, did you see him leave?", "ask Orin about the signal?" and "talk to Mara
    about the storm" address one person. "Should I ask Sami?" does not.
    """
    lowered = raw_text.strip().lower()
    text = _normalize(raw_text)
    for alias, character_id in _CHARACTER_ALIASES:
        name = re.escape(alias)
        if re.match(rf"(?:(?:hey|hi|hello|excuse me)\s+)?{name}\s*[,:]\s*\S", lowered):
            return character_id
        if re.match(rf"(?:ask|question)\s+{name}\s+\S", text):
            return character_id
        if re.match(rf"(?:talk|speak)\s+(?:to|with)\s+{name}\s+about\s+\S", text):
            return character_id
    return None


def _confront_item_phrase(raw_text: str) -> str | None:
    """The evidence named in "confront X with Y" / "accuse X about Y", as typed."""
    match = re.search(r"\b(?:with|about|over)\s+(.+)$", raw_text.strip().rstrip("?.! "), re.IGNORECASE)
    return match.group(1).strip() or None if match else None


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

    if text.startswith(_CONFRONT_VERBS):
        # "confront Orin with the key ring": the person comes before "with"/"about".
        person = re.split(r"\b(?:with|about|over)\b", text, maxsplit=1)[0]
        return Action(raw_text, "confront", _match_alias(person, CHARACTERS, "aliases"))

    if text in ("look", "look around", "where am i", "status"):
        return Action(raw_text, "look")

    if text.startswith(("investigate", "search", "examine", "inspect", "look at")):
        return Action(raw_text, "investigate")

    return Action(raw_text, "unknown")


def validate_action(action: Action, state: GameState) -> Validation:
    """Check world rules without changing state."""
    if action.kind == "move":
        target = _canonical_location_target(action.target)
        if target not in LOCATIONS:
            return Validation(False, "I couldn't identify a destination in that request.")
        # The current location is checked before routes: it is never a connection
        # of itself, and the check must not depend on how the move was requested.
        if target == state.player_location:
            return Validation(False, tr("You're already at {place}.", place=LOCATIONS[target]["name"]))
        if not is_location_open(state, target):
            # Checked before routes, so a locked place's connections are never hinted at.
            return Validation(False, LOCATIONS[target]["locked_message"])
        if target not in open_connections(state, state.player_location):
            return Validation(False, _no_route_reason(state.player_location, target, state))
        return Validation(True, "The route is open.")

    if action.kind == "talk":
        if action.target not in CHARACTERS:
            return Validation(False, "I couldn't identify whom you want to speak with.")
        if CHARACTERS[action.target]["location"] != state.player_location:
            return Validation(False, _elsewhere_reason(action.target))
        return Validation(True, "The person is here.")

    if action.kind == "confront":
        if action.target not in CHARACTERS:
            return Validation(False, "I couldn't identify whom you want to confront.")
        if CHARACTERS[action.target]["location"] != state.player_location:
            return Validation(False, _elsewhere_reason(action.target))
        if action.knowledge_id is not None:
            item = state._knowledge_base.get(action.knowledge_id)
            if item is None or not state.player_knows(item.knowledge_id):
                return Validation(False, "You do not know that information yet.")
            if not item.permitted_to_share:
                return Validation(False, "That information cannot be shared.")
        return Validation(True, "The person is here.")

    if action.kind == "look":
        return Validation(True, "You can observe your surroundings.")

    if action.kind == "investigate":
        clue_id = LOCATIONS[state.player_location]["clue_id"]
        if clue_id is None:
            return Validation(False, "There's nothing more to find here.")
        # Player knowledge, not discovered_clues, decides: saves from before
        # Milestone 3.2 list clues the player never received as knowledge.
        if _player_knows_clue(state, clue_id):
            return Validation(False, "You have already searched this location thoroughly.")
        return Validation(True, "There is something here to examine.")

    if action.kind == "inform":
        if action.target not in CHARACTERS:
            return Validation(False, "I couldn't identify whom you want to inform.")
        if CHARACTERS[action.target]["location"] != state.player_location:
            return Validation(False, "That person is not at your current location.")
        item = state._knowledge_base.get(action.knowledge_id or "")
        if item is None or not state.player_knows(item.knowledge_id):
            return Validation(False, "You do not know that information yet.")
        if not item.permitted_to_share:
            return Validation(False, "That information cannot be shared.")
        if any(
            memory.knowledge_id == item.knowledge_id
            for memory in state.character_memories.for_character(action.target)
        ):
            return Validation(False, "That person already knows this information.")
        return Validation(True, "The information can be shared with the person here.")

    return Validation(False, "That action is not understood yet. Try moving, talking, looking, or investigating.")


def apply_action(action: Action, state: GameState) -> None:
    """Validate, stage, and commit one action and its events transactionally."""
    action = _canonicalize_action(action)
    validation = validate_action(action, state)
    if not validation.allowed:
        return
    draft = _draft_world_state(state)
    _apply_validated_action(action, draft)
    _commit_world_state(state, draft)


def _player_knows_clue(state: GameState, clue_id: str) -> bool:
    """True when the player holds the fact recorded for this clue's discovery."""
    return any(
        item.kind == "fact" and item.label == clue_id and state.player_knows(item.knowledge_id)
        for item in state.knowledge_items
    )


def _player_discovers(state: GameState, clue_id: str, text: str) -> None:
    """Record the player discovering one clue or detail, once, through a discovery event."""
    if _player_knows_clue(state, clue_id):
        return
    location = LOCATIONS[state.player_location]
    discover_clue(state, clue_id)
    dedupe_key = f"clue_discovered:{clue_id}"
    if any(event.dedupe_key == dedupe_key for event in state.event_history.snapshot()):
        # A schema 2 save recorded this discovery before knowledge existed,
        # and its knowledge is not migrated. History is never rewritten, so
        # learning the clue now is its own one-time event.
        dedupe_key = f"clue_discovered:{clue_id}:learned"
    event = create_event(
        state,
        event_type="clue_discovered",
        description=f"The player discovered a clue at {location['name']}.",
        location_id=state.player_location,
        details={"clue_id": clue_id, "clue_content": text},
        dedupe_key=dedupe_key,
    )
    _record_event_knowledge(state, event, content=text, kind="fact", label=clue_id, player_knows=True)


def _apply_validated_action(action: Action, state: GameState) -> list[str]:
    """Apply effects to a transaction draft after its caller validated the action.

    Returns any story lines the action set off (confessions, the ending), which
    Python's story logic decides; the caller adds them to the response.
    """
    if action.kind == "move":
        origin = state.player_location
        state.player_location = action.target  # validated target and route
        record_event(
            state,
            create_event(
                state,
                event_type="player_moved",
                description=f"The player moved from {origin} to {action.target}.",
                location_id=action.target,
                details={"from_location_id": origin, "to_location_id": action.target},
            ),
        )
    elif action.kind == "talk":
        character = CHARACTERS[action.target]
        event = create_event(
                state,
                event_type="character_conversation",
                description=f"The player spoke with {character['name']}.",
                character_ids=(action.target,),
                location_id=state.player_location,
                knowledge_recipients=(action.target,),
                details={
                    "character_id": action.target,
                    "statement": character["dialogue"],
                    "tone": _conversation_tone(action.raw_text),
                },
            )
        record_event(state, event)
        label = f"{character['name']}'s statement"
        # Matched by speaker and label, not exact wording, so saves made before the
        # story text was updated reuse their statement instead of duplicating it.
        knowledge = next(
            (
                item for item in state.knowledge_items
                if item.kind == "claim"
                and item.source_character_id == action.target
                and item.label == label
            ),
            None,
        )
        if knowledge is None:
            knowledge = create_knowledge_item(
                state,
                event_id=event.event_id,
                content=character["dialogue"],
                kind="claim",
                label=label,
                source_character_id=action.target,
            )
        grant_player_knowledge(state, knowledge.knowledge_id)
        if not any(
            memory.knowledge_id == knowledge.knowledge_id
            for memory in state.character_memories.for_character(action.target)
        ):
            learn_character(
                state,
                character_id=action.target,
                knowledge_id=knowledge.knowledge_id,
                event_id=event.event_id,
                learning_method="participated",
            )
    elif action.kind == "investigate":
        location = LOCATIONS[state.player_location]
        _player_discovers(state, location["clue_id"], location["clue_text"])
    elif action.kind == "look":
        # Details such as the observatory's belled key ring are noticed by looking.
        for detail in LOCATIONS[state.player_location]["details"]:
            _player_discovers(state, detail["id"], detail["text"])
    elif action.kind == "inform":
        # validate_action guarantees the recipient, source and permission.
        _share_with(state, action.target, state._knowledge_base.get(action.knowledge_id or ""))
    elif action.kind == "confront":
        item = state._knowledge_base.get(action.knowledge_id or "")
        if item is not None and not _character_knows(state, action.target, item.knowledge_id):
            _share_with(state, action.target, item)
        record_event(
            state,
            create_event(
                state,
                event_type="character_conversation",
                description=f"The player confronted {CHARACTERS[action.target]['name']}.",
                character_ids=(action.target,),
                location_id=state.player_location,
                details={"character_id": action.target, "tone": "pressed", "confronted": True},
            ),
        )
    return _advance_story(state, action)


def _character_knows(state: GameState, character_id: str, knowledge_id: str) -> bool:
    return any(
        memory.knowledge_id == knowledge_id
        for memory in state.character_memories.for_character(character_id)
    )


def _share_with(state: GameState, recipient: str, item) -> None:
    """Record the player telling one present character one known item."""
    event = create_event(
        state,
        event_type="information_shared",
        description=f"The player told {CHARACTERS[recipient]['name']} one piece of information.",
        character_ids=(recipient,),
        location_id=state.player_location,
        knowledge_recipients=(recipient,),
        details={
            "knowledge_id": item.knowledge_id,
            "source_event_id": item.event_id,
            "knowledge_kind": item.kind,
            "speaker_id": "player",
        },
    )
    record_event(state, event)
    learn_character(
        state,
        character_id=recipient,
        knowledge_id=item.knowledge_id,
        event_id=event.event_id,
        learning_method="informed",
        source_actor_id="player",
    )


def _conversation_tone(raw_text: str) -> str:
    text = _normalize(raw_text)
    pressed = any(
        re.search(rf"(?<![a-z0-9]){re.escape(_normalize(word))}(?![a-z0-9])", text)
        for word in CONFRONTATIONAL_WORDS
    ) or any(has_term(raw_text, word) for word in CONFRONTATIONAL_WORDS_HI)
    return "pressed" if pressed else "calm"


def _calm_conversations(state: GameState, character_id: str) -> int:
    # Conversations saved before tones existed were ordinary talks, so they count as calm.
    return sum(
        1 for event in state.event_history.snapshot()
        if event.event_type == "character_conversation"
        and event.details.get("character_id") == character_id
        and event.details.get("tone", "calm") == "calm"
    )


def _quote(character_id: str, text: str) -> str:
    return f'{CHARACTERS[character_id]["name"]}: "{tr(text)}"'


def _evidence_held(state: GameState, labels) -> int:
    return len({
        item.label for item in state.knowledge_items
        if item.label in labels and state.player_knows(item.knowledge_id)
    })


def _beat_triggered(state: GameState, beat: dict) -> bool:
    """Calm-trust and shown-item triggers; evidence confrontations are handled apart."""
    trigger = beat["trigger"]
    character_id = beat["character_id"]
    if "calm_conversations" in trigger and (
        _calm_conversations(state, character_id) >= trigger["calm_conversations"]
    ):
        return True
    shown = trigger.get("shown_any", ())
    return any(
        state._knowledge_base.get(memory.knowledge_id).label in shown
        for memory in state.character_memories.for_character(character_id)
    )


def _fire_beat(state: GameState, beat_id: str) -> list[str]:
    beat = STORY_BEATS[beat_id]
    character_id = beat["character_id"]
    location_id = beat.get("unlocks")
    was_open = location_id is None or is_location_open(state, location_id)
    _record_story_beat(state, beat_id)
    lines = [_quote(character_id, beat["text"])]
    if location_id and not was_open:
        place = LOCATIONS[location_id]["name"]
        if location_id == MISSING_PERSON["location"] and _normalize(place) not in _normalize(beat["text"]):
            lines.append(tr(
                "{name} tells you where {missing} is: the {place}.",
                female=CHARACTERS[character_id]["gender"] == "female",
                name=CHARACTERS[character_id]["name"], missing=MISSING_PERSON["short_name"], place=place,
            ))
        gates = [LOCATIONS[other]["name"] for other in open_connections(state, location_id)]
        lines.append(tr("You now know the way to the {place}, from {gates}.", place=place, gates=tr(" or ").join(gates)))
    return lines


def _confrontation_lines(state: GameState, character_id: str) -> list[str]:
    """A character with an evidence beat confesses with enough evidence, else deflects."""
    for beat_id, beat in STORY_BEATS.items():
        trigger = beat["trigger"]
        if beat["character_id"] != character_id or "confronted_with_evidence" not in trigger:
            continue
        if beat_happened(state, beat_id):
            return [tr("{name} has nothing more to add.", name=CHARACTERS[character_id]["name"])]
        held = _evidence_held(state, trigger["evidence"])
        if held >= trigger["confronted_with_evidence"]:
            return _fire_beat(state, beat_id)
        tiers = [line for threshold, line in CHARACTERS[character_id]["deflections"] if held >= threshold]
        return [_quote(character_id, tiers[-1])]
    return []


def _is_evidence_for(character_id: str, item) -> bool:
    return item is not None and any(
        beat["character_id"] == character_id and item.label in beat["trigger"].get("evidence", ())
        for beat in STORY_BEATS.values()
    )


def _solve_case(state: GameState) -> list[str]:
    if case_solved(state):
        return []
    location_id = MISSING_PERSON["location"]
    path = next(
        (
            beat["path"] for beat_id, beat in STORY_BEATS.items()
            if beat.get("unlocks") == location_id and beat_happened(state, beat_id)
        ),
        unlock_path(state, location_id),
    )
    record_event(
        state,
        create_event(
            state,
            event_type="case_solved",
            description=f"The player found {MISSING_PERSON['name']}.",
            location_id=location_id,
            details={"location_id": location_id, "path": path},
            dedupe_key="case_solved",
        ),
    )
    return [*ending_lines(path), tr(NEW_GAME_PROMPT)]


def ending_lines(path: str | None) -> list[str]:
    """The ending as the story tells it, with the line for the path taken."""
    lines = [ENDING["arrival"], ENDING["greeting"]]
    if path and f"path_{path.lower()}" in ENDING:
        lines.append(ENDING[f"path_{path.lower()}"])
    lines.extend((ENDING["notebook"], ENDING["closing"], ENDING["solved"]))
    return [tr(line) for line in lines]


def _advance_story(state: GameState, action: Action) -> list[str]:
    """Python-owned story logic run after each applied action, inside its transaction."""
    if action.kind == "move":
        return _solve_case(state) if action.target == MISSING_PERSON["location"] else []
    character_id = action.target
    if action.kind not in ("talk", "inform", "confront") or character_id not in CHARACTERS:
        return []
    character = CHARACTERS[character_id]
    item = state._knowledge_base.get(action.knowledge_id or "")
    lines = []
    if item is not None and item.label in character.get("reactions", {}):
        lines.append(_quote(character_id, character["reactions"][item.label]))
    for beat_id, beat in STORY_BEATS.items():
        if (
            beat["character_id"] == character_id
            and not beat_happened(state, beat_id)
            and _beat_triggered(state, beat)
        ):
            lines.extend(_fire_beat(state, beat_id))
    # Showing evidence to the person it implicates is a confrontation too.
    if action.kind == "confront" or _is_evidence_for(character_id, item):
        lines.extend(_confrontation_lines(state, character_id))
    if action.kind == "confront" and not lines:
        lines.append(_quote(character_id, character["pressed_line"]))
    return lines


def _record_event_knowledge(
    state: GameState,
    event,
    *,
    content: str,
    kind: str,
    label: str = "",
    source_character_id: str | None = None,
    permitted_to_share: bool = True,
    player_knows: bool = False,
    learning_methods: dict[str, str] | None = None,
    corrects_knowledge_id: str | None = None,
    contradicts_knowledge_id: str | None = None,
):
    """Record one event-backed knowledge item and its explicitly evidenced learners."""
    record_event(state, event)
    knowledge = create_knowledge_item(
        state,
        event_id=event.event_id,
        content=content,
        kind=kind,
        label=label,
        source_character_id=source_character_id,
        permitted_to_share=permitted_to_share,
        corrects_knowledge_id=corrects_knowledge_id,
        contradicts_knowledge_id=contradicts_knowledge_id,
    )
    if player_knows:
        grant_player_knowledge(state, knowledge.knowledge_id)
    methods = learning_methods or {}
    for character_id in event.character_ids:
        learn_character(
            state,
            character_id=character_id,
            knowledge_id=knowledge.knowledge_id,
            event_id=event.event_id,
            learning_method=methods.get(character_id, "participated"),
        )
    for character_id in event.witness_ids:
        if character_id not in event.character_ids:
            learn_character(
                state,
                character_id=character_id,
                knowledge_id=knowledge.knowledge_id,
                event_id=event.event_id,
                learning_method=methods.get(character_id, "witnessed"),
            )
    return knowledge


def record_knowledge_event(
    state: GameState,
    event,
    *,
    content: str,
    kind: str,
    label: str = "",
    source_character_id: str | None = None,
    permitted_to_share: bool = True,
    player_knows: bool = False,
    corrects_knowledge_id: str | None = None,
    contradicts_knowledge_id: str | None = None,
) -> str:
    """Atomically record an authored event, its one knowledge item, and evidenced memories."""
    draft = _draft_world_state(state)
    item = _record_event_knowledge(
        draft,
        event,
        content=content,
        kind=kind,
        label=label,
        source_character_id=source_character_id,
        permitted_to_share=permitted_to_share,
        player_knows=player_knows,
        corrects_knowledge_id=corrects_knowledge_id,
        contradicts_knowledge_id=contradicts_knowledge_id,
    )
    _commit_world_state(state, draft)
    return item.knowledge_id


def _record_story_beat(state: GameState, beat_id: str):
    """Record one designer-written story beat on a draft; returns its claim, or None if done.

    The beat's text becomes a claim by its character: a ``story_beat`` event with
    the speaker as participant, a knowledge item the player is told, and the
    speaker's own "participated" memory. A beat that unlocks a location also
    records a one-time ``location_unlocked`` event with its path.
    """
    beat = STORY_BEATS[beat_id]
    if beat_happened(state, beat_id):
        return None
    character_id = beat["character_id"]
    character = CHARACTERS[character_id]
    event = create_event(
        state,
        event_type="story_beat",
        description=f"{character['name']}: {beat['label']}.",
        character_ids=(character_id,),
        location_id=character["location"],
        details={"beat_id": beat_id, "character_id": character_id},
        dedupe_key=f"story_beat:{beat_id}",
    )
    item = _record_event_knowledge(
        state,
        event,
        content=beat["text"],
        kind="claim",
        label=beat["label"],
        source_character_id=character_id,
        player_knows=True,
    )
    location_id = beat.get("unlocks")
    if location_id and not is_location_open(state, location_id):
        record_event(
            state,
            create_event(
                state,
                event_type="location_unlocked",
                description=f"The way to {LOCATIONS[location_id]['name']} is now known.",
                location_id=location_id,
                details={"location_id": location_id, "path": beat["path"], "beat_id": beat_id},
                dedupe_key=f"location_unlocked:{location_id}",
            ),
        )
    return item


def record_story_beat(state: GameState, beat_id: str) -> str | None:
    """Atomically record a story beat (Python-decided); returns the claim's knowledge ID."""
    draft = _draft_world_state(state)
    item = _record_story_beat(draft, beat_id)
    _commit_world_state(state, draft)
    return item.knowledge_id if item else None


def record_independent_discovery(
    state: GameState,
    *,
    character_id: str,
    location_id: str,
    clue_id: str,
    content: str,
) -> str:
    """Record a Python-authored NPC discovery and that character's specific knowledge."""
    if character_id not in CHARACTERS:
        raise ValueError("Unknown discovering character.")
    if location_id not in LOCATIONS or CHARACTERS[character_id]["location"] != location_id:
        raise ValueError("The character cannot independently discover information there.")
    draft = _draft_world_state(state)
    event = create_event(
        draft,
        event_type="clue_discovered",
        description=f"{CHARACTERS[character_id]['name']} independently discovered {clue_id}.",
        character_ids=(character_id,),
        location_id=location_id,
        details={"clue_id": clue_id, "discoverer_id": character_id},
        dedupe_key=f"character_discovery:{character_id}:{clue_id}",
    )
    record_event(draft, event)
    item = create_knowledge_item(
        draft,
        event_id=event.event_id,
        content=content,
        kind="fact",
        label=clue_id,
    )
    learn_character(
        draft,
        character_id=character_id,
        knowledge_id=item.knowledge_id,
        event_id=event.event_id,
        learning_method="independently_discovered",
    )
    _commit_world_state(state, draft)
    return item.knowledge_id


def _look_text(location_id: str, with_details: bool = True) -> str:
    location = LOCATIONS[location_id]
    parts = [f"{location['name']}: {tr(location['description'])}"]
    if with_details:
        parts.extend(tr(detail["text"]) for detail in location["details"])
    return " ".join(parts)


def generate_story_response(action: Action, validation: Validation, state: GameState) -> str:
    """Produce deterministic narrative text without changing game state."""
    if not validation.allowed:
        return tr(validation.reason)

    if action.kind == "move":
        return tr("You travel to {place}.", place=LOCATIONS[state.player_location]["name"])
    if action.kind == "talk":
        return tr(CHARACTERS[action.target]["dialogue"])
    if action.kind == "look":
        return _look_text(state.player_location)
    if action.kind == "investigate":
        location = LOCATIONS[state.player_location]
        return tr(location["clue_text"])
    if action.kind == "inform":
        item = state._knowledge_base.get(action.knowledge_id or "")
        return tr("You told {name} about {item}.", name=CHARACTERS[action.target]["name"], item=_item_shown(item))
    if action.kind == "confront":
        name = CHARACTERS[action.target]["name"]
        item = state._knowledge_base.get(action.knowledge_id or "")
        if item is None:
            return tr("You confront {name}.", name=name)
        return tr("You confront {name} with {item}.", name=name, item=_item_shown(item))
    return tr(validation.reason)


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
            if location_id in open_locations(state)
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
        # Only clues the player actually knows: saves from before Milestone 3.2
        # list discovered clues that were never received as knowledge.
        "discovered_clues": [
            clue_id for clue_id in sorted(CLUE_IDS) if _player_knows_clue(state, clue_id)
        ],
        "player_knowledge": [
            {
                "knowledge_id": item.knowledge_id,
                "label": item.label,
                "content": item.content,
                "kind": item.kind,
            }
            for item in state.knowledge_items
            if state.player_knows(item.knowledge_id) and item.permitted_to_share
        ],
    }
    mentioned_characters = _mentioned_ids(raw_text, CHARACTERS)
    normalized_text = _normalize(raw_text)
    character_interaction = bool(
        re.search(r"\b(?:talk|speak|ask|question|interview|conversation)\b", normalized_text)
        or re.search(_SHARE_PATTERN, normalized_text)
    )
    if character_interaction and len(mentioned_characters) == 1:
        character_id = next(iter(mentioned_characters))
        context["character_memory"] = {
            "character_id": character_id,
            "memories": character_memory_context(state, character_id),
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
    r"interview(?:s|ed|ing)?|look(?:s|ed|ing)?|tell(?:s|ing|told)?|"
    r"inform(?:s|ed|ing)?|share(?:s|d|ing)?|explain(?:s|ed|ing)?|"
    r"show(?:s|ed|ing|n)?|let(?:s|ting)?|confront(?:s|ed|ing)?|accus(?:e|es|ed|ing)"
)
# An explicit request to pass information to a character.
_SHARE_PATTERN = (
    r"\b(?:tell|inform|share|explain|show)\b"
    r"|\blet\s+[a-z0-9]+(?:\s+[a-z0-9]+)?\s+know\b"
)
_QUESTION_START = re.compile(
    r"^(?:what|whats|how|why|when|who|whom|whose|where|which|whether|if|suppose|supposing|"
    r"maybe|perhaps)\b"
)
_HYPOTHETICAL = re.compile(
    r"\b(?:what\s+if|if\s+(?:i|we)|(?:should|could|would|might|can|shall)\s+(?:i|we)|"
    r"(?:i|we)\s+(?:might|may|could|would(?!\s+like))|"
    r"suppose|supposing|imagine|wonder|whether|maybe|perhaps|in\s+case)\b"
)


_PERSONAL_SUBJECTS = sorted(
    {"i", "we", "you", "he", "she", "they", "anyone", "someone", "somebody", "anybody"}
    | {_normalize(alias) for character in CHARACTERS.values()
       for alias in (character["name"], *character["aliases"])},
    key=len,
    reverse=True,
)


def _word_choice(words) -> str:
    return "|".join(re.escape(word) for word in words)


# "should I ...", "does Mara ...", "is there ...": an auxiliary verb then its subject.
# "do it" and "do the search" are instructions, so do-type verbs need a personal subject.
_AUXILIARY_QUESTION = re.compile(
    r"^(?:(?:should|could|would|can|may|might|shall|will|do|does|did|have|has)\s+"
    rf"(?:{_word_choice(_PERSONAL_SUBJECTS)})"
    r"|(?:is|are|am|was|were)\s+"
    rf"(?:{_word_choice([*_PERSONAL_SUBJECTS, 'it', 'there', 'the', 'my', 'this', 'that'])}))\b"
)


def is_question_or_hypothetical(raw_text: str) -> bool:
    """Questions and hypotheticals never execute any action.

    Anything containing "?", starting with a question word or "should I / does Mara",
    or speculating ("what if", "could I", "I might", "maybe") counts.
    """
    if "?" in raw_text:
        return True
    text = _normalize(raw_text)
    return bool(
        _QUESTION_START.search(text) or _AUXILIARY_QUESTION.search(text) or _HYPOTHETICAL.search(text)
    )


def _mentions_sharing(raw_text: str) -> bool:
    return bool(re.search(_SHARE_PATTERN, _normalize(raw_text)))


NOTHING_SHARED = (
    "Nothing was shared. Information is shared only on a clear request, such as "
    f"'tell {_example_name(0)} about the {LOCATIONS[START_LOCATION]['clue_id'].split('_')[-1]}'."
)
QUESTION_REPLY = (
    "That sounds like a question, so nothing was done. To act, say it directly, "
    f"for example 'investigate' or 'go to the {_example_place()}'."
)


def _is_affirmative_share(raw_text: str) -> bool:
    """True only for a clear instruction to share, such as "tell Mara about the notice".

    Questions, hypotheticals and negations never share information.
    """
    if is_question_or_hypothetical(raw_text) or _has_negated_action_intent(raw_text):
        return False
    return _mentions_sharing(raw_text)


# Broad verb lists that say whether the player's text asked for a kind of action
# at all. They decide only whether an AI proposal may include that kind; every
# proposal is still validated against world rules.
_REQUESTED_KIND_PATTERNS = (
    ("move", r"\b(?:enter|visit|go|going|went|move|head|travel|walk|sneak|return|run|"
             r"proceed|wander|stroll|hurry|rush|climb|cross|"
             r"make\s+(?:your|my|our)\s+way|get\s+(?:into|inside|to)|take\s+me|bring\s+me)\b"),
    ("talk", r"\b(?:talk|speak|ask|question|interview|chat|greet|conversation)\b"),
    ("look", r"\b(?:look|where\s+am\s+i|status|surroundings)\b"),
    ("investigate", r"\b(?:investigate|search|examine|inspect|check|explore|look\s+for)\b"),
    ("inform", _SHARE_PATTERN),
)


def _requested_kinds(raw_text: str) -> set[str]:
    text = _normalize(raw_text)
    return {kind for kind, pattern in _REQUESTED_KIND_PATTERNS if re.search(pattern, text)}


def _unrequested_proposal_reason(raw_text: str, proposals: tuple[ActionProposal, ...]) -> str | None:
    """Explain why AI proposals go beyond what the player asked for, if they do."""
    if any(proposal.kind == "inform" for proposal in proposals) and not _is_affirmative_share(raw_text):
        # A real share phrasing is told why; anything else gets the general fallback.
        return NOTHING_SHARED if _mentions_sharing(raw_text) else GENERAL_FALLBACK
    requested = _requested_kinds(raw_text)
    if requested and any(proposal.kind not in requested for proposal in proposals):
        return (
            "That interpretation included an action you didn't ask for, so nothing was done. "
            "Please rephrase what you want to do."
        )
    return None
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


NEGATION_QUESTION = (
    "I read a negation in that request, so I haven't taken any action. "
    "Please rephrase what you want to do."
)


def _has_negated_action_intent(raw_text: str) -> bool:
    """Treat a negated action clause as uncertain and require player confirmation.

    Negation applies conservatively across coordinated actions in the same clause,
    so "do not enter ... and search" cannot fall through as a positive sequence.
    Sentence boundaries limit that scope; if any clause is negated, the whole request
    is held for clarification rather than partially executed.
    """
    clauses = re.split(r"[.!?;\n]+", raw_text)
    return any(
        (_NEGATION.search(clause) and _ACTION_WORD.search(clause)) or has_negated_request(clause)
        for clause in clauses
    )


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
    intents.extend(
        (match.start(), "inform")
        for match in re.finditer(_SHARE_PATTERN, text)
    )
    intents.extend(
        (match.start(), "confront")
        for match in re.finditer(r"\b(?:confront|accuse)\b", text)
    )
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
    clauses = re.split(r"\b(?:and|or|then|before|after|but|while)\b", text)
    return any(
        (
            bool(re.search(_FALLBACK_ACTION_PATTERNS[0][1], clause))
            and len(_mentioned_ids(clause, LOCATIONS)) > 1
        )
        or (
            bool(re.search(_FALLBACK_ACTION_PATTERNS[2][1], clause))
            and len(_mentioned_ids(clause, CHARACTERS)) > 1
        )
        or (
            bool(re.search(_SHARE_PATTERN, clause))
            and len(_mentioned_ids(clause, CHARACTERS)) > 1
        )
        for clause in clauses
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


def _information_fallback(
    raw_text: str, state: GameState, clarification: str | None = None
) -> tuple[ActionProposal, ...] | str:
    """Resolve an explicit tell/share request when recipient and item are unique.

    A partial item name ("the notice") matches when it fits exactly one known item.
    Returns a "which one?" question when it fits several; a follow-up answer in
    ``clarification`` can then pick among those.
    """
    normalized = _normalize(raw_text)
    if not _is_affirmative_share(raw_text):
        return ()
    if any(kind != "inform" for kind in _action_intent_kinds(raw_text)):
        return ()
    characters = _mentioned_ids(raw_text, CHARACTERS)
    if len(characters) != 1:
        return ()
    recipient = next(iter(characters))
    known = _known_shareable_items(state)
    matching_items = []
    for item in known:
        names = {item.knowledge_id.replace("_", " ").replace(":", " ")}
        if item.label:
            names.add(item.label.replace("_", " ").replace(":", " "))
        if any(
            re.search(rf"(?<![a-z0-9]){re.escape(name)}(?![a-z0-9])", normalized)
            for name in names if name
        ):
            matching_items.append(item)
    if not matching_items:
        phrase = _share_item_phrase(raw_text)
        matching_items = _best_matching_items(phrase, known) if phrase else []
    if len(matching_items) > 1 and clarification:
        matching_items = _best_matching_items(clarification, matching_items) or matching_items
    if len(matching_items) == 1:
        return (ActionProposal("inform", recipient, matching_items[0].knowledge_id),)
    if len(matching_items) > 1:
        names = [_item_shown(item) for item in matching_items]
        return tr("Which do you mean: {names} or {last}?", names=", ".join(names[:-1]), last=names[-1])
    return ()


def _resolve_confront_item(
    raw_text: str, action: Action, state: GameState, clarification: str | None
) -> Action | ActionRecord:
    """Attach the evidence named in "confront X with Y", or answer why it can't be."""
    phrase = _confront_item_phrase(raw_text)
    if phrase is None:
        return action
    matches = _best_matching_items(phrase, _known_shareable_items(state))
    if len(matches) > 1 and clarification:
        matches = _best_matching_items(clarification, matches) or matches
    if not matches:
        answer = tr("You don't know anything about {item} yet.", item=phrase)
        return _record_interpretation(
            raw_text, Action(raw_text, "confront", action.target), Validation(False, answer), answer, state
        )
    if len(matches) > 1:
        names = [_item_shown(item) for item in matches]
        return _clarification_record(
            raw_text, state, tr("Which do you mean: {names} or {last}?", names=", ".join(names[:-1]), last=names[-1])
        )
    return Action(raw_text, "confront", action.target, matches[0].knowledge_id)


def _model_question_record(
    raw_text: str, state: GameState, question: str, clarification: str | None = None
) -> ActionRecord:
    """Show a model-written question only if it asks something the player didn't just say.

    An echoed question is replaced by a deterministic message and recorded as a
    plain rejection, not a clarification, so it cannot hold a follow-up.
    """
    if _is_echo(question, raw_text, clarification):
        return _record_interpretation(
            raw_text,
            Action(raw_text, "unknown"),
            Validation(False, "The interpretation only repeated the request."),
            GENERAL_FALLBACK,
            state,
        )
    return _clarification_record(raw_text, state, question)


def _clarification_record(raw_text: str, state: GameState, question: str) -> ActionRecord:
    action = Action(raw_text, "clarification")
    validation = Validation(False, "Clarification required; no world state was changed.")
    return _record_interpretation(raw_text, action, validation, question, state)


def _apply_proposals(raw_text: str, proposals: tuple[ActionProposal, ...], state: GameState) -> ActionRecord:
    if len(proposals) > 1:
        return _apply_sequence(raw_text, proposals, state)
    proposal = proposals[0]
    return _apply_interpretation(
        raw_text,
        Action(raw_text, proposal.kind, proposal.target, proposal.knowledge_id),
        state,
    )


def _record_interpretation(
    raw_text: str,
    action: Action,
    validation: Validation,
    response: str,
    state: GameState,
    draft: GameState | None = None,
) -> ActionRecord:
    """Stage the action record on ``draft`` (or a fresh one) and commit everything together."""
    typed = _TYPED_TEXT.get()
    interpreted = None
    if typed is not None and typed != raw_text:
        raw_text, interpreted = typed, raw_text
    record = ActionRecord(
        raw_text=raw_text,
        interpreted_text=interpreted,
        kind=action.kind,
        target=action.target,
        accepted=validation.allowed,
        reason=validation.reason,
        # A fixed message arrives in English; composed ones are already translated.
        response=tr(response),
        knowledge_id=action.knowledge_id,
    )
    staged = draft if draft is not None else _draft_world_state(state)
    record_action(staged, record)
    _commit_world_state(state, staged)
    return record


def _statement_known(state: GameState, character_id: str) -> bool:
    label = f"{CHARACTERS[character_id]['name']}'s statement"
    return any(
        item.kind == "claim" and item.source_character_id == character_id
        and item.label == label and state.player_knows(item.knowledge_id)
        for item in state.knowledge_items
    )


def _apply_interpretation(
    raw_text: str, action: Action, state: GameState, ai_manager: AIManager | None = None
) -> ActionRecord:
    action = _canonicalize_action(action)
    validation = validate_action(action, state)
    draft = _draft_world_state(state)
    repeat_talk = (
        validation.allowed and action.kind == "talk" and _statement_known(state, action.target)
    )
    story_lines = _apply_validated_action(action, draft) if validation.allowed else []
    if repeat_talk:
        # The statement was already heard. A story beat speaks for itself; otherwise
        # the character answers with a validated AI line or a designer line.
        lines = story_lines or [character_line(raw_text, action.target, draft, ai_manager).line]
        response = "\n".join(lines)
    else:
        response = "\n".join((generate_story_response(action, validation, draft), *story_lines))
    record_text = raw_text
    if action.raw_text != raw_text:
        record_text = action.raw_text
    return _record_interpretation(record_text, action, validation, response, state, draft)


def _apply_sequence(
    raw_text: str, proposed_actions: tuple, state: GameState, failure_prefix: str = ""
) -> ActionRecord:
    """Validate ordered steps against a draft state, then commit them atomically."""
    draft = _draft_world_state(state)
    responses = []
    for proposal in proposed_actions:
        action = _canonicalize_action(
            Action(raw_text, proposal.kind, proposal.target, proposal.knowledge_id)
        )
        validation = validate_action(action, draft)
        if not validation.allowed:
            sequence_action = Action(raw_text, "sequence")
            return _record_interpretation(
                raw_text, sequence_action, validation, failure_prefix + tr(validation.reason), state
            )
        story_lines = _apply_validated_action(action, draft)
        responses.append(generate_story_response(action, validation, draft))
        responses.extend(story_lines)

    sequence_action = Action(raw_text, "sequence")
    validation = Validation(True, "Every proposed step passed world-rule validation.")
    return _record_interpretation(
        raw_text, sequence_action, validation, "\n".join(responses), state, draft
    )


def _draft_world_state(state: GameState) -> GameState:
    return state._draft()


def _commit_world_state(state: GameState, draft: GameState) -> None:
    """Commit a fully staged draft: world, events, knowledge, memories and history."""
    state._commit_world_from(draft)


# What the player typed for the input being processed. Records keep it as raw_text;
# a corrected wording the game acted on is kept separately as interpreted_text.
_TYPED_TEXT: ContextVar[str | None] = ContextVar("typed_text", default=None)


def process_action(
    raw_text: str,
    state: GameState,
    ai_manager: AIManager | None = None,
    clarification: str | None = None,
) -> ActionRecord:
    """Interpret, validate, apply only allowed actions, and record every attempt."""
    if _TYPED_TEXT.get() is not None:
        # A corrected input processed again ("Did you mean Mara Vale?" -> yes):
        # the outer call already knows what the player typed.
        return _process_action(raw_text, state, ai_manager, clarification)
    token = _TYPED_TEXT.set(raw_text)
    try:
        return _process_action(raw_text, state, ai_manager, clarification)
    finally:
        _TYPED_TEXT.reset(token)


# Actions a game screen may send from a click instead of typed text.
CLICK_KINDS = ("move", "look", "investigate", "talk")


class InvalidClick(ValueError):
    """A click names an unknown action, or a place or person the player can't name."""


def check_click(kind: str, target: str | None, state: GameState, via: str = "click") -> None:
    """Reject a malformed click before anything is recorded.

    Only shape is checked here: an unknown kind or ID, or a locked place, which
    is refused as unknown so its existence is never confirmed. Whether the action
    is possible (a route, a person being here) is decided by validate_action.
    """
    if kind not in CLICK_KINDS:
        raise InvalidClick(f"Unknown action {kind!r}.")
    if via not in CLICK_SOURCES:
        raise InvalidClick(f"Unknown action source {via!r}.")
    if kind == "move":
        if not isinstance(target, str) or target not in open_locations(state):
            raise InvalidClick("Unknown location.")
    elif kind == "talk":
        if not isinstance(target, str) or target not in CHARACTERS:
            raise InvalidClick("Unknown character.")
    elif target is not None:
        raise InvalidClick(f"The {kind} action takes no target.")


def click_wording(kind: str, target: str | None) -> str:
    """The plain command a click stands for, built from content names only."""
    if kind == "move":
        return f"go to {LOCATIONS[target]['name']}"
    if kind == "talk":
        return f"talk to {CHARACTERS[target]['name']}"
    return "look around" if kind == "look" else "investigate"


CLICK_PREFIX = "[click] "
# How a screen action was made: clicked, walked into (crossing into the next
# place), or used with the interact key. Recorded so the history stays honest.
CLICK_SOURCES = ("click", "walk", "interact")


def process_click(
    kind: str,
    target: str | None,
    state: GameState,
    ai_manager: AIManager | None = None,
    via: str = "click",
) -> ActionRecord:
    """Apply a screen action through the same validation and commit path as typed commands.

    The history records the action itself ("[walk] go to North Clinic") as raw
    input, never words the player didn't type; the command it stands for is kept
    as interpreted_text. Raises InvalidClick, with nothing recorded, for a bad action.
    """
    check_click(kind, target, state, via)
    wording = click_wording(kind, target)
    return _apply_structured(f"[{via}] {wording}", Action(wording, kind, target), state, ai_manager)


def _apply_structured(
    typed: str, action: Action, state: GameState, ai_manager: AIManager | None
) -> ActionRecord:
    """Apply a screen's structured action on the engine's validated path.

    ``typed`` is what the history keeps as raw input; the action's wording, when
    different, is kept as interpreted_text. A solved case refuses everything.
    """
    token = _TYPED_TEXT.set(typed)
    try:
        if case_solved(state):
            return _record_interpretation(
                action.raw_text,
                Action(action.raw_text, "unknown"),
                Validation(False, "The case is solved."),
                CASE_SOLVED_REPLY,
                state,
            )
        return _apply_interpretation(action.raw_text, action, state, ai_manager)
    finally:
        _TYPED_TEXT.reset(token)


def check_speech(character_id: str, text: str) -> None:
    if not isinstance(character_id, str) or character_id not in CHARACTERS:
        raise InvalidClick("Unknown character.")
    if not isinstance(text, str) or not text.strip():
        raise InvalidClick("Say something first.")


def process_speech(
    character_id: str, text: str, state: GameState, ai_manager: AIManager | None = None
) -> ActionRecord:
    """A line typed to one character in a dialogue box.

    The same path as "Sami, what did you hear?": a conversation with that person,
    validated as a talk (they must be here), its tone read from the words, and any
    AI line checked before it is shown. The history keeps the line exactly as typed.
    Raises InvalidClick, with nothing recorded, for an unknown person or empty text.
    """
    check_speech(character_id, text)
    text = text.strip()
    return _apply_structured(text, Action(text, "talk", character_id), state, ai_manager)


def show_items(state: GameState) -> list:
    """What the player could show someone: shareable knowledge, one entry per name."""
    items = {}
    for item in _known_shareable_items(state):
        items.setdefault(item.label or item.knowledge_id, item)
    return list(items.values())


def item_display_name(item) -> str:
    """How a notebook entry is named: "the clinic log" becomes "Clinic log"."""
    name = _item_name(item) if item.label else "Information"
    return tr(name[0].upper() + name[1:])


def check_show(character_id: str, item_id: str, state: GameState):
    if not isinstance(character_id, str) or character_id not in CHARACTERS:
        raise InvalidClick("Unknown character.")
    item = None
    if isinstance(item_id, str):
        item = next((i for i in show_items(state) if i.knowledge_id == item_id), None)
    if item is None:
        raise InvalidClick("Unknown notebook entry.")
    return item


def process_show(
    character_id: str, item_id: str, state: GameState, ai_manager: AIManager | None = None
) -> ActionRecord:
    """Show a notebook entry to a character: the same inform action as typed
    "tell Mara about the signal", with the same validation, reactions and beats.

    The history records the click ("[click] show the signal to Mara Vale").
    Raises InvalidClick, with nothing recorded, for an unknown person or an entry
    the player doesn't know.
    """
    item = check_show(character_id, item_id, state)
    wording = f"tell {CHARACTERS[character_id]['name']} about {_item_reference(item)}"
    typed = f"{CLICK_PREFIX}show {_item_reference(item)} to {CHARACTERS[character_id]['name']}"
    action = Action(wording, "inform", character_id, item.knowledge_id)
    return _apply_structured(typed, action, state, ai_manager)


def _process_action(
    raw_text: str,
    state: GameState,
    ai_manager: AIManager | None = None,
    clarification: str | None = None,
) -> ActionRecord:
    if not raw_text.strip() or classify_control_word(raw_text) is not None:
        # Blank input and control words are never sent to the AI. The input loop
        # handles them first; this guard covers any other caller.
        return _record_interpretation(
            raw_text,
            Action(raw_text, "unknown"),
            Validation(False, "Empty input or a control word; nothing to do."),
            "There's nothing to do.",
            state,
        )

    if case_solved(state):
        # The story is over; nothing else can change the world.
        return _record_interpretation(
            raw_text,
            Action(raw_text, "unknown"),
            Validation(False, "The case is solved."),
            CASE_SOLVED_REPLY,
            state,
        )

    raw_text = _correct_verb_typo(raw_text)

    name_typo = _name_typo_record(raw_text, state, ai_manager, clarification)
    if name_typo is not None:
        return name_typo

    place_typo = _place_typo_record(raw_text, state, ai_manager, clarification)
    if place_typo is not None:
        return place_typo

    if is_everyone_question(raw_text):
        return _record_interpretation(
            raw_text,
            Action(raw_text, "where"),
            Validation(True, "Location information only; no world state was changed."),
            _everyone_answer(state),
            state,
        )

    addressed = _addressed_character(raw_text)
    if addressed is not None and clarification is None:
        # Words spoken to a character are conversation, even as a question: the
        # only effect is talking to that person, so the question rule (which keeps
        # commands phrased as questions from acting) does not block them.
        return _apply_interpretation(raw_text, Action(raw_text, "talk", addressed), state, ai_manager)

    if is_route_question(raw_text):
        target, answer = _route_answer(raw_text, state)
        return _record_interpretation(
            raw_text,
            Action(raw_text, "route", target),
            Validation(True, "Route information only; no world state was changed."),
            answer,
            state,
        )

    if is_character_location_question(raw_text):
        character_id, answer = _character_location_reply(raw_text, state)
        return _record_interpretation(
            raw_text,
            Action(raw_text, "where", character_id),
            Validation(True, "Location information only; no world state was changed."),
            answer,
            state,
        )

    if _has_negated_action_intent(raw_text):
        return _clarification_record(raw_text, state, NEGATION_QUESTION)

    unknown_item = _unknown_share_item(raw_text, state)
    if unknown_item is not None:
        # Deterministic, whether the request was affirmative or a "what if".
        answer = tr("You don't know anything about {item} yet.", item=unknown_item)
        return _record_interpretation(
            raw_text, Action(raw_text, "inform"), Validation(False, answer), answer, state
        )

    if is_question_or_hypothetical(raw_text) or (
        clarification is not None and is_question_or_hypothetical(clarification)
    ):
        # Questions and hypotheticals never execute an action of any kind, on any
        # path. "Where am I?" still describes the place, but notices no details:
        # looking around can record a discovery, and a question must not.
        if clarification is None and interpret_action(raw_text).kind == "look":
            description = _look_text(state.player_location, with_details=False)
            return _record_interpretation(
                raw_text,
                Action(raw_text, "look"),
                Validation(True, "Description only; no world state was changed."),
                description,
                state,
            )
        reply = NOTHING_SHARED if _mentions_sharing(raw_text) else QUESTION_REPLY
        return _record_interpretation(
            raw_text, Action(raw_text, "unknown"), Validation(False, reply), reply, state
        )

    moves = _move_sequence(raw_text)
    if moves:
        # Deterministic: each step is validated against the draft, all or nothing.
        # A failed step names where the route breaks, which may be a later stop.
        return _apply_sequence(raw_text, moves, state, failure_prefix=tr("You haven't moved.") + " ")

    information_fallback = _information_fallback(raw_text, state, clarification)
    if isinstance(information_fallback, str):
        return _clarification_record(raw_text, state, information_fallback)
    if information_fallback:
        return _apply_proposals(raw_text, information_fallback, state)

    action = interpret_action(raw_text)
    if action.kind == "confront":
        resolved = _resolve_confront_item(raw_text, action, state, clarification)
        if isinstance(resolved, ActionRecord):
            return resolved
        action = resolved
    information_intent = bool(re.search(_SHARE_PATTERN, _normalize(raw_text)))
    if action.kind != "unknown" and (
        len(_action_intent_kinds(raw_text)) > 1 or information_intent
    ):
        # Don't let the single-step parser consume the first part of a compound request.
        action = Action(raw_text, "unknown")
    if action.kind != "unknown":
        return _apply_interpretation(raw_text, action, state, ai_manager)

    result = None
    if ai_manager is not None:
        try:
            result = ai_manager.interpret(_ai_request(raw_text, state, clarification))
        except AIUnavailableError:
            result = None

    fallback = _natural_language_fallback(raw_text)
    if result is not None and any(p.kind == "inform" for p in result.actions) and not _is_affirmative_share(raw_text):
        # Whatever status the model reports, a share the player did not clearly
        # request is refused plainly rather than echoed back.
        reason = _unrequested_proposal_reason(raw_text, result.actions)
        kind = "inform" if _mentions_sharing(raw_text) else "unknown"
        return _record_interpretation(
            raw_text, Action(raw_text, kind), Validation(False, reason), reason, state
        )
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
            return _model_question_record(raw_text, state, question, clarification)
        if fallback:
            return _apply_proposals(raw_text, fallback, state)
        return _apply_interpretation(raw_text, action, state)

    if result.status == "clarification":
        if result.actions and fallback and result.actions == fallback:
            return _apply_proposals(raw_text, fallback, state)
        if result.question.strip():
            return _model_question_record(raw_text, state, result.question, clarification)
        if fallback and not result.actions:
            return _apply_proposals(raw_text, fallback, state)
        return _clarification_record(
            raw_text, state, "I couldn't resolve every part of that request. Please clarify what you want to do."
        )

    if result.status == "action":
        proposals = result.actions or (ActionProposal(result.kind, result.target),)
        unrequested = _unrequested_proposal_reason(raw_text, proposals)
        if unrequested is not None:
            # Python, not the model, decides what the player asked for. This is a
            # plain rejection, not a clarification, so it cannot start a loop.
            kind = "inform" if any(p.kind == "inform" for p in proposals) else "unknown"
            return _record_interpretation(
                raw_text, Action(raw_text, kind), Validation(False, unrequested), unrequested, state
            )
        if result.question.strip():
            if fallback and proposals == fallback:
                return _apply_proposals(raw_text, fallback, state)
            return _model_question_record(raw_text, state, result.question, clarification)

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

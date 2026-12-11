"""Immutable knowledge items and character-specific append-only memory."""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal, Mapping
from uuid import uuid4

from game.content import CHARACTERS, LOCATIONS

# Clues found by investigating, and details noticed by looking around.
CLUE_IDS = frozenset(
    {location["clue_id"] for location in LOCATIONS.values() if location["clue_id"]}
    | {detail["id"] for location in LOCATIONS.values() for detail in location["details"]}
)

LearningMethod = Literal["witnessed", "participated", "informed", "independently_discovered"]
KnowledgeKind = Literal["fact", "claim"]
LEARNING_METHODS = frozenset(
    {"witnessed", "participated", "informed", "independently_discovered"}
)
KNOWLEDGE_KINDS = frozenset({"fact", "claim"})


@dataclass(frozen=True)
class KnowledgeItem:
    """One individually addressable fact or attributed claim, sourced to an event."""

    knowledge_id: str
    event_id: str
    content: str
    kind: KnowledgeKind
    label: str = ""
    permitted_to_share: bool = True
    source_character_id: str | None = None
    corrects_knowledge_id: str | None = None
    contradicts_knowledge_id: str | None = None

    def __post_init__(self) -> None:
        for name in ("knowledge_id", "event_id", "content"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} cannot be empty.")
        if self.kind not in KNOWLEDGE_KINDS:
            raise ValueError("Knowledge kind must be 'fact' or 'claim'.")
        if not isinstance(self.label, str):
            raise ValueError("Knowledge label must be text.")
        if type(self.permitted_to_share) is not bool:
            raise ValueError("permitted_to_share must be a boolean.")
        if self.source_character_id is not None and self.source_character_id not in CHARACTERS:
            raise ValueError("Unknown knowledge source character.")
        for related_id in (self.corrects_knowledge_id, self.contradicts_knowledge_id):
            if related_id is not None and (not isinstance(related_id, str) or not related_id.strip()):
                raise ValueError("Related knowledge IDs must be non-empty strings.")
        if self.corrects_knowledge_id == self.knowledge_id or self.contradicts_knowledge_id == self.knowledge_id:
            raise ValueError("Knowledge cannot correct or contradict itself.")

    def to_dict(self) -> dict:
        return {
            "knowledge_id": self.knowledge_id,
            "event_id": self.event_id,
            "content": self.content,
            "kind": self.kind,
            "label": self.label,
            "permitted_to_share": self.permitted_to_share,
            "source_character_id": self.source_character_id,
            "corrects_knowledge_id": self.corrects_knowledge_id,
            "contradicts_knowledge_id": self.contradicts_knowledge_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "KnowledgeItem":
        return cls(**data)


_NON_KNOWLEDGE_EVENTS = frozenset(
    {"player_moved", "information_shared", "location_unlocked", "case_solved"}
)


def check_knowledge_source(item: KnowledgeItem, event) -> None:
    """Require the source event to be one that can produce this knowledge item.

    ``event`` is the GameEvent named by ``item.event_id``, or None.
    """
    if event is None or event.event_id != item.event_id:
        raise ValueError(f"Unknown source event: {item.event_id}")
    event_type = event.event_type
    if event_type in _NON_KNOWLEDGE_EVENTS:
        raise ValueError(f"A {event_type} event cannot be the source of knowledge.")
    if event_type == "clue_discovered" and (
        item.kind != "fact" or item.label != event.details.get("clue_id")
    ):
        raise ValueError("A clue discovery event supports only the fact for that clue.")
    if item.label in CLUE_IDS and (
        event_type != "clue_discovered" or event.details.get("clue_id") != item.label
    ):
        raise ValueError(f"Clue {item.label} must come from its discovery event.")
    if event_type == "character_conversation" and (
        item.kind != "claim" or item.source_character_id not in event.character_ids
    ):
        raise ValueError("A conversation supports only a claim by a character who took part.")
    if event_type == "story_beat" and (
        item.kind != "claim" or item.source_character_id not in event.character_ids
    ):
        raise ValueError("A story beat supports only a claim by the character who spoke it.")
    if item.corrects_knowledge_id is not None and event_type != "information_corrected":
        raise ValueError("A correction must come from an information_corrected event.")


class KnowledgeBase:
    """Append-only registry of event-backed, individually shareable knowledge."""

    def __init__(self, items: tuple[KnowledgeItem, ...] | list[KnowledgeItem] = ()) -> None:
        self._items: tuple[KnowledgeItem, ...] = ()
        for item in items:
            self.append(item)

    def snapshot(self) -> tuple[KnowledgeItem, ...]:
        return self._items

    def get(self, knowledge_id: str) -> KnowledgeItem | None:
        return next((item for item in self._items if item.knowledge_id == knowledge_id), None)

    def for_event(self, event_id: str) -> tuple[KnowledgeItem, ...]:
        return tuple(item for item in self._items if item.event_id == event_id)

    def append(self, item: KnowledgeItem, events: Mapping[str, Any] | None = None) -> None:
        if not isinstance(item, KnowledgeItem):
            raise TypeError("Only validated KnowledgeItem records can be appended.")
        if any(existing.knowledge_id == item.knowledge_id for existing in self._items):
            raise ValueError(f"Duplicate knowledge ID: {item.knowledge_id}")
        self.validate_item(item, events)
        self._items = (*self._items, item)

    def validate_item(self, item: KnowledgeItem, events: Mapping[str, Any] | None = None) -> None:
        """Check related links and, given the event records, that the source event supports the item."""
        if events is not None:
            check_knowledge_source(item, events.get(item.event_id))
        for related_id in (item.corrects_knowledge_id, item.contradicts_knowledge_id):
            if related_id is not None and self.get(related_id) is None:
                raise ValueError(f"Unknown related knowledge item: {related_id}")

    def copy(self) -> "KnowledgeBase":
        return KnowledgeBase(self._items)

    def to_list(self) -> list[dict]:
        return [item.to_dict() for item in self._items]


@dataclass(frozen=True)
class CharacterMemory:
    """A character's immutable record of learning one specific knowledge item."""

    memory_id: str
    character_id: str
    knowledge_id: str
    event_id: str
    source_event_id: str
    learning_method: LearningMethod
    learned_at: datetime
    source_actor_id: str | None = None

    def __post_init__(self) -> None:
        for name in ("memory_id", "character_id", "knowledge_id", "event_id", "source_event_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} cannot be empty.")
        if self.character_id not in CHARACTERS:
            raise ValueError(f"Unknown memory character: {self.character_id}")
        if self.learning_method not in LEARNING_METHODS:
            raise ValueError(f"Unsupported learning method: {self.learning_method}")
        if self.source_actor_id is not None and self.source_actor_id not in ({"player"} | CHARACTERS.keys()):
            raise ValueError("Unknown memory source actor.")
        if self.learning_method == "informed" and self.source_actor_id is None:
            raise ValueError("Informed memories require a source actor.")
        if (
            not isinstance(self.learned_at, datetime)
            or self.learned_at.tzinfo is None
            or self.learned_at.utcoffset() is None
        ):
            raise ValueError("Memory timestamp must be timezone-aware.")
        object.__setattr__(self, "learned_at", self.learned_at.astimezone(timezone.utc))

    @classmethod
    def create(
        cls,
        *,
        character_id: str,
        knowledge_id: str,
        event_id: str,
        source_event_id: str,
        learning_method: LearningMethod,
        source_actor_id: str | None = None,
        learned_at: datetime | None = None,
    ) -> "CharacterMemory":
        return cls(
            memory_id=str(uuid4()),
            character_id=character_id,
            knowledge_id=knowledge_id,
            event_id=event_id,
            source_event_id=source_event_id,
            learning_method=learning_method,
            learned_at=learned_at or datetime.now(timezone.utc),
            source_actor_id=source_actor_id,
        )

    def to_dict(self) -> dict:
        return {
            "memory_id": self.memory_id,
            "character_id": self.character_id,
            "knowledge_id": self.knowledge_id,
            "event_id": self.event_id,
            "source_event_id": self.source_event_id,
            "learning_method": self.learning_method,
            "learned_at": self.learned_at.isoformat(),
            "source_actor_id": self.source_actor_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "CharacterMemory":
        values = dict(data)
        values["learned_at"] = datetime.fromisoformat(values["learned_at"])
        return cls(**values)


def check_memory_provenance(memory: "CharacterMemory", item: KnowledgeItem | None, event) -> None:
    """Require the actual event record to show how the character learned the item.

    ``event`` is the GameEvent the memory says it was learned at, or None.
    """
    if item is None or item.event_id != memory.source_event_id:
        raise ValueError("Memory does not reference its knowledge source event.")
    if event is None or event.event_id != memory.event_id:
        raise ValueError(f"Unknown memory learning event: {memory.event_id}")
    character_id = memory.character_id
    if memory.learning_method != "informed" and memory.event_id != item.event_id:
        # Witnessing, taking part or discovering teaches only what that event produced.
        raise ValueError("Memory learning event is not the knowledge item's source event.")
    if memory.learning_method == "witnessed" and character_id not in event.witness_ids:
        raise ValueError("Witnessed memory requires the character to be an explicit witness.")
    if memory.learning_method == "participated" and character_id not in event.character_ids:
        raise ValueError("Participated memory requires the character to be an explicit participant.")
    if memory.learning_method == "informed" and (
        event.event_type != "information_shared"
        or character_id not in event.knowledge_recipients
        or event.details.get("knowledge_id") != memory.knowledge_id
        or event.details.get("speaker_id") != memory.source_actor_id
    ):
        raise ValueError("Informed memory requires a matching information-sharing event.")
    if memory.learning_method == "independently_discovered" and (
        event.event_type != "clue_discovered"
        or event.details.get("discoverer_id") != character_id
    ):
        raise ValueError("Independent discovery requires a matching discovery event.")


class CharacterMemoryStore:
    """Append-only ledgers with isolated, immutable snapshots per character.

    Every public way to add a memory checks its provenance against the actual
    event record: append() for new memories and from_dict() for saved ones.
    """

    def __init__(self) -> None:
        self._ledgers: dict[str, tuple[CharacterMemory, ...]] = {
            character_id: () for character_id in CHARACTERS
        }

    def for_character(self, character_id: str) -> tuple[CharacterMemory, ...]:
        if character_id not in CHARACTERS:
            raise ValueError(f"Unknown character: {character_id}")
        return self._ledgers[character_id]

    def _append_structural(self, memory: CharacterMemory) -> None:
        if not isinstance(memory, CharacterMemory):
            raise TypeError("Only validated CharacterMemory records can be appended.")
        ledger = self.for_character(memory.character_id)
        if any(item.memory_id == memory.memory_id for items in self._ledgers.values() for item in items):
            raise ValueError(f"Duplicate memory ID: {memory.memory_id}")
        if any(item.knowledge_id == memory.knowledge_id for item in ledger):
            raise ValueError(f"Duplicate memory for knowledge item: {memory.knowledge_id}")
        self._ledgers[memory.character_id] = (*ledger, memory)

    def append(
        self,
        memory: CharacterMemory,
        *,
        knowledge: KnowledgeBase,
        events: Mapping[str, Any],
    ) -> None:
        """Add one memory after checking it against its knowledge item and event record."""
        if not isinstance(memory, CharacterMemory):
            raise TypeError("Only validated CharacterMemory records can be appended.")
        check_memory_provenance(
            memory, knowledge.get(memory.knowledge_id), events.get(memory.event_id)
        )
        self._append_structural(memory)

    def copy(self) -> "CharacterMemoryStore":
        # The ledgers were checked when appended; a copy shares the immutable records.
        duplicate = CharacterMemoryStore()
        duplicate._ledgers = dict(self._ledgers)
        return duplicate

    def to_dict(self) -> dict[str, list[dict]]:
        return {
            character_id: [memory.to_dict() for memory in memories]
            for character_id, memories in self._ledgers.items()
        }

    @classmethod
    def from_dict(
        cls,
        data: dict,
        *,
        knowledge: KnowledgeBase,
        events: Mapping[str, Any],
    ) -> "CharacterMemoryStore":
        """Rebuild saved ledgers, checking every memory like a new append."""
        if set(data) - CHARACTERS.keys():
            raise ValueError("Character memory store contains an unknown character.")
        store = cls()
        for character_id, memories in data.items():
            for record in memories:
                memory = CharacterMemory.from_dict(record)
                if memory.character_id != character_id:
                    raise ValueError("Memory is stored under the wrong character ledger.")
                store.append(memory, knowledge=knowledge, events=events)
        return store

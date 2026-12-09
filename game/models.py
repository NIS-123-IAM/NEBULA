"""Small data structures shared by the game modules."""

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from types import MappingProxyType
from typing import Any, Mapping

from game.knowledge import CharacterMemoryStore, KnowledgeBase, KnowledgeItem

SUPPORTED_EVENT_TYPES = frozenset(
    {
        "player_moved", "character_conversation", "clue_discovered", "event_completed",
        "information_shared", "information_corrected",
    }
)

def _freeze_json(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze_json(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze_json(item) for item in value)
    return value


def _thaw_json(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw_json(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw_json(item) for item in value]
    return value


class DuplicateEventError(ValueError):
    """Raised when an event ID, sequence, or one-time dedupe key is reused."""


@dataclass(frozen=True)
class GameEvent:
    """Immutable, Python-authored record of a validated world event."""

    event_id: str
    sequence_number: int
    event_type: str
    description: str
    occurred_at: datetime
    character_ids: tuple[str, ...] = ()
    location_id: str | None = None
    witness_ids: tuple[str, ...] = ()
    knowledge_recipients: tuple[str, ...] = ()
    details: Mapping[str, Any] = field(default_factory=dict)
    dedupe_key: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.event_id, str) or not self.event_id.strip():
            raise ValueError("Event ID cannot be empty.")
        if (
            isinstance(self.sequence_number, bool)
            or not isinstance(self.sequence_number, int)
            or self.sequence_number < 1
        ):
            raise ValueError("Event sequence number must be a positive integer.")
        if (
            not isinstance(self.event_type, str)
            or self.event_type not in SUPPORTED_EVENT_TYPES
            or not isinstance(self.description, str)
            or not self.description.strip()
        ):
            raise ValueError("Event type and description cannot be empty.")
        timestamp = self.occurred_at
        if (
            not isinstance(timestamp, datetime)
            or timestamp.tzinfo is None
            or timestamp.utcoffset() is None
        ):
            raise ValueError("Event timestamp must be timezone-aware.")
        object.__setattr__(self, "occurred_at", timestamp.astimezone(timezone.utc))

        for field_name in ("character_ids", "witness_ids", "knowledge_recipients"):
            values = tuple(getattr(self, field_name))
            if any(not isinstance(value, str) or not value for value in values):
                raise ValueError(f"{field_name} must contain non-empty string IDs.")
            if len(set(values)) != len(values):
                raise ValueError(f"{field_name} cannot contain duplicate IDs.")
            object.__setattr__(self, field_name, values)
        if self.location_id is not None and not self.location_id:
            raise ValueError("Location ID must be non-empty when provided.")
        if self.dedupe_key is not None and not self.dedupe_key.strip():
            raise ValueError("Dedupe key must be non-empty when provided.")
        if not isinstance(self.details, Mapping):
            raise TypeError("Event details must be a JSON object.")
        # JSON round-tripping both validates supported values and detaches nested
        # caller-owned dictionaries/lists before the immutable view is created.
        details_copy = json.loads(json.dumps(_thaw_json(self.details), allow_nan=False))
        object.__setattr__(self, "details", _freeze_json(details_copy))

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "sequence_number": self.sequence_number,
            "event_type": self.event_type,
            "description": self.description,
            "occurred_at": self.occurred_at.isoformat(),
            "character_ids": list(self.character_ids),
            "location_id": self.location_id,
            "witness_ids": list(self.witness_ids),
            "knowledge_recipients": list(self.knowledge_recipients),
            "details": _thaw_json(self.details),
            "dedupe_key": self.dedupe_key,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GameEvent":
        return cls(
            event_id=data["event_id"],
            sequence_number=data["sequence_number"],
            event_type=data["event_type"],
            description=data["description"],
            occurred_at=datetime.fromisoformat(data["occurred_at"]),
            character_ids=tuple(data.get("character_ids", ())),
            location_id=data.get("location_id"),
            witness_ids=tuple(data.get("witness_ids", ())),
            knowledge_recipients=tuple(data.get("knowledge_recipients", ())),
            details=data.get("details", {}),
            dedupe_key=data.get("dedupe_key"),
        )


class EventHistory:
    """Append-only event log with immutable snapshots and read-only filters."""

    def __init__(self, events: tuple[GameEvent, ...] | list[GameEvent] = ()) -> None:
        self._events: tuple[GameEvent, ...] = ()
        for event in events:
            self.append(event)

    @property
    def next_sequence_number(self) -> int:
        return self._events[-1].sequence_number + 1 if self._events else 1

    def append(self, event: GameEvent) -> None:
        if not isinstance(event, GameEvent):
            raise TypeError("Only validated GameEvent records can be appended.")
        if event.event_type not in SUPPORTED_EVENT_TYPES:
            raise ValueError(f"Unsupported event type: {event.event_type}")
        if any(existing.event_id == event.event_id for existing in self._events):
            raise DuplicateEventError(f"Duplicate event ID: {event.event_id}")
        if any(existing.sequence_number == event.sequence_number for existing in self._events):
            raise DuplicateEventError(f"Duplicate event sequence: {event.sequence_number}")
        if self._events and event.sequence_number <= self._events[-1].sequence_number:
            raise ValueError("Events must be appended in increasing sequence order.")
        if event.dedupe_key is not None and any(
            existing.dedupe_key == event.dedupe_key for existing in self._events
        ):
            raise DuplicateEventError(f"Duplicate one-time event key: {event.dedupe_key}")

        from game.content import CHARACTERS, LOCATIONS

        if event.location_id is not None and event.location_id not in LOCATIONS:
            raise ValueError(f"Unknown event location: {event.location_id}")
        referenced_characters = (
            set(event.character_ids) | set(event.witness_ids) | set(event.knowledge_recipients)
        )
        unknown_characters = referenced_characters - CHARACTERS.keys()
        if unknown_characters:
            raise ValueError(f"Unknown event character IDs: {sorted(unknown_characters)}")

        self._events = (*self._events, event)

    def snapshot(self) -> tuple[GameEvent, ...]:
        return self._events

    def copy(self) -> "EventHistory":
        return EventHistory(self.snapshot())

    def filter(
        self,
        *,
        event_type: str | None = None,
        character_id: str | None = None,
        location_id: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> tuple[GameEvent, ...]:
        for value, name in ((since, "since"), (until, "until")):
            if value is not None and (value.tzinfo is None or value.utcoffset() is None):
                raise ValueError(f"{name} filter must be timezone-aware.")
        start = since.astimezone(timezone.utc) if since else None
        end = until.astimezone(timezone.utc) if until else None
        return tuple(
            event
            for event in self._events
            if (event_type is None or event.event_type == event_type)
            and (
                character_id is None
                or character_id in event.character_ids
                or character_id in event.witness_ids
                or character_id in event.knowledge_recipients
            )
            and (location_id is None or location_id == event.location_id)
            and (start is None or event.occurred_at >= start)
            and (end is None or event.occurred_at <= end)
        )

    def to_list(self) -> list[dict[str, Any]]:
        return [event.to_dict() for event in self._events]

    @classmethod
    def from_list(cls, data: list[dict[str, Any]]) -> "EventHistory":
        return cls([GameEvent.from_dict(item) for item in data])


@dataclass(frozen=True)
class Action:
    """An interpreted player action. Raw input is always preserved."""

    raw_text: str
    kind: str
    target: str | None = None
    knowledge_id: str | None = None


@dataclass
class ActionRecord:
    """One attempted action, including rejected attempts."""

    raw_text: str
    kind: str
    target: str | None
    accepted: bool
    reason: str
    response: str
    knowledge_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ActionRecord":
        return cls(**data)


@dataclass
class GameState:
    """Mutable player progress, independent from the fixed world content."""

    player_location: str
    discovered_clues: list[str] = field(default_factory=list)
    completed_events: list[str] = field(default_factory=list)
    action_history: list[ActionRecord] = field(default_factory=list)
    _event_history: EventHistory = field(default_factory=EventHistory, repr=False)
    player_knowledge_ids: list[str] = field(default_factory=list)
    _knowledge_base: KnowledgeBase = field(default_factory=KnowledgeBase, repr=False)
    _character_memories: CharacterMemoryStore = field(default_factory=CharacterMemoryStore, repr=False)

    @property
    def event_history(self) -> EventHistory:
        """Read access to the append-only history; replacement is not public."""
        return self._event_history

    @property
    def knowledge_items(self):
        """Read-only snapshot of all individually addressable knowledge items."""
        return self._knowledge_base.snapshot()

    @property
    def character_memories(self) -> CharacterMemoryStore:
        """Read-only access to append-only character memory ledgers."""
        return self._character_memories

    def player_knows(self, knowledge_id: str) -> bool:
        return knowledge_id in self.player_knowledge_ids

    def _commit_world_from(self, draft: "GameState") -> None:
        """Replace world fields from a validated draft inside the game engine."""
        if not isinstance(draft, GameState):
            raise TypeError("World state can only be committed from another GameState.")
        self.player_location = draft.player_location
        self.discovered_clues = draft.discovered_clues
        self.completed_events = draft.completed_events
        self._event_history = draft._event_history
        self.player_knowledge_ids = draft.player_knowledge_ids
        self._knowledge_base = draft._knowledge_base
        self._character_memories = draft._character_memories

    def to_dict(self) -> dict[str, Any]:
        return {
            "player_location": self.player_location,
            "discovered_clues": list(self.discovered_clues),
            "completed_events": list(self.completed_events),
            "action_history": [record.to_dict() for record in self.action_history],
            "event_history": self.event_history.to_list(),
            "knowledge_items": self._knowledge_base.to_list(),
            "player_knowledge_ids": list(self.player_knowledge_ids),
            "character_memories": self._character_memories.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GameState":
        state = cls(
            player_location=data["player_location"],
            discovered_clues=list(data.get("discovered_clues", [])),
            completed_events=list(data.get("completed_events", [])),
            action_history=[
                ActionRecord.from_dict(record)
                for record in data.get("action_history", [])
            ],
            _event_history=EventHistory.from_list(data.get("event_history", [])),
            player_knowledge_ids=list(data.get("player_knowledge_ids", [])),
            _knowledge_base=KnowledgeBase(
                [KnowledgeItem.from_dict(item) for item in data.get("knowledge_items", [])]
            ),
            _character_memories=CharacterMemoryStore.from_dict(
                data.get("character_memories", {})
            ),
        )
        events_by_id = {event.event_id: event for event in state.event_history.snapshot()}
        event_ids = set(events_by_id)
        for item in state._knowledge_base.snapshot():
            state._knowledge_base.validate_item(item, event_ids)
        if len(set(state.player_knowledge_ids)) != len(state.player_knowledge_ids):
            raise ValueError("Player knowledge IDs cannot contain duplicates.")
        if any(state._knowledge_base.get(item_id) is None for item_id in state.player_knowledge_ids):
            raise ValueError("Player knowledge references an unknown knowledge item.")
        for character_id in state._character_memories.to_dict():
            for memory in state._character_memories.for_character(character_id):
                if memory.event_id not in event_ids:
                    raise ValueError(f"Unknown memory learning event: {memory.event_id}")
                knowledge = state._knowledge_base.get(memory.knowledge_id)
                if knowledge is None or knowledge.event_id != memory.source_event_id:
                    raise ValueError("Memory does not reference its knowledge source event.")
                learned_event = events_by_id[memory.event_id]
                if memory.learning_method == "witnessed" and character_id not in learned_event.witness_ids:
                    raise ValueError("Witnessed memory has no matching event witness.")
                if memory.learning_method == "participated" and character_id not in learned_event.character_ids:
                    raise ValueError("Participated memory has no matching event participant.")
                if memory.learning_method == "informed" and (
                    learned_event.event_type != "information_shared"
                    or character_id not in learned_event.knowledge_recipients
                    or learned_event.details.get("knowledge_id") != memory.knowledge_id
                    or learned_event.details.get("speaker_id") != memory.source_actor_id
                ):
                    raise ValueError("Informed memory has no matching information-sharing event.")
                if memory.learning_method == "independently_discovered" and (
                    learned_event.event_type != "clue_discovered"
                    or learned_event.details.get("discoverer_id") != character_id
                ):
                    raise ValueError("Independent memory has no matching discovery event.")
        return state

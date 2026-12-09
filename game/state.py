"""State creation and safe, explicit state mutations."""

from datetime import datetime, timezone
from typing import Any, Mapping
from uuid import uuid4

from game.content import START_LOCATION
from game.knowledge import CharacterMemory, KnowledgeItem
from game.models import ActionRecord, GameEvent, GameState, SUPPORTED_EVENT_TYPES

EVENT_TYPES = SUPPORTED_EVENT_TYPES


def new_game_state() -> GameState:
    return GameState(player_location=START_LOCATION)


def discover_clue(state: GameState, clue_id: str) -> None:
    if clue_id not in state.discovered_clues:
        state.discovered_clues.append(clue_id)


def complete_event(
    state: GameState,
    event_id: str,
    *,
    description: str | None = None,
    character_ids: tuple[str, ...] = (),
    location_id: str | None = None,
    witness_ids: tuple[str, ...] = (),
    knowledge_recipients: tuple[str, ...] = (),
    details: Mapping[str, Any] | None = None,
) -> None:
    if event_id in state.completed_events:
        return
    draft = GameState(
        player_location=state.player_location,
        discovered_clues=list(state.discovered_clues),
        completed_events=list(state.completed_events),
        _event_history=state.event_history.copy(),
        player_knowledge_ids=list(state.player_knowledge_ids),
        _knowledge_base=state._knowledge_base.copy(),
        _character_memories=state.character_memories.copy(),
    )
    event = create_event(
        draft,
        event_type="event_completed",
        description=description or f"Event {event_id} was completed.",
        character_ids=character_ids,
        location_id=location_id,
        witness_ids=witness_ids,
        knowledge_recipients=knowledge_recipients,
        dedupe_key=f"event_completed:{event_id}",
        details={**(details or {}), "completed_event_id": event_id},
    )
    draft.event_history.append(event)
    draft.completed_events.append(event_id)
    state._commit_world_from(draft)


def create_event(
    state: GameState,
    *,
    event_type: str,
    description: str,
    character_ids: tuple[str, ...] = (),
    location_id: str | None = None,
    witness_ids: tuple[str, ...] = (),
    knowledge_recipients: tuple[str, ...] = (),
    details: Mapping[str, Any] | None = None,
    dedupe_key: str | None = None,
    occurred_at: datetime | None = None,
) -> GameEvent:
    """Build a Python-authored event with a unique ID and next log sequence."""
    if event_type not in EVENT_TYPES:
        raise ValueError(f"Unsupported event type: {event_type}")
    return GameEvent(
        event_id=str(uuid4()),
        sequence_number=state.event_history.next_sequence_number,
        event_type=event_type,
        description=description,
        occurred_at=occurred_at or datetime.now(timezone.utc),
        character_ids=character_ids,
        location_id=location_id,
        witness_ids=witness_ids,
        knowledge_recipients=knowledge_recipients,
        details=details or {},
        dedupe_key=dedupe_key,
    )


def record_event(state: GameState, event: GameEvent) -> None:
    """Append a validated event; no edit or removal API is provided."""
    if event.event_type not in EVENT_TYPES:
        raise ValueError(f"Unsupported event type: {event.event_type}")
    state.event_history.append(event)


def create_knowledge_item(
    state: GameState,
    *,
    event_id: str,
    content: str,
    kind: str,
    label: str = "",
    permitted_to_share: bool = True,
    source_character_id: str | None = None,
    corrects_knowledge_id: str | None = None,
    contradicts_knowledge_id: str | None = None,
) -> KnowledgeItem:
    """Create one Python-authored piece of knowledge linked to an event."""
    item = KnowledgeItem(
        knowledge_id=str(uuid4()),
        event_id=event_id,
        content=content,
        kind=kind,
        label=label,
        permitted_to_share=permitted_to_share,
        source_character_id=source_character_id,
        corrects_knowledge_id=corrects_knowledge_id,
        contradicts_knowledge_id=contradicts_knowledge_id,
    )
    event_ids = {event.event_id for event in state.event_history.snapshot()}
    state._knowledge_base.append(item, event_ids)
    return item


def grant_player_knowledge(state: GameState, knowledge_id: str) -> None:
    if state._knowledge_base.get(knowledge_id) is None:
        raise ValueError(f"Unknown knowledge item: {knowledge_id}")
    if knowledge_id not in state.player_knowledge_ids:
        state.player_knowledge_ids.append(knowledge_id)


def learn_character(
    state: GameState,
    *,
    character_id: str,
    knowledge_id: str,
    event_id: str,
    learning_method: str,
    source_actor_id: str | None = None,
) -> CharacterMemory:
    item = state._knowledge_base.get(knowledge_id)
    if item is None:
        raise ValueError(f"Unknown knowledge item: {knowledge_id}")
    events = {event.event_id: event for event in state.event_history.snapshot()}
    event = events.get(event_id)
    if event is None:
        raise ValueError(f"Unknown memory learning event: {event_id}")
    if learning_method == "witnessed" and character_id not in event.witness_ids:
        raise ValueError("Witnessed memory requires the character to be an explicit witness.")
    if learning_method == "participated" and character_id not in event.character_ids:
        raise ValueError("Participated memory requires the character to be an explicit participant.")
    if learning_method == "informed":
        if (
            event.event_type != "information_shared"
            or character_id not in event.knowledge_recipients
            or event.details.get("knowledge_id") != knowledge_id
            or event.details.get("speaker_id") != source_actor_id
        ):
            raise ValueError("Informed memory requires a matching information-sharing event.")
    if learning_method == "independently_discovered":
        if event.event_type != "clue_discovered" or event.details.get("discoverer_id") != character_id:
            raise ValueError("Independent discovery requires a matching discovery event.")
    memory = CharacterMemory.create(
        character_id=character_id,
        knowledge_id=knowledge_id,
        event_id=event_id,
        source_event_id=item.event_id,
        learning_method=learning_method,
        source_actor_id=source_actor_id,
    )
    state._character_memories.append(
        memory, knowledge=state._knowledge_base, event_ids=set(events)
    )
    return memory


def character_memory_context(state: GameState, character_id: str, limit: int = 20) -> list[dict]:
    """Build a bounded, read-only context containing only one character's knowledge."""
    if limit < 0:
        raise ValueError("Memory context limit cannot be negative.")
    memories = state.character_memories.for_character(character_id)
    selected = sorted(memories, key=lambda memory: memory.learned_at, reverse=True)[:limit]
    context = []
    for memory in reversed(selected):
        knowledge = state._knowledge_base.get(memory.knowledge_id)
        if knowledge is None:
            continue
        context.append({
            "knowledge_id": knowledge.knowledge_id,
            "content": knowledge.content,
            "kind": knowledge.kind,
            "source_event_id": knowledge.event_id,
            "learned_event_id": memory.event_id,
            "learning_method": memory.learning_method,
            "learned_at": memory.learned_at.isoformat(),
            "source_actor_id": memory.source_actor_id,
            "corrects_knowledge_id": knowledge.corrects_knowledge_id,
            "contradicts_knowledge_id": knowledge.contradicts_knowledge_id,
        })
    return context


def record_action(state: GameState, record: ActionRecord) -> None:
    state.action_history.append(record)

"""Small data structures shared by the game modules."""

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class Action:
    """An interpreted player action. Raw input is always preserved."""

    raw_text: str
    kind: str
    target: str | None = None


@dataclass
class ActionRecord:
    """One attempted action, including rejected attempts."""

    raw_text: str
    kind: str
    target: str | None
    accepted: bool
    reason: str
    response: str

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

    def to_dict(self) -> dict[str, Any]:
        return {
            "player_location": self.player_location,
            "discovered_clues": list(self.discovered_clues),
            "completed_events": list(self.completed_events),
            "action_history": [record.to_dict() for record in self.action_history],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GameState":
        return cls(
            player_location=data["player_location"],
            discovered_clues=list(data.get("discovered_clues", [])),
            completed_events=list(data.get("completed_events", [])),
            action_history=[
                ActionRecord.from_dict(record)
                for record in data.get("action_history", [])
            ],
        )

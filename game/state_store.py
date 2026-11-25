"""JSON persistence for game state, with a versioned top-level schema."""

import json
from pathlib import Path
from typing import Any

from game.models import GameState

SCHEMA_VERSION = 1


def save_game(state: GameState, path: str | Path) -> None:
    save_path = Path(path)
    save_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"schema_version": SCHEMA_VERSION, "state": state.to_dict()}
    save_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def load_game(path: str | Path) -> GameState:
    payload: dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8"))
    version = payload.get("schema_version")
    if version != SCHEMA_VERSION:
        raise ValueError(
            f"Unsupported save schema version {version!r}; expected {SCHEMA_VERSION}."
        )
    if "state" not in payload:
        raise ValueError("Save file is missing its state object.")
    return GameState.from_dict(payload["state"])

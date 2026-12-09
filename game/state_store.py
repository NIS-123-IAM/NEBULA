"""JSON persistence for game state, with a versioned top-level schema."""

import json
import os
from pathlib import Path
import tempfile
from typing import Any

from game.models import GameState

SCHEMA_VERSION = 3


def save_game(state: GameState, path: str | Path) -> None:
    save_path = Path(path)
    save_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"schema_version": SCHEMA_VERSION, "state": state.to_dict()}
    encoded = json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False)
    temp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=save_path.parent,
            prefix=f".{save_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temp_file:
            temp_path = temp_file.name
            temp_file.write(encoded)
            temp_file.flush()
            os.fsync(temp_file.fileno())
        os.replace(temp_path, save_path)
    finally:
        if temp_path is not None and os.path.exists(temp_path):
            os.unlink(temp_path)


def load_game(path: str | Path) -> GameState:
    payload: dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8"))
    version = payload.get("schema_version")
    if type(version) is not int or version not in (1, 2, SCHEMA_VERSION):
        raise ValueError(
            f"Unsupported save schema version {version!r}; expected 1, 2, or {SCHEMA_VERSION}."
        )
    if "state" not in payload:
        raise ValueError("Save file is missing its state object.")
    state_data = dict(payload["state"])
    if version == 1:
        # Migrate only in memory. The original save is not rewritten by loading it.
        state_data.setdefault("event_history", [])
    if version < 3:
        # Older saves cannot establish what each character personally knew.
        # Preserve prior progress and start character ledgers empty.
        state_data.setdefault("knowledge_items", [])
        state_data.setdefault("player_knowledge_ids", [])
        state_data.setdefault("character_memories", {})
    return GameState.from_dict(state_data)

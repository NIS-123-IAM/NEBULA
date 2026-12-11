"""JSON persistence for game state, with a versioned top-level schema."""

import json
import os
from datetime import datetime
from pathlib import Path
import tempfile
from typing import Any

from game.models import GameState

SCHEMA_VERSION = 4
# Schema 3 has the same fields; schema 4 adds story event types only.
STRICT_VERSIONS = (3, 4)


def backup_save(path: str | Path, now: datetime | None = None) -> Path | None:
    """Rename the save to <name>_<date>_<time>.json beside it, for a new game.

    Nothing is deleted or overwritten: an existing backup name gets a numbered
    suffix instead. Returns the backup's path, or None when there is no save.
    """
    save_path = Path(path)
    if not save_path.exists():
        return None
    stamp = (now or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    for attempt in range(1, 1000):
        suffix = "" if attempt == 1 else f"_{attempt}"
        backup = save_path.with_name(f"{save_path.stem}_{stamp}{suffix}{save_path.suffix}")
        if backup.exists():
            continue
        try:
            os.rename(save_path, backup)  # raises rather than replace on Windows
        except FileExistsError:
            continue
        return backup
    raise OSError(f"Could not find a free backup name for {save_path}.")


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


# Every field a schema 3 or 4 save must contain, with its JSON type.
V3_REQUIRED_FIELDS: dict[str, type] = {
    "player_location": str,
    "discovered_clues": list,
    "completed_events": list,
    "action_history": list,
    "event_history": list,
    "knowledge_items": list,
    "player_knowledge_ids": list,
    "character_memories": dict,
}
# Fields introduced by schema 3; older saves never legitimately contain them.
V3_ONLY_FIELDS = ("knowledge_items", "player_knowledge_ids", "character_memories")


def _check_v3_fields(state_data: dict[str, Any], version: int = SCHEMA_VERSION) -> None:
    missing = [name for name in V3_REQUIRED_FIELDS if name not in state_data]
    if missing:
        raise ValueError(
            f"Schema {version} save is missing required field(s): {', '.join(missing)}."
        )
    wrong = [
        f"{name} (expected {expected.__name__})"
        for name, expected in V3_REQUIRED_FIELDS.items()
        if not isinstance(state_data[name], expected)
    ]
    if wrong:
        raise ValueError(f"Schema {version} save has fields of the wrong type: {', '.join(wrong)}.")


def load_game(path: str | Path) -> GameState:
    """Read a save and migrate it in memory only; the file itself is never written."""
    payload: dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Save file must contain a JSON object.")
    version = payload.get("schema_version")
    if type(version) is not int or version not in (1, 2, *STRICT_VERSIONS):
        raise ValueError(
            f"Unsupported save schema version {version!r}; expected 1, 2, 3 or {SCHEMA_VERSION}."
        )
    if not isinstance(payload.get("state"), dict):
        raise ValueError("Save file is missing its state object.")
    state_data = dict(payload["state"])
    if version in STRICT_VERSIONS:
        # Schema 3 migrates to 4 in memory with nothing to add: story progress lives
        # only in new event types, which a schema 3 save simply does not contain.
        _check_v3_fields(state_data, version)
        return GameState.from_dict(state_data)

    # Migrate only in memory. The original save is not rewritten by loading it.
    if version == 1:
        state_data.setdefault("event_history", [])
    # Older saves cannot establish what each character personally knew, and any
    # v3-only fields in them are not trusted: start knowledge and ledgers empty.
    for name in V3_ONLY_FIELDS:
        state_data.pop(name, None)
    state_data["knowledge_items"] = []
    state_data["player_knowledge_ids"] = []
    state_data["character_memories"] = {}
    return GameState.from_dict(state_data)

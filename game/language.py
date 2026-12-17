"""The language the player reads: English, or Hinglish (Hindi in English letters).

Game data, saves' facts and the AI's context stay in English. Only text on its way to
the player goes through ``tr``, which looks the English text up in the Hinglish
catalog (game/hinglish.json). English is the key, so English output can't change and
a line with no Hinglish yet is shown in English. The language is never game truth and
never saved: the screen sends the player's choice with each request.
"""

import json
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any, Iterator

ENGLISH = "en"
HINGLISH = "hi"
LANGUAGES = {ENGLISH: "English", HINGLISH: "Hinglish"}
CATALOG_PATH = Path(__file__).resolve().parent / "hinglish.json"

_LANGUAGE: ContextVar[str] = ContextVar("language", default=ENGLISH)


def load_catalog(path: Path = CATALOG_PATH) -> dict[str, str]:
    """English text to Hinglish text."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not all(isinstance(v, str) and v.strip() for v in data.values()):
        raise ValueError(f"{path.name} must map English text to Hinglish text.")
    return data


# Tests swap entries in with mock.patch.dict.
CATALOG = load_catalog()


def current_language() -> str:
    return _LANGUAGE.get()


def is_hinglish() -> bool:
    return current_language() == HINGLISH


@contextmanager
def use_language(language: Any) -> Iterator[None]:
    """Speak this language inside the block; anything unknown means English."""
    known = isinstance(language, str) and language in LANGUAGES
    token = _LANGUAGE.set(language if known else ENGLISH)
    try:
        yield
    finally:
        _LANGUAGE.reset(token)


# Hindi verbs follow the speaker: a line may have a second version, under its English
# text with this added, for when a woman says or does it.
FEMALE = " (female speaker)"


def tr(text: str, female: bool = False, **values: Any) -> str:
    """The text in the player's language, with {names} filled in."""
    shown = text
    if is_hinglish():
        shown = CATALOG.get(text, text)
        if female:
            shown = CATALOG.get(text + FEMALE, shown)
    return shown.format(**values) if values else shown

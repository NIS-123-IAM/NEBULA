"""Provider-neutral request, result, and interface types."""

from dataclasses import dataclass
from typing import Literal, Protocol
from urllib.parse import urlsplit


@dataclass(frozen=True)
class AIRequest:
    """Serialized, read-only interpretation input; it contains no GameState handle."""

    player_text: str
    context_json: str


@dataclass(frozen=True)
class ActionProposal:
    """One step proposed for Python to validate and execute."""

    kind: Literal["move", "talk", "look", "investigate", "inform", "unknown"]
    target: str | None = None
    knowledge_id: str | None = None


@dataclass(frozen=True)
class Interpretation:
    """An action proposal or clarification request, never an execution result."""

    status: Literal["action", "clarification", "unknown"]
    kind: Literal["move", "talk", "look", "investigate", "inform", "unknown"]
    target: str | None = None
    question: str = ""
    actions: tuple[ActionProposal, ...] = ()


@dataclass(frozen=True)
class DialogueRequest:
    """Bounded input for one character's line: their own context only, no GameState."""

    character_id: str
    player_text: str
    context_json: str
    # The language the line is wanted in (game/language.py).
    language: str = "en"


@dataclass(frozen=True)
class DialogueReply:
    """A proposed line of dialogue. Python validates it; ``shares`` never grants knowledge."""

    line: str
    shares: tuple[str, ...] = ()


class AIProvider(Protocol):
    """Interface implemented by local or cloud interpretation providers."""

    def interpret(self, request: AIRequest) -> Interpretation:
        """Interpret input without changing game state or executing the action."""
        ...

    def reply(self, request: DialogueRequest) -> DialogueReply:
        """Propose one line for one character; never changes game state."""
        ...


class AIUnavailableError(RuntimeError):
    """Raised when an AI provider cannot return a usable interpretation."""


def require_loopback_url(base_url: str) -> str:
    """Restrict local-runtime traffic to loopback so prompts stay on this machine."""
    parsed = urlsplit(base_url)
    if parsed.scheme != "http" or parsed.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("Ollama must use an HTTP loopback URL such as http://127.0.0.1:11434.")
    return base_url.rstrip("/")

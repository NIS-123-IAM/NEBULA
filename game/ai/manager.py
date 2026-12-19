"""Provider-independent facade for action interpretation and character dialogue."""

from collections.abc import Callable

from game.ai.contracts import (
    AIProvider,
    AIRequest,
    AIUnavailableError,
    DialogueReply,
    DialogueRequest,
    Interpretation,
)


class AIManager:
    """Routes interpretation requests to a provider without exposing game state."""

    def __init__(self, provider: AIProvider, on_reply_start: Callable[[], None] | None = None) -> None:
        self._provider = provider
        # Called just before a dialogue line is generated, e.g. to show "…".
        self._on_reply_start = on_reply_start

    def reply(self, request: DialogueRequest) -> DialogueReply:
        reply = getattr(self._provider, "reply", None)
        if reply is None:
            raise AIUnavailableError("The configured AI provider does not write dialogue.")
        if self._on_reply_start is not None:
            self._on_reply_start()
        try:
            result = reply(request)
        except AIUnavailableError:
            raise
        except Exception as exc:
            raise AIUnavailableError("The configured AI provider failed.") from exc
        if not isinstance(result, DialogueReply):
            raise AIUnavailableError("The configured AI provider returned an invalid reply.")
        return result

    def translate(self, line: str) -> str:
        """A Hinglish line in English, only for the safety checks; never shown."""
        translate = getattr(self._provider, "translate", None)
        if translate is None:
            raise AIUnavailableError("The configured AI provider does not translate.")
        try:
            result = translate(line)
        except AIUnavailableError:
            raise
        except Exception as exc:
            raise AIUnavailableError("The configured AI provider failed.") from exc
        if not isinstance(result, str) or not result.strip():
            raise AIUnavailableError("The configured AI provider returned no translation.")
        return result

    def interpret(self, request: AIRequest) -> Interpretation:
        try:
            result = self._provider.interpret(request)
        except AIUnavailableError:
            raise
        except Exception as exc:
            raise AIUnavailableError("The configured AI provider failed.") from exc
        if not isinstance(result, Interpretation):
            raise AIUnavailableError("The configured AI provider returned an invalid result.")
        return result

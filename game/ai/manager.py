"""Provider-independent facade for action interpretation."""

from game.ai.contracts import AIProvider, AIRequest, AIUnavailableError, Interpretation


class AIManager:
    """Routes interpretation requests to a provider without exposing game state."""

    def __init__(self, provider: AIProvider) -> None:
        self._provider = provider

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

"""Terminal input handling: blank input, control words, and clarification follow-ups.

All decisions here are deterministic. Blank input and control words never reach
the engine or the AI, and a clarification gets at most one follow-up answer.
"""

from dataclasses import dataclass

from game.ai.manager import AIManager
from game.engine import NEGATION_QUESTION, classify_control_word, is_standalone_question, process_action
from game.models import GameState

HELP_TEXT = (
    "Try actions such as 'look around', 'go to the clinic', 'talk to Mara', or 'investigate'.\n"
    "Ask for directions with 'how do I get to the observatory?'.\n"
    "Type 'help' for these examples, 'cancel' to drop a question, or 'quit' (or 'q') to save and exit."
)
CANCELLED = "Clarification cancelled; no world state was changed."
NOTHING_TO_CANCEL = "There's nothing to cancel."
UNRESOLVED = "I still couldn't work out that request, so I've dropped it. No world state was changed."


@dataclass(frozen=True)
class SessionOutput:
    """What the terminal should print, and whether to save or exit."""

    text: str | None = None
    save: bool = False
    quit: bool = False


class InputSession:
    """Holds the one pending clarification between terminal inputs."""

    def __init__(self, state: GameState, ai_manager: AIManager | None = None) -> None:
        self.state = state
        self.ai_manager = ai_manager
        self.pending: str | None = None

    def handle(self, raw_text: str) -> SessionOutput:
        text = raw_text.strip()
        if not text:
            return SessionOutput()

        control = classify_control_word(text)
        if control == "quit":
            return SessionOutput(quit=True)
        if control == "cancel":
            if self.pending is None:
                return SessionOutput(NOTHING_TO_CANCEL)
            self.pending = None
            return SessionOutput(CANCELLED)
        if text.lower() == "help":
            return SessionOutput(HELP_TEXT)

        if self.pending is not None and not is_standalone_question(text):
            original, self.pending = self.pending, None
            record = process_action(original, self.state, self.ai_manager, clarification=text)
            if record.kind == "clarification":
                # One follow-up only: never ask a question about a question.
                return SessionOutput(f"{UNRESOLVED}\n{HELP_TEXT}", save=True)
            return SessionOutput(record.response, save=True)

        self.pending = None
        record = process_action(text, self.state, self.ai_manager)
        # A negated request must be rephrased as a new request, so it is not held
        # for a follow-up answer that could never resolve it.
        if record.kind == "clarification" and record.response != NEGATION_QUESTION:
            self.pending = text
        return SessionOutput(record.response, save=True)

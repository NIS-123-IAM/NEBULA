"""Terminal input handling: blank input, control words, and clarification follow-ups.

All decisions here are deterministic. Blank input and control words never reach
the engine or the AI, and a clarification gets at most one follow-up answer.
"""

from dataclasses import dataclass

from game.ai.manager import AIManager
from game.engine import (
    NEGATION_QUESTION,
    _correct_verb_typo,
    CASE_SOLVED_REPLY,
    check_click,
    check_show,
    check_speech,
    classify_control_word,
    is_standalone_question,
    process_action,
    process_click,
    process_show,
    process_speech,
)
from game.hints import HintTracker
from game.language import tr
from game.models import GameState
from game.story import case_solved

HELP_TEXT = (
    "Try actions such as 'look around', 'go to the clinic', 'talk to Mara', or 'investigate'.\n"
    "Ask for directions with 'how do I get to the observatory?', or 'where is everyone?'.\n"
    "Speak to someone directly, like 'Sami, what did you hear?'. Type 'hint' if you're stuck.\n"
    "Type 'new game' to start again; your current save is kept as a backup.\n"
    "Type 'help' for these examples, 'cancel' to drop a question, or 'quit' (or 'q') to save and exit."
)
CANCELLED = "Clarification cancelled; no world state was changed."
NOTHING_TO_CANCEL = "There's nothing to cancel."
UNRESOLVED = "I still couldn't work out that request, so I've dropped it. No world state was changed."
_HINT_REQUESTS = ("hint", "hints", "a hint", "give me a hint", "i need a hint", "need a hint")


_HINT_PREFIX = "Hint: "


NEW_GAME_WORDS = ("new game", "start a new game", "start over", "restart")
NEW_GAME_QUESTION = "Start a new game? Your current save will be kept as a backup. (yes/no)"
NEW_GAME_KEPT = "All right, your current game continues."
_YES_WORDS = ("yes", "y", "yeah", "yep", "sure", "ok", "okay")
_NO_WORDS = ("no", "n", "nope", "not now")


@dataclass(frozen=True)
class SessionOutput:
    """What the terminal should print, and whether to save, exit or start over."""

    text: str | None = None
    save: bool = False
    quit: bool = False
    # The player confirmed a new game: back up the save and start fresh.
    new_game: bool = False


class InputSession:
    """Holds the one pending clarification between terminal inputs."""

    def __init__(self, state: GameState, ai_manager: AIManager | None = None) -> None:
        self.state = state
        self.ai_manager = ai_manager
        self.pending: str | None = None
        self.confirming_new_game = False
        self.hints = HintTracker(state)
        self._played = False

    def handle(self, raw_text: str) -> SessionOutput:
        self._played = False
        return self._with_hint(self._handle(raw_text))

    def handle_click(self, kind: str, target: str | None = None, via: str = "click") -> SessionOutput:
        """A click from a game screen: the same engine path as the typed command.

        A malformed click raises InvalidClick before anything changes, including
        a pending question. A valid click drops any pending question, as a new
        typed command would.
        """
        check_click(kind, target, self.state, via)
        return self._structured(lambda: process_click(kind, target, self.state, self.ai_manager, via))

    def handle_speech(self, character_id: str, text: str) -> SessionOutput:
        """A line typed to one character in a dialogue box (see engine.process_speech)."""
        check_speech(character_id, text)
        return self._structured(lambda: process_speech(character_id, text, self.state, self.ai_manager))

    def handle_show(self, character_id: str, item_id: str) -> SessionOutput:
        """Show a notebook entry to a character (see engine.process_show)."""
        check_show(character_id, item_id, self.state)
        return self._structured(lambda: process_show(character_id, item_id, self.state, self.ai_manager))

    def hint(self) -> SessionOutput:
        """The hint button: the same hint as typing 'hint', with nothing recorded."""
        self.pending = None
        self.confirming_new_game = False
        if case_solved(self.state):
            return SessionOutput(tr(CASE_SOLVED_REPLY))
        return SessionOutput(f"{tr(_HINT_PREFIX)}{self.hints.next_hint(self.state)}")

    def _structured(self, run) -> SessionOutput:
        # Like a new typed command, a valid action drops any pending question.
        self.pending = None
        self.confirming_new_game = False
        self._played = True
        record = run()
        return self._with_hint(SessionOutput(record.response, save=True))

    @property
    def awaiting(self) -> str | None:
        """What a typed answer would answer: 'new_game', 'clarification' or nothing."""
        if self.confirming_new_game:
            return "new_game"
        return "clarification" if self.pending is not None else None

    def _with_hint(self, output: SessionOutput) -> SessionOutput:
        # Only inputs the game acted on count toward a hint; control words don't.
        if not self._played or output.text is None:
            return output
        hint = self.hints.after_input(self.state)
        if hint is None:
            return output
        return SessionOutput(f"{output.text}\n\n{tr(_HINT_PREFIX)}{hint}", save=output.save)

    def _handle(self, raw_text: str) -> SessionOutput:
        text = raw_text.strip()
        if not text:
            return SessionOutput()

        if self.confirming_new_game:
            self.confirming_new_game = False
            answer = " ".join(text.lower().rstrip("!.? ").split())
            if answer in _YES_WORDS:
                return SessionOutput(new_game=True)
            if answer in _NO_WORDS:
                return SessionOutput(tr(NEW_GAME_KEPT))
            # Anything else drops the question and is handled as a normal input.
        if " ".join(text.lower().rstrip("!.? ").split()) in NEW_GAME_WORDS:
            self.pending = None
            self.confirming_new_game = True
            return SessionOutput(tr(NEW_GAME_QUESTION))

        control = classify_control_word(text)
        if control == "quit":
            return SessionOutput(quit=True)
        if control == "cancel":
            if self.pending is None:
                return SessionOutput(tr(NOTHING_TO_CANCEL))
            self.pending = None
            return SessionOutput(tr(CANCELLED))
        if text.lower() == "help":
            return SessionOutput(tr(HELP_TEXT))
        if _correct_verb_typo(text).lower().rstrip("!.? ") in _HINT_REQUESTS and not case_solved(self.state):
            self.pending = None
            return SessionOutput(f"{tr(_HINT_PREFIX)}{self.hints.next_hint(self.state)}")

        if self.pending is not None and not is_standalone_question(text):
            original, self.pending = self.pending, None
            self._played = True
            record = process_action(original, self.state, self.ai_manager, clarification=text)
            if record.kind == "clarification":
                # One follow-up only: never ask a question about a question.
                return SessionOutput(f"{tr(UNRESOLVED)}\n{tr(HELP_TEXT)}", save=True)
            return SessionOutput(record.response, save=True)

        self.pending = None
        self._played = True
        record = process_action(text, self.state, self.ai_manager)
        # A negated request must be rephrased as a new request, so it is not held
        # for a follow-up answer that could never resolve it.
        if record.kind == "clarification" and record.response != tr(NEGATION_QUESTION):
            self.pending = text
        return SessionOutput(record.response, save=True)

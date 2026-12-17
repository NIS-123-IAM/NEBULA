"""The Hinglish lines: HINGLISH-REVIEW.md, and putting reviewed lines in the game.

    python tools/hinglish_review.py check    # is every line there, with its {placeholders}?
    python tools/hinglish_review.py apply    # after the review: story file, then the data

HINGLISH-REVIEW.md lists every text the player can see, in English and Hinglish, and
is edited by hand. ``apply`` writes the story lines into NEBULA-story.md first (the
source of truth), then game/hinglish.json (Python's text) and
godot/scripts/labels_hi.gd (the screen's labels). Nothing from the review file is in
the game before that.
"""

import argparse
import ast
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import game.bridge as bridge  # noqa: E402
import game.content as content  # noqa: E402
import game.engine as engine  # noqa: E402
import game.frontend as frontend  # noqa: E402
import game.hints as hints  # noqa: E402
import game.session as session  # noqa: E402
from game.language import FEMALE  # noqa: E402
from game.save_lock import ALREADY_RUNNING  # noqa: E402

REVIEW = REPO / "HINGLISH-REVIEW.md"
STORY = REPO / "NEBULA-story.md"
CATALOG = REPO / "game" / "hinglish.json"
LABELS_GD = REPO / "godot" / "scripts" / "labels_hi.gd"
STORY_HEADING = "## Hinglish text"
TEXT_MODULES = ("bridge", "dialogue", "engine", "frontend", "hints", "session")

# Refusal reasons kept in the history only: the player reads another text instead.
NOT_SHOWN = {
    "Empty input or a control word; nothing to do.",
    "The case is solved.",
    "The interpretation only repeated the request.",
    "Clarification required; no world state was changed.",
}

# Lines whose Hindi verb follows the person they are about: each has a second row for a woman.
BY_GENDER = ("{name} tells you where {missing} is: the {place}.", "thinking")

# The Godot screen's own labels (Python's texts never appear here).
LABELS = (
    "Continue", "New Game", "New game", "Settings", "Quit", "Back", "Yes", "No", "Language: %s",
    "Brightness", "Volume", "Reduce flashing", "Show touch controls", "Check for updates",
    "Version %s is available.", "Download", "Paused", "Resume", "Start over? Your save is kept.",
    "Story", "Notebook (N)", "Hint (H)", "Menu (Esc)", "Interact", "E: Talk to", "Close (Esc)", "Close",
    "Begin", "Enter, Space, E or Esc", "You:", "thinking", "Type what you say, then press Enter", "Say",
    "Show ▾", "To present evidence, use Show.", "[You show: %s]", "Notebook", "Clues", "Statements",
    "Nothing yet.", "new", "Close (N)", "Play again", "Back to title", "Sounds", "Case solved",
    "local AI off", "Not connected", "Starting…", "Retry", "Waking up Lumen…",
    "Local AI ready (Ollama found)", "Local AI not found: using simple mode", "%s of %s (%d%%)",
    "The game refused that request.", "The NEBULA server stopped answering.",
    "Press Retry to start it again.", "Start it from the NEBULA folder with:", "then press Retry.",
    "Python wasn't found", "NEBULA needs Python 3 to run the game.",
    'Install it from python.org (tick "Add python.exe to PATH"), or type the full path to python.exe '
    "below, then press Retry.",
    "The NEBULA game files weren't found",
    "server.py should be in the folder above godot/. Looked for:",
    "Some of NEBULA's files are missing",
    "Unzip or install NEBULA again, into a new folder, then start it. Your saved game is kept. Missing:",
    "The AI couldn't start",
    "Press Retry. If it keeps happening, restart your PC, or unzip or install NEBULA again.",
    "The AI model couldn't be downloaded",
    "Check the internet connection, then press Retry: the download continues where it stopped.",
    "This PC doesn't meet the AI's needs",
    "Close other programs or free up some disk space, then press Retry. See HOW-TO-PLAY.txt for what "
    "NEBULA needs.",
    "NEBULA is already running", ALREADY_RUNNING, "Close the other NEBULA window first.",
    "The terminal game and this window share one save.", "Your save couldn't be loaded",
    "The NEBULA server is taking too long", "It stopped answering while starting. Its last lines:",
    "The NEBULA server didn't start", "Its last lines:",
)


def story_lines() -> dict[str, str]:
    """Every designer text of the story, by ID."""
    lines = {"objective": content.OBJECTIVE, "opening": content.OPENING}
    labels = []
    for place_id, place in content.LOCATIONS.items():
        lines[f"place.{place_id}"] = place["description"]
        if place["clue_id"]:
            lines[f"clue.{place['clue_id']}"] = place["clue_text"]
            lines[f"spot.{place['clue_id']}"] = place["clue_spot"]
            labels.append(place["clue_id"])
        for detail in place["details"]:
            lines[f"clue.{detail['id']}"] = detail["text"]
            lines[f"spot.{detail['id']}"] = detail["spot"]
            labels.append(detail["id"])
        if "locked_message" in place:
            lines[f"locked.{place_id}"] = place["locked_message"]
    for character_id, person in content.CHARACTERS.items():
        who = character_id.split("_")[0]
        lines[f"{who}.statement"] = person["dialogue"]
        labels.append(f"{person['name']}'s statement")
        groups = {"line": person["lines"], "unsure": person["unsure_lines"],
                  "deflect": [line for _, line in person.get("deflections", ())],
                  "reaction": person.get("reactions", {}).values(),
                  "pressed": [person["pressed_line"]] if "pressed_line" in person else []}
        groups.update(person["topic_lines"])
        for group, texts in groups.items():
            for number, text in enumerate(texts, 1):
                if text not in lines.values():
                    lines[f"{who}.{group}{number}"] = text
    for beat_id, beat in content.STORY_BEATS.items():
        lines[f"beat.{beat_id}"] = beat["text"]
        labels.append(beat["label"])
    for stage in content.HINTS:
        for number, text in enumerate(stage["levels"], 1):
            lines[f"hint.{stage['id']}{number}"] = text
    lines.update({f"ending.{key}": text for key, text in content.ENDING.items()})
    lines.update({f"summary.{key}": text for key, text in content.ENDING_SCREEN.items()})
    for label in labels:
        # As the game names an item in a sentence, and as a notebook entry.
        name = label.replace("_", " ")
        shown = name[0].upper() + name[1:]
        lines[f"item.{label}"] = shown
        if "'" not in label:
            lines[f"item.the.{label}"] = f"the {name}"
    return lines


def _literals(node: ast.AST) -> list[str]:
    return [n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def message_lines() -> dict[str, str]:
    """Every message the game itself writes: tr("..."), refusal reasons and fixed replies."""
    found: dict[str, None] = {}
    for module in TEXT_MODULES:
        tree = ast.parse((REPO / "game" / f"{module}.py").read_text(encoding="utf-8"))
        for call in (n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)):
            args = call.args
            if call.func.id == "tr" and args and isinstance(args[0], ast.Constant):
                found[args[0].value] = None
            elif call.func.id == "Validation" and not (
                isinstance(args[0], ast.Constant) and args[0].value is True
            ) and isinstance(args[1], ast.Constant):
                found[args[1].value] = None
            elif call.func.id in ("_clarification_record", "_record_interpretation"):
                for arg in args[1:]:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        found[arg.value] = None
    for kind in ("person", "place"):
        found[f"I'm not sure which {kind} you mean: {{names}}? Please use the name."] = None
    for text in (
        "Name one destination, for example 'how do I get to North Clinic?'",
        "I don't know which place you mean. Name it, for example 'how do I get to North Clinic?'",
        "{name} is here at {place}.", "{name} is at {place}.", "All right, nothing was done.",
        "That interpretation included an action you didn't ask for, so nothing was done. "
        "Please rephrase what you want to do.",
        "I could identify only part of that request. What would you like me to do?",
        engine.NEW_GAME_PROMPT, engine.CASE_SOLVED_REPLY, engine.MISSING_PERSON_ANSWER,
        engine.GENERAL_FALLBACK, engine.NOTHING_SHARED, engine.QUESTION_REPLY, engine.NEGATION_QUESTION,
        session.HELP_TEXT, session.CANCELLED, session.NOTHING_TO_CANCEL, session.UNRESOLVED,
        session._HINT_PREFIX, session.NEW_GAME_QUESTION, session.NEW_GAME_KEPT,
        frontend.CLARIFY_HELP, hints.NO_HINT, bridge.QUIT_TEXT,
    ):
        found[text] = None
    known = set(story_lines().values())
    texts = [text for text in found if text not in known and text not in NOT_SHOWN]
    return {f"msg.{number:03}": text for number, text in enumerate(texts, 1)}


def label_lines() -> dict[str, str]:
    return {f"label.{number:03}": text for number, text in enumerate(LABELS, 1)}


def all_lines() -> dict[str, str]:
    lines = {**story_lines(), **message_lines(), **label_lines()}
    women = {f"{key}.f": text + FEMALE for key, text in lines.items() if text in BY_GENDER}
    return {**lines, **women}


def to_cell(text: str) -> str:
    """Spaces at the ends matter in a few pieces, so they show as a middle dot."""
    lead, tail = len(text) - len(text.lstrip(" ")), len(text) - len(text.rstrip(" "))
    text = "·" * lead + text.strip(" ") + "·" * tail
    return text.replace("|", "&#124;").replace("<", "\\<").replace("\n", "<br>")


def from_cell(cell: str) -> str:
    text = cell.strip().replace("<br>", "\n").replace("\\<", "<").replace("&#124;", "|")
    lead, tail = len(text) - len(text.lstrip("·")), len(text) - len(text.rstrip("·"))
    return " " * lead + text.strip("·") + " " * tail


def read_review(path: Path = REVIEW) -> dict[str, tuple[str, str]]:
    """ID to (English, Hinglish), from every table row of the review file."""
    rows = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"\|\s*`([^`]+)`\s*\|(.*?)\|(.*?)\|", line)
        if match:
            if match[1] in rows:
                raise ValueError(f"{match[1]} is listed twice.")
            rows[match[1]] = (from_cell(match[2]), from_cell(match[3]))
    return rows


def _slots(text: str) -> list[str]:
    return sorted(re.findall(r"\{\w+\}|%[sd%]|<\w+>", text))


def problems(rows: dict[str, tuple[str, str]], lines: dict[str, str]) -> list[str]:
    """What stops the review file from being used, in words."""
    found = []
    english = {}
    for key, (source, hinglish) in rows.items():
        if source in english and english[source] != hinglish:
            found.append(f"{key}: the same English has two Hinglish versions")
        english[source] = hinglish
        if not hinglish.strip():
            found.append(f"{key}: no Hinglish")
        if _slots(source) != _slots(hinglish):
            found.append(f"{key}: placeholders differ ({_slots(source)} / {_slots(hinglish)})")
        if re.search(r"[\u0900-\u097f]", hinglish):
            found.append(f"{key}: uses Devanagari letters")
    current = set(lines.values())
    found += [f"missing: {key}: {text!r}" for key, text in lines.items() if text not in english]
    found += [f"no longer in the game: {text!r}" for text in english if text not in current]
    return found


def story_section(rows: dict[str, tuple[str, str]]) -> str:
    hinglish = dict(rows.values())
    table = [f"| `{key}` | {to_cell(text)} | {to_cell(hinglish[text])} |" for key, text in story_lines().items()]
    return "\n".join([
        STORY_HEADING, "",
        "The same designer lines for players who choose Hinglish (Hindi in English letters). The English "
        "text above is the meaning; names of people and places stay as they are. Reviewed line by line in "
        "HINGLISH-REVIEW.md.", "",
        "| ID | English | Hinglish |", "| --- | --- | --- |", *table, "",
    ])


def apply(rows: dict[str, tuple[str, str]]) -> None:
    hinglish = dict(rows.values())
    lines = {key: (text, hinglish[text]) for key, text in all_lines().items()}
    story = STORY.read_text(encoding="utf-8")
    kept = story.split(f"\n{STORY_HEADING}\n", 1)[0].rstrip("\n")
    STORY.write_text(f"{kept}\n\n{story_section(rows)}", encoding="utf-8", newline="\n")
    python = {english: hinglish for key, (english, hinglish) in lines.items() if not key.startswith("label.")}
    CATALOG.write_text(json.dumps(python, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    labels = {english: hinglish for key, (english, hinglish) in lines.items() if key.startswith("label.")}
    body = "".join(f"\t{json.dumps(a, ensure_ascii=False)}: {json.dumps(b, ensure_ascii=False)},\n"
                   for a, b in labels.items())
    head = LABELS_GD.read_text(encoding="utf-8").split("const MESSAGES", 1)[0]
    LABELS_GD.write_text(f"{head}const MESSAGES := {{\n{body}}}\n", encoding="utf-8", newline="\n")


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="Check or apply the reviewed Hinglish lines.")
    parser.add_argument("command", choices=("check", "apply"))
    args = parser.parse_args(argv)
    rows = read_review()
    found = problems(rows, all_lines())
    if found:
        raise SystemExit("\n".join(found))
    print(f"{len(rows)} lines, all complete.")
    if args.command == "apply":
        apply(rows)
        print("Written: NEBULA-story.md, game/hinglish.json, godot/scripts/labels_hi.gd")


if __name__ == "__main__":
    main()

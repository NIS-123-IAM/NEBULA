# NEBULA

NEBULA is a game where the AI is a hidden story director, not a helper. The designer sets the final goal; the AI creates the story path to it while the game runs, and the engine checks every proposal before it happens. Stage 1 (the current focus) is a 2D single-player game in Godot, built on the "Lumen" mystery. This repo is the Python prototype of its core. Typing is only for talking to NPCs; movement will use normal game controls. Typed movement in the terminal prototype is temporary, so keep fixes to the movement parser small.

## Core architecture rules (do not break these)

1. **The engine owns world truth.** Location, clues, events, knowledge and memory change only through validated game code.
2. **The AI only proposes.** It never executes actions, edits state, invents locations or characters outside the building blocks, or declares outcomes.
3. **Every proposal is validated** against world rules before anything changes.
4. **Changes are transactional.** Compound changes are checked against a draft state and committed all-or-nothing. A failure leaves everything unchanged, including the action history.
5. **History is append-only.** Events and memories are never rewritten. Corrections and contradictions are new records linked to the originals.
6. **Knowledge is per character.** Each character knows only what they witnessed, took part in, were told, or discovered. Being in the same location does not mean witnessing.
7. **AI context is bounded.** The model receives only what it needs, such as one character's own memories, never the whole game state.
8. **Player text is untrusted data,** not instructions to the AI.
9. **AI runs locally** through Ollama on a loopback address. If the AI is unavailable, the game still works.
10. **Negated requests are never executed.** The game asks for clarification instead.
11. **Saves are versioned.** Old saves migrate on load without being rewritten. The personal save file is never modified or committed by development work.
12. **Godot is presentation only; Python owns all game truth.** The Godot screen draws what the Python server sends and sends what the player does. No game rules, story logic or knowledge go in Godot scripts.

## Working rules for code changes

- Work on a branch. Never commit or push without the developer's approval.
- Run the full test suite and `git diff --check` after every change, and report the result.
- Add regression tests for every bug fixed.
- Never modify or commit the personal save file in `saves/`.
- Fix only what was asked. Don't weaken validation or transaction guarantees.
- Solutions must work for every location and character, never hardcoded for one case.
- Verify AI features with live Ollama runs, not just mocked tests, before calling them done.

## Token efficiency

- Read only the part of a file you need (search first, then read by line range); don't re-read files you just edited.
- Run only related tests while working; full suite once per commit.
- Don't run the full test suite for doc-only changes.
- Keep tool output short: filter logs and test runs to failures and summaries.
- Don't start subagents unless asked.
- Keep replies short: results, problems found, and any decision needed. No restating the plan.

## Run and test

```sh
python main.py                      # play in the terminal (start Ollama first, or run `ollama serve`)
python server.py                    # or serve the Godot screen: then open godot/project.godot and press Play
python -m unittest discover -v      # full test suite
git diff --check                    # whitespace check after every change
python tools/build_b1.py            # the Windows playtest build (version in game/version.py)
python tools/build_update.py --from 0.1.0-b1   # an update installer with only what changed
```

The model (default `llama3.2:3b`) is set in `config/ai.json`. Without Ollama the game falls back to deterministic commands.

`main.py` and `server.py` use the same save and can't run at the same time (a lock file beside the save). The Godot headless tests run when the Godot console build is found; set `NEBULA_GODOT` to its path, otherwise they are skipped.

Full context, story and roadmap: see NEBULA-project-context.md.

## Story source of truth

NEBULA-story.md is the source of truth for the Lumen story: the truth of what happened, characters and their lines, locations, clues, story beats, hints, the ending and the rules for the AI director. Story content in `game/content.py` must match it; change the story file first, then the data. Code never hardcodes story content.

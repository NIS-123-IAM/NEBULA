# NEBULA: Lumen prototype

A small terminal-based story-game foundation. The player starts in the Town Square
with the shared objective of finding missing scientist Dr. Elian Voss. Story facts
and available world content are fixed; player actions can change location and
discover clues without selecting a predefined mission path.

## Files

- `main.py` runs the terminal input loop and saves after each action.
- `game/content.py` contains the three locations, three character profiles, opening,
  objective, routes, and clues.
- `game/models.py` defines actions, action records, and mutable game state.
- `game/state.py` creates new state and provides small state mutation helpers.
- `game/engine.py` keeps deterministic interpretation, AI-proposal validation,
  state changes, and deterministic story responses in the game layer. Every attempt
  is logged, including rejected and ambiguous actions.
- `game/ai/contracts.py` defines provider-neutral requests, interpretations, and the
  provider interface. The request contains serialized context, never a `GameState`.
- `game/ai/manager.py` is the provider-independent facade used by the engine.
- `game/ai/ollama_provider.py` uses Ollama's local chat API to return only a proposed
  action or a clarification request.
- `game/ai/model_manager.py` checks resources, streams model-download progress, and
  confirms Ollama's successful pull and local model digest.
- `config/ai.json` selects the provider and model tag and sets download size and
  minimum RAM/storage requirements.
- `game/state_store.py` reads and writes JSON saves with a schema version.
- `tests/` covers deterministic state, provider behavior, model management, AI
  fallback, and world-rule validation with mocked API responses.
- `saves/` is the default save location; the save file is generated when you play.
- `server.py` serves the game to the Godot screen as a local JSON service; `game/bridge.py`
  holds its endpoints. `game/save_lock.py` lets only one game process use the save.
  The Godot game starts it by itself (`godot/scripts/launcher.gd`).
- `game/credits.py` holds the credits shown on the ending screen.
- `game/ai/runtime.py` starts and checks the local AI a playtest build requires
  (`server.py --require-ai`).
- `tools/build_b1.py` builds the Windows playtest zip and installer
  (`installer/nebula.iss`, `tools/HOW-TO-PLAY.txt`); `licenses/` holds the licenses it ships.
- `godot/` is the Godot 4 project for the walkable 2D screen. It is presentation only:
  it draws what the Python server sends and sends what the player does. Its storm-night
  art is drawn in code (shapes, gradients, shaders) with CC0 sounds; see `godot/ASSETS.md`.
  Character portraits change expression as the story goes, as Python decides
  (`game/portraits.py`, rules in NEBULA-story.md); the files are listed in `godot/ASSETS.md`.
  It has a title screen, a notebook, an ending screen with credits, and settings
  (brightness, volume, "reduce flashing", touch controls, the Python path) on the title
  screen and in the pause menu; the Story button rereads the objective and opening.

## Run

From this folder, start the game with:

```sh
python main.py
```

For development, start your existing Ollama application or run `ollama serve`.
NEBULA checks for the configured model on startup and downloads it through Ollama
when it is missing. The default is `llama3.2:3b`; edit `config/ai.json` to change
the model tag or resource thresholds. The model is about 2 GB, and the default
pre-download checks require 8 GB total RAM, 4 GB currently available RAM, and the
model size plus a 1 GB disk reserve. Ollama reports download progress and resumes
an interrupted pull when NEBULA tries the same model again. To pin an exact model
digest as well as the configured tag, set `expected_digest` in `config/ai.json`.

This development version does not install or update Ollama. If its local API is
unavailable, the game continues with deterministic commands. Runtime installation
is reserved for a later distribution feature.

Enter actions such as `look around`, `go to the clinic`, `talk to Sami`, or
`investigate`. Type `help` for examples and `quit` to save and exit. Basic movement
follows connected routes; for example, reach the clinic before traveling to the
observatory.

## Playtest build for friends (Windows)

A friend gets one zip (or one installer), with nothing else to install:

```sh
python tools/build_b1.py          # dist/NEBULA/, dist/NEBULA-b1-windows.zip, dist/NEBULA-Setup.exe
```

It needs Godot 4.8 with its export templates (pass `--godot PATH` for the console
build, or set `NEBULA_GODOT`) and, for the installer, Inno Setup 6 (`--iscc PATH`;
`--no-installer` skips it). It downloads the official Windows embeddable Python and the
official standalone Ollama once into `build-cache/`, checking their SHA-256 against the
values pinned in the script, exports the game with the "Windows Desktop" preset, and
assembles:

```
NEBULA/
  NEBULA.exe          the exported Godot game
  app/                server.py, main.py, game/, config/
  runtime/python/     embeddable Python (its ._pth file adds ..\..\app)
  runtime/ollama/     standalone Ollama
  licenses/           Llama 3.2 license and NOTICE, Ollama, Python, Godot
  HOW-TO-PLAY.txt     for players: system needs, first launch, controls, feedback
```

`build-cache/` and `dist/` are git-ignored: no zip, runtime or model is committed.
Fill in the feedback line in `tools/HOW-TO-PLAY.txt` before sending a build.

**In a build the local AI is required.** `NEBULA.exe` always starts its own server,
with the bundled Python, `--save-path %APPDATA%\NEBULA\saves\game_state.json` and
`--require-ai`. The server (`game/ai/runtime.py`) reuses an Ollama already running on
`127.0.0.1:11434` only if it already has `llama3.2:3b`; otherwise it starts the build's
own Ollama hidden, on a free loopback port, with its models in
`%LOCALAPPDATA%\NEBULA\models` (never the player's own Ollama models), inside a
Windows job object so it ends with the server. On first launch the model manager
downloads the model (about 2 GB) with a progress bar on the loading screen. If Ollama
can't start, the model can't be downloaded, or the PC fails the RAM or disk checks, the
loading screen blocks with what to do and Retry. The per-line safety fallback stays: an
AI line that fails validation is still replaced by the designer line. Running from the
editor, the terminal game and the tests keep simple mode when Ollama is missing.

Saves and settings live in the per-user folders, so a newer build keeps them. The
installer (`installer/nebula.iss`) installs per user without admin rights into
`%LOCALAPPDATA%\Programs\NEBULA`, adds a Start menu entry and an optional desktop
shortcut, shows the licenses, and registers an uninstaller that removes the game files
and asks separately before deleting the save and settings and the downloaded AI model.
The build is not signed, so Windows SmartScreen may warn ("More info", then "Run anyway").

NEBULA is **Built with Llama**: Llama 3.2 is licensed under the Llama 3.2 Community
License, Copyright © Meta Platforms, Inc. All Rights Reserved. The license, its notice
file and the other licenses are in `licenses/`.

## Play in Godot

You need Python 3 and Godot 4.8. Ollama is optional: without it, characters answer
with their designer lines ("simple mode").

1. Start Ollama if you have it.
2. Open `godot/project.godot` in Godot 4.8 (Import, then select the file) and press F5.

That's all: the game starts the Python server itself, in the background with no
terminal window, while it shows "Waking up Lumen…" and whether the local AI was
found. Python owns all game truth; Godot only draws it. When you quit, the game
stops the server it started (and only that one).

Then the title screen: Continue (when there is a saved game), New Game, Settings and
Quit, with the mouse, the keyboard (arrows and Enter) or touch. A new game opens with
the story; Continue says where you resume. When you find Dr. Voss, the ending screen
shows the ending, a summary of how you solved it (your path, evidence found and
actions taken) and the credits, with Play again and Back to title.

**Starting the server by hand** (for development, or to watch its output): run
`python server.py` from this folder before pressing F5. The game finds it and uses it
instead of starting its own. It listens only on `127.0.0.1:8765`; with `--port N`,
start Godot with `-- --port=N` (for example `Godot.exe --path godot -- --port=N`).
`--save-path FILE` plays from another save file (the default is `saves/game_state.json`).

**Settings.** The game looks for `python` on the PATH (also `py` on Windows, `python3`
elsewhere). To use another Python, set its full path under Settings on the title screen
(or on the error screen, if Python isn't found). It is kept in Godot's user settings
(`user://settings.cfg`, key `launcher/python`), as is `launcher/project` for the folder
that holds `server.py` (by default, the folder above `godot/`). Godot's user folder is
`%APPDATA%\NEBULA` (a custom user folder), so settings and notebook marks live there.

**If it doesn't start**, the game says why instead of crashing:

| Message | What to do |
| --- | --- |
| Python wasn't found | Install Python 3 from python.org (tick "Add python.exe to PATH"), or type the path to `python.exe`, then Retry. |
| NEBULA is already running | The terminal game (or a server) has the save open. Close it, then Retry. |
| Your save couldn't be loaded | The save was left untouched; move or repair the file it names. |
| The NEBULA server didn't start | Its last lines are shown; fix what they say, then Retry. |

Lumen is a top-down map: Town Square, the road to the North Clinic, the hill path to
the Hilltop Observatory, and a ridge path blocked by storm debris.

| Control | Keyboard | Touch |
| --- | --- | --- |
| Walk | WASD or arrow keys | On-screen joystick |
| Talk to someone, use an object | E or Space when the prompt shows | Interact button |
| Notebook (clues, and statements with who said them; new entries are marked) | N | Notebook button |
| Hint | H | Hint button |
| Pause menu (New game, settings, Quit) | Esc | Menu button |

### Portraits

The dialogue box shows the character's portrait, and the ending screen shows Dr. Voss.
The portraits were made with ChatGPT image generation and live in
`godot/assets/portraits/` as `<portrait id>_<expression>.png` (512 x 512):

| File | Character | Shown when |
| --- | --- | --- |
| `mara_vale_neutral.png` | Mara Vale | Usually. |
| `mara_vale_thinking.png` | Mara Vale | In the reply where she makes her deduction (Path B). |
| `sami_reed_nervous.png` | Sami Reed | Before his confession. |
| `sami_reed_relieved.png` | Sami Reed | After his confession. |
| `sami_reed_neutral.png` | Sami Reed | Not used by the rules yet; the fallback. |
| `orin_bell_neutral.png` | Orin Bell | At first. |
| `orin_bell_uneasy.png` | Orin Bell | While confronted, or once the player holds 2 or more of his evidence (before he confesses). |
| `orin_bell_ashamed.png` | Orin Bell | After his confession. |
| `voss_neutral.png` | Dr. Elian Voss | On the ending screen. |

Python works out the expression from the story with every reply; the AI never picks
one. "thinking…" shows in the dialogue box while a reply is on its way.

Walking into the next place asks the game to move you there; if it refuses, you stay
put and its reply is shown. Talking opens a dialogue box: type what you say, and use
Show to present a clue or statement from your notebook. Typing is only for talking.
The touch controls appear on touch screens; turn them on from the pause menu to try
them with the mouse. New game asks first and keeps the current save as a dated backup.

The terminal game and the server share `saves/game_state.json`, and only one of them
can run at a time. If the server stops while you play, the screen says so and Retry
starts it again. The game is saved after every action.

Run the tests with:

```sh
python -m unittest discover -v
```

The Godot tests run the Godot console build headless when it is found in
`D:/Tools/Godot` or your Downloads folder, or at the path in the `NEBULA_GODOT`
environment variable; otherwise they are skipped. They use temporary saves only: a
headless run never starts a server without `--save-path`.

The local model interprets free-form input into a constrained action proposal. The
Python game engine validates the proposal and applies allowed changes; the model
cannot execute actions or generate story events. Story responses remain
deterministic. Compound requests are validated in order against a draft state and
committed only if every step is allowed. Existing saves and action history remain
in the normal game-state JSON file; model files are managed by Ollama separately.

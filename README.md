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
- `godot/` is the Godot 4 project for the walkable 2D screen. It is presentation only:
  it draws what the Python server sends and sends what the player does. Its storm-night
  art is drawn in code (shapes, gradients, shaders) with CC0 sounds; see `godot/ASSETS.md`.
  Brightness, volume, "reduce flashing" and touch controls are set in its pause menu;
  the Story button rereads the objective and opening.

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

## Play in Godot

The Godot screen needs the Python server running; Python owns all game truth.

1. Start Ollama (optional: without it, characters answer with their designer lines).
2. From this folder, start the server and leave it running:

   ```sh
   python server.py
   ```

   It listens only on `127.0.0.1:8765`. Use `--port N` for another port, then
   start Godot with `-- --port=N` (for example `Godot.exe --path godot -- --port=N`).
3. Open `godot/project.godot` in Godot 4.8 (Import, then select the file) and press Play (F5).

Lumen is a top-down map: Town Square, the road to the North Clinic, the hill path to
the Hilltop Observatory, and a ridge path blocked by storm debris.

| Control | Keyboard | Touch |
| --- | --- | --- |
| Walk | WASD or arrow keys | On-screen joystick |
| Talk to someone, use an object | E or Space when the prompt shows | Interact button |
| Notebook (clues and statements) | N | Notebook button |
| Hint | H | Hint button |
| Pause menu (New game, touch controls, Quit) | Esc | Menu button |

Walking into the next place asks the game to move you there; if it refuses, you stay
put and its reply is shown. Talking opens a dialogue box: type what you say, and use
Show to present a clue or statement from your notebook. Typing is only for talking.
The touch controls appear on touch screens; turn them on from the pause menu to try
them with the mouse. New game asks first and keeps the current save as a dated backup.

The terminal game and the server share `saves/game_state.json`, and only one of them
can run at a time. If the server isn't running, the Godot screen says so; start it
and press Retry. The game is saved after every action.

Run the tests with:

```sh
python -m unittest discover -v
```

The Godot tests run the Godot console build headless when it is found in
`D:/Tools/Godot` or your Downloads folder, or at the path in the `NEBULA_GODOT`
environment variable; otherwise they are skipped.

The local model interprets free-form input into a constrained action proposal. The
Python game engine validates the proposal and applies allowed changes; the model
cannot execute actions or generate story events. Story responses remain
deterministic. Compound requests are validated in order against a draft state and
committed only if every step is allowed. Existing saves and action history remain
in the normal game-state JSON file; model files are managed by Ollama separately.

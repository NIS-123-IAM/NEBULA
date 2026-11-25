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
- `game/engine.py` separates natural-language action interpretation, world-rule
  validation, and deterministic story response generation. Every attempt is logged,
  including actions the current prototype cannot execute.
- `game/state_store.py` reads and writes JSON saves with a schema version.
- `tests/test_state.py` covers valid and invalid actions and save/load behavior.
- `saves/` is the default save location; the save file is generated when you play.

## Run

From this folder, start the game with:

```sh
python main.py
```

Enter actions such as `look around`, `go to the clinic`, `talk to Sami`, or
`investigate`. Type `help` for examples and `quit` to save and exit. Basic movement
follows connected routes; for example, reach the clinic before traveling to the
observatory.

Run the tests with:

```sh
python -m unittest discover -v
```

The action interpreter and response generator are deterministic in this version.
Their separate functions leave a clear integration point for future AI-generated
interpretation or story responses without requiring an AI service now.

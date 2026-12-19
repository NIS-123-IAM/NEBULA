# NEBULA — Project Context

## 1. The vision

NEBULA is a game where the **AI is a hidden story director, not a helper**.

- The player **moves and acts freely** within the game's rules, like other RPGs. They are free to explore and choose, but bounded by what the game allows.
- The **designer sets the final goal.** The **AI creates the story path** to it while the game runs: new events, situations and character reactions based on what the player does.
- Every player reaches the same intended goal through a **different, generated route**.
- The **game engine owns the truth.** Everything the AI creates is a proposal that the engine checks before it happens.

The game is built in two stages. Stage 1 is the current focus.

| | **Stage 1: 2D (now)** | **Stage 2: 3D (later, final version)** |
|---|---|---|
| Engine | **Godot** | To be decided (Godot 3D, Unity or Unreal) |
| Players | **Single-player** | **Multiplayer RPG** |
| Story | **A little written story** ("Lumen") | **Very little story** |
| Structure | One mystery with a fixed goal | **Jobs from a guild** (e.g. find a missing doctor, solve a mystery case); possibly a **police version** with cases instead of a guild. To be decided after the 2D game works. |
| Player freedom | Free to think and act differently; the AI director makes new paths | Same, at a larger scale |
| Help | **Hints:** designer-written plus AI-generated. The player **never gets completely stuck**, but still has to think. | **No hints.** Only a **how-to-play tutorial** (controls, systems, goals), like BGMI and similar games. Players can get stuck; working it out is part of the challenge. |
| Movement | Normal game controls (click, keys, touch) | Normal game controls |
| Typing | **Only to talk to NPCs** | Only to talk to **NPCs and other players** |
| Art | 2D art | 3D models made in **Blender** |

**Priority:** get the 2D game running exactly as intended before designing 3D details.

## 2. Stage 1 story: "Lumen"

- **Premise:** A storm has passed over the small town of Lumen. Scientist **Dr. Elian Voss** is missing, and the townspeople disagree about when anyone last saw him.
- **Goal:** Find Dr. Elian Voss.
- **Player start:** Town Square.

### Locations and routes

| ID | Name | Description | Connections | Designed clue |
|---|---|---|---|---|
| `town_square` | Town Square | A rain-darkened square surrounded by shuttered shops. | clinic | `square_notice`: a damp notice says Dr. Voss was expected at the clinic after dusk. |
| `clinic` | North Clinic | A modest clinic with a generator humming in the back room. | town_square, observatory | `clinic_log`: the visitor log has a torn page covering the hour Dr. Voss arrived. |
| `observatory` | Hilltop Observatory | A small observatory overlooking the roofs of Lumen. | clinic | `observatory_signal`: a receiver recorded a brief signal from beyond the town limits. |

The route is Town Square ↔ North Clinic ↔ Hilltop Observatory.

### Characters

| ID | Name | Role | Location | Personality | What they know |
|---|---|---|---|---|---|
| `mara_vale` | Mara Vale | Town coordinator | Town Square | Practical and watchful; organizes the town during emergencies. | Dr. Voss had been asking about unusual readings outside Lumen. |
| `sami_reed` | Sami Reed | Clinic technician | North Clinic | Patient and precise; maintains the clinic's equipment. | The storm disrupted the clinic's power; doesn't remember Dr. Voss leaving. |
| `orin_bell` | Orin Bell | Observatory keeper | Hilltop Observatory | Curious and reserved; catalogs every signal. | A signal appeared around the time Dr. Voss disappeared; its source is unclear. |

Stage 1 scope stays small: these three locations, three characters and one mystery, finished and polished.

## 3. Design decisions

1. **The AI assembles story; it doesn't write it freely.** The designer creates building blocks: event types, clue types, character reactions, and places a clue can turn up. The AI director chooses and combines them based on what the player did, and the engine validates each choice. This keeps generated paths consistent and testable. A small local model cannot reliably invent a coherent mystery on its own.
2. **The goal must always stay reachable.** The engine checks that a path to the goal still exists. If the player blocks a route (for example, angers a character who holds key information), the director creates another route to the same information, such as a note, another witness or a log. This is the director's core job.
3. **Hints come in levels, triggered by how stuck the player is** (2D only). Track time and actions without progress. Give a vague nudge first, then a clearer one, never the answer. Designer-written hints come first; AI hints are added only when those run out.
4. **Typing is for conversation only.** Movement uses normal controls, so the AI doesn't interpret movement. It understands what the player says to NPCs and generates NPC replies from that NPC's own memory and knowledge.
5. **Keep logic separate from visuals,** so the core (rules, knowledge, memory, director) can carry over from 2D to 3D.
6. **One authority owns the truth.** The same principle prepares the game for 3D multiplayer, where a server decides what is real and players send requests.
7. **Hinglish is written by the designer, for now.** The AI speaks only in English mode; turning it on in Hinglish needs a model that passes the live tests.
8. **Decide later how players get the AI.** Development uses Ollama locally (about 8 GB RAM). A release needs a bundled model or a cloud option; the provider interface already supports swapping providers.

## 4. Core architecture rules (do not break these)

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

## 5. Current code (Python prototype)

- **Stack:** Python 3 (standard library, `unittest`); Ollama with `llama3.2:3b`, configured in `config/ai.json`; terminal interface (`python main.py`).
- **Repository:** github.com/NIS-123-IAM/NEBULA. `main` holds phase 1 (46 tests). `milestone-3.2` holds the knowledge and memory work. Fix branches build on it: `fix/current-location`, then `fix/input-loop`, then `fix/3.2-verification`.
- **Typed movement is temporary.** The terminal prototype has no controls, so moving is typed for now. In Godot, movement uses controls, and the AI's job narrows to conversation and story direction. Keep fixes to the typed movement parser small.

| File | Purpose |
|---|---|
| `main.py` | Terminal loop, saves after each action, handles clarification follow-ups |
| `game/content.py` | Locations, characters, clues, opening, objective |
| `game/models.py` | `Action`, `ActionRecord`, `GameState` |
| `game/state.py`, `game/state_store.py` | State helpers and versioned JSON saves |
| `game/engine.py` | Deterministic parser, natural-language fallback, negation handling, validation, transactional compound actions |
| `game/ai/contracts.py` | Provider-neutral request, proposal and interpretation types |
| `game/ai/ollama_provider.py` | Structured-output calls to Ollama |
| `game/ai/model_manager.py` | Model download, resource checks, digest verification |

**Local work not yet on GitHub (Milestone 3.2):** `game/knowledge.py` with immutable, event-linked knowledge and an append-only memory ledger per character; validated "inform" actions; save schema v3 with v1/v2 migration; 87 tests. This should be committed to a branch so GitHub matches what actually runs.

## 6. Roadmap

### Done
- **Phase 1 prototype:** terminal game, three locations, three characters, clues, versioned saves.
- **Local AI integration:** Ollama interprets natural language into validated actions, including compound actions, negation handling and clarification questions.
- **Milestone 3.2 (implemented, under verification):** character-specific knowledge and memory.
- **Milestone 3.3 (done, 312 tests):** the Lumen story from NEBULA-story.md, playable to the end without the AI. The Old Relay Station opens by Path A (Orin confesses when confronted while the player holds 3 of 4 pieces of evidence) or Path B (Mara names it when told about the signal); finding Voss shows the ending for that path. NPCs answer in character with AI lines built from their own memories, which Python validates against secret term lists before they are shown, falling back to designer lines. Also: name and verb typo handling, "where is everyone", and tiered designer hints. Save schema v4.
- **Godot G1 (done):** Python bridge and the first playable Godot screen. `server.py` serves the game as a local JSON service on 127.0.0.1 (state, clicks, typed input, new game) through the same validated session as the terminal; Godot in `godot/` is a walkable top-down Lumen on a storm night (art drawn in code, with 2D lights, rain, fog, lightning and CC0 sounds; brightness, volume and "reduce flashing" settings; optional character portraits; name labels over spots and people, with used spots marked done from /state; place signs at entrances; the opening story in a centred panel that the Story button reopens): walking into the next place sends a move that Python validates, storm debris blocks the ridge until /state opens the Old Relay Station, people and objects are used with E (or touch controls), and a dialogue box sends typed lines and shown evidence to one character. Godot is presentation only. One game process per save.
- **Godot G2 (done): story-driven portraits.** Nine portraits made with ChatGPT image generation (512 px in the repo; 1024 px originals kept outside it): Mara (neutral, thinking), Sami (neutral, nervous, relieved), Orin (neutral, uneasy, ashamed) and Dr. Voss (neutral, on the ending screen). The rules are in NEBULA-story.md ("Portraits and expressions") and `content.py` (`PORTRAITS`); `game/portraits.py` works them out from the story state and the reply's events, and talk, say and show replies carry the character's expression. The dialogue shows it (falling back to neutral) and a "thinking…" line while a reply is on its way. `.gitattributes` keeps Godot's `project.godot` and `.import` files LF.
- **Godot G3 (done): a complete game shell.** One-click start: pressing F5 in Godot uses a running NEBULA server or starts `server.py` itself (hidden, on a free loopback port, with `--save-path` and `--exit-with-stdin`), shows "Waking up Lumen…" with the AI status, explains failures in plain words (Python missing, save locked, server stopped), and on quit stops only the server it started. A title screen over stormy Lumen (Continue only when a save exists, New Game with the server's question and a backup, Settings, Quit; mouse, keyboard and touch). An ending screen with the ending, a summary from Python (path, evidence found of 7, actions taken) and credits (Corelight Games, the CC0 sounds), with Play again and Back to title. A paper notebook with Clues and Statements (who said them) and "new" marks. New endpoints: `/hello`, `/title`, `/continue`; the state gains `ending` and notebook `kind`/`source`. Python still owns all text and numbers.
- **Build B1 (done): a Windows playtest build for friends.** `tools/build_b1.py` makes `dist/NEBULA-b1-windows.zip` (about 1.85 GB) and `dist/NEBULA-Setup.exe` (about 1.6 GB, Inno Setup, per user, no admin) from the repo: the exported Godot game, the official embeddable Python and standalone Ollama (SHA-256 pinned), the licenses (Llama 3.2 license and NOTICE, Ollama, Python, Godot) and HOW-TO-PLAY.txt. In a build the local AI is required: `server.py --require-ai` reuses the player's Ollama only if it has llama3.2:3b, otherwise starts the bundled one hidden on a private port with models in `%LOCALAPPDATA%\NEBULA\models`, and downloads the model on first launch with a progress bar (about 80 s here); failures block with what to do. Saves and settings live in `%APPDATA%\NEBULA`; nothing is written into the install folder. "Built with Llama" in the credits and docs.
- **U1 (done): updates for players who have a build.** One version number (`game/version.py`, 0.2.0-b2), shown on the title screen. The Godot game is exported as `NEBULA.pck` beside an unchanging `NEBULA.exe`, and every build writes `version.json` (each file's SHA-256) and is archived in `build-cache/releases/<version>/`. `tools/build_update.py` makes an update installer with only the changed files (b1 to b2: 34 MB, versus 1.6 GB for the full installer) that keeps saves, settings, the model and the runtimes. The title screen shows "Version X is available." with a Download button when GitHub Releases has a newer version; it never downloads anything, fails quietly offline, and can be turned off in Settings. A real b1 save is a test fixture, and `tools/check_update.py` tests install, play, update and play on, end to end.
- **L1 (done, branch `l1-hinglish`): the game in Hinglish.** A Language button (title screen, Settings, pause menu) switches between English and Hinglish (Hindi in English letters) at any time; the choice is a user setting, and saves and world truth stay in English. Every text goes through one lookup by its English wording, with verb forms that follow the speaker's gender. **Hinglish uses written designer lines only, not the AI** (decided 17 December 2026): in live runs llama3.2:3b's Hinglish was too often confused or a false clue, and took about 1.8 s per reply on the GPU and 14 s on CPU-only (English: 1 s and 8 s). Instead, Python matches what the player typed, in English or Hinglish and any common spelling, to a topic and picks one of 55 topic lines. The Hinglish AI replies, their secret-word lists and a second check that translates each line to English are in the repo, switched off (`HINGLISH_AI` and `TRANSLATION_CHECK` in `game/dialogue.py`), for a better model later. All 305 lines were reviewed in HINGLISH-REVIEW.md and are in the game (`game/hinglish.json`, `godot/scripts/labels_hi.gd`, and the "Hinglish text" section of NEBULA-story.md). Ships in 0.2.0-b2.

### Fix first
**Milestone 3.2 verification findings**
1. **P1:** Information can be shared without the player actually asking. "What if I tell Mara about…" and "Does Mara know…?" were treated as sharing.
2. **P1:** `CharacterMemoryStore.append()` trusts caller-supplied event IDs and can add memories with no real evidence.
3. **P1:** If recording the action history fails, world changes stay committed. The history write must be inside the transaction.
4. **P2:** A knowledge item's source event is checked for existence but not for meaning. Correction links aren't checked either.
5. **P2:** Migration can carry v3 fields into v2 saves, and a v3 save missing memory data loads silently as empty.
6. **P2:** Retrieved claims don't show the original claimant.

**Gameplay bugs**
- Fixed on `fix/current-location`: moving to your current location now says "You're already at <place>."
- Open (`fix/input-loop`): AI clarification questions chain into an endless loop. Control words and typos ("cancel", "cancle", "stop", "q") and empty input get sent to the AI. "No direct route" doesn't list reachable places. Route questions ("how do I get there?") get no useful answer.

### Next (core systems, still in Python)
- **Milestone 3.4, relationships:** trust, suspicion, cooperation, fear and similar values.
- **Milestone 3.5, AI story director:** the AI assembles new events and paths from designer-made building blocks; the engine validates them and guarantees the goal stays reachable.
- **AI hints:** AI-written hints after the designer hints run out (designer hints are done in 3.3).
- **Deferred on purpose:** semantic search, a vector database, more MCP integrations.

### Stage 1: 2D game in Godot
- ~~Bring the core into Godot: port it, or connect to it as a local service.~~ Done in G1: Godot connects to the Python core as a local service.
- ~~Movement and exploring with normal controls; a typing box only for NPC conversation.~~ Done in G1.
- ~~A game shell someone else can start without a terminal.~~ Done in G3; bundled with Python and Ollama in B1.
- Playtest with a few people; watch where they get stuck or bored.

### Stage 2: 3D multiplayer RPG (decide details after 2D works)
- Choose the engine. Blender for art.
- Guild or police job system; very little story; tutorial only, no hints.
- Multiplayer: server-owned truth, synced state, an AI director that builds story for a group.
- Decide how players get the AI (bundled or cloud).

## 7. Tools and workflow

- **Claude Project (this one):** design, planning, reviewing code reports, writing prompts for Claude Code.
- **Claude Code in VS Code:** all code changes, tests and commits in the real repo.
- **Godot:** Stage 1 2D game.
- **Blender:** Stage 2 3D models and art, possibly driven with the Blender MCP add-on.
- **Ollama:** local AI runtime.
- Used earlier: ChatGPT for planning and Codex for implementation.

### Working rules for code changes
- Work on a branch. Never commit or push without the developer's approval.
- Run the full test suite and `git diff --check` after every change, and report the result.
- Add regression tests for every bug fixed.
- Never modify or commit the personal save file in `saves/`.
- Fix only what was asked. Don't weaken validation or transaction guarantees.
- Solutions must work for every location and character, never hardcoded for one case.
- Verify AI features with live Ollama runs, not just mocked tests, before calling them done.

# Assets

## Art: drawn in code

There are no image files. Everything in the world is drawn in code with smooth
shapes, gradients and shaders:

| What | Where |
| --- | --- |
| Palette, light and glow textures, shared materials | `scripts/art.gd` |
| Buildings, lamps, props, spot objects, debris, broken tower | `scripts/scenery.gd` |
| People and their walk and idle animations | `scripts/figure.gd` |
| Pines and grass tufts (bent by the wind) | `scripts/foliage.gd`, `shaders/sway.gdshader` |
| Wet ground: forest floor, grass, dirt, cobbles | `shaders/ground.gdshader` |
| Puddles with rain ripples that catch the lights | `shaders/puddle.gdshader` |
| Fog, thickest on the ridge | `shaders/fog.gdshader` |
| Darkness, rain, splashes, lightning, sounds | `scripts/atmosphere.gd` |

Where each piece stands, and how each character looks, is in
`scripts/level_lumen.gd`.

## Portraits (optional)

The dialogue box shows a portrait from `assets/portraits/` when one exists:
`<character_id>_<expression>.png`, for example `mara_vale_neutral.png`.
Expressions are `neutral`, `nervous`, `uneasy` and `relieved`. A missing
expression falls back to `neutral`, then to no portrait. For now the dialogue
always asks for `neutral`. No portraits are included yet.

## Sounds

All CC0 1.0 (public domain); downloaded on 2026-12-11 from the pages below.
CC0 needs no credit; we credit the authors anyway.
The ending screen's credits come from `game/credits.py`, which a test keeps
in step with this table.

| File | Title | Author | Licence | Source | Notes |
| --- | --- | --- | --- | --- | --- |
| `assets/sounds/rain_loop.ogg` | AMB Rain Loop 1 | kresiek-the-furry | CC0 1.0 | https://opengameart.org/content/amb-rain-loop-1 | Unchanged (`amb_rain_loop_1.ogg`). Loops. |
| `assets/sounds/rain_thunder.ogg` | Rain + Long Thunder | wuxiascrub | CC0 1.0 | https://opengameart.org/content/rain-long-thunder | Unchanged. The game plays the thunderclap from 19 s and fades it out. |
| `assets/sounds/wind_loop.wav` | Mild Wind Background Noise | bashar3a | CC0 1.0 | https://opengameart.org/content/mild-wind-background-noise | Cut from `wind background noise 2.wav` (see below). Loops. |

`wind_loop.wav` was made from the original 44.1 kHz stereo file: 20 seconds
taken from 45% of the way in, mixed down to mono, resampled to 22,050 Hz
16-bit, and its end crossfaded into its start so it loops without a click.

SHA-256 (first 16 hex digits): `rain_loop.ogg` ae578791d46218d1,
`rain_thunder.ogg` 9499fd1aefa3b5d8, `wind_loop.wav` 24c0146bb99dceec.

"""Credits for the ending screen.

The sounds must match the table in godot/ASSETS.md (a test checks it).
"""

from typing import Any

TEAM = "Corelight Games"
MADE_WITH = "Made with Godot, Python, Ollama and Claude"
SOUNDS = (
    {
        "title": "AMB Rain Loop 1",
        "author": "kresiek-the-furry",
        "license": "CC0 1.0",
        "url": "https://opengameart.org/content/amb-rain-loop-1",
    },
    {
        "title": "Rain + Long Thunder",
        "author": "wuxiascrub",
        "license": "CC0 1.0",
        "url": "https://opengameart.org/content/rain-long-thunder",
    },
    {
        "title": "Mild Wind Background Noise",
        "author": "bashar3a",
        "license": "CC0 1.0",
        "url": "https://opengameart.org/content/mild-wind-background-noise",
    },
)


def credits() -> dict[str, Any]:
    return {"team": TEAM, "made_with": MADE_WITH, "sounds": [dict(sound) for sound in SOUNDS]}

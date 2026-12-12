# Licenses shipped with the NEBULA build

The build script (`tools/build_b1.py`) copies these into the build's `licenses/` folder,
together with two files it writes from the exact binaries it ships:

| File in the build | What it covers | Where it comes from |
| --- | --- | --- |
| `LLAMA-3.2-LICENSE.txt` | The Llama 3.2 model (llama3.2:3b), downloaded on first launch: the Llama 3.2 Community License and its Acceptable Use Policy | `ollama show llama3.2:3b --license`, kept verbatim |
| `NOTICE.txt` | The attribution notice the Llama 3.2 license requires in a "Notice" text file | Section 1.b.iii of that license |
| `OLLAMA-LICENSE.txt` | Ollama (MIT), in `runtime/ollama/` | github.com/ollama/ollama, the tag of the bundled version |
| `PYTHON-LICENSE.txt` | The Windows embeddable Python (PSF License), in `runtime/python/` | `LICENSE.txt` inside the official embeddable zip |
| `GODOT-LICENSE.txt` | The Godot Engine (MIT) and the third-party parts compiled into it | Written by `tools/godot_licenses.gd` from the exporting Godot |

The Ollama Windows zip also contains GPU libraries from NVIDIA and others, shipped
unchanged as Ollama publishes them, under their own terms.

NEBULA is "Built with Llama": that line is shown in the ending credits, the README
and HOW-TO-PLAY.txt, as the Llama 3.2 license asks.

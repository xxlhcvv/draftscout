# How DraftScout was built with JetBrains tools

PyCharm (with AI Assistant / Junie) is the primary IDE for this project.
Concrete, checkable artifacts in this repo:

- `.run/backtest.run.xml`, `.run/pipeline.run.xml` and `.run/scout.run.xml`
  (the Scout configuration runs `src/scout.py --demo` and prints the
  scouting card in the IDE run console) — shared PyCharm run
  configurations. Open the project and both appear in the run dropdown;
  `pipeline` reads `STL_DATA_DIR`, `backtest` reproduces the headline table.
- `requirements.txt` — PyCharm's "create virtual environment from
  requirements.txt" flow provisions the interpreter (Python 3.12) and the
  two dependencies (orjson, zstandard) in one click.
- The web demo is previewed from inside the IDE (HTML preview on
  `web/index.html`) and served locally for the removal-effect panel.

Debugging story worth showing in the demo video: GRID event files contain
duplicated session replays — the same game appears twice with identical
draft actions. A conditional breakpoint in `src/pipeline.py`
(`segment_games`, champion already seen in the current game) catches the
replay live; the fix restarts that game instead of double-counting it.
That is why valid games (1,696) differ from raw games (1,736).

Profiling: the pipeline streams 745 `.jsonl.zst` files. The hot path is
JSON parsing of huge state payloads, so `iter_draft_actions` pre-filters
raw lines for draft event types before calling orjson. Full pipeline runs
in about a minute on a laptop; the profiler flame graph shows decompression
and the pre-filter, not the model code, as the top frames.

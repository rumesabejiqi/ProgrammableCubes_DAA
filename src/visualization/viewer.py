"""Self-contained interactive HTML viewer of an assembly (Phase 9).

``save_viewer(replay, path)`` writes ONE html file with the replay data embedded. It needs no
internet connection and no library: open it in any browser (useful for a presentation).
The page re-plays the commands from the verified Replay; it does not simulate anything itself,
so it can only show moves that ESA's simulator accepted.
"""

from __future__ import annotations

import json
from pathlib import Path

from matplotlib.colors import to_hex

TEMPLATE = Path(__file__).with_name("viewer_template.html")


def viewer_data(replay) -> dict:
    d = replay.data
    return {
        "name": d.name,
        "n": d.num_cubes,
        "lmax": d.max_cmds,
        "f0": d.fitness_offset,
        "types": [int(t) for t in d.initial_types],
        "colours": [to_hex(c) for c in d.colours],
        "colourNames": list(d.colours),
        "initial": [[int(v) for v in p] for p in replay.initial],
        "target": [[int(p[0]), int(p[1]), int(p[2]), int(t)] for p, t in zip(d.target_positions, d.target_types)],
        "moves": [[cube, cmd, *dst] for cube, cmd, _, dst in replay.moves],
        "correct": [int(c) for c in replay.correct],
        "fitness": replay.official_fitness,
        "footer": ("Simulator, data and cube colours: ESA Advanced Concepts Team, SpOC 3 Programmable Cubes "
                   "(github.com/esa/SpOC3, GPL-3.0). Solution: MAPLE (this project). "
                   "Commands 0/1 pivot around z, 2/3 around x, 4/5 around y; even = counter-clockwise."),
    }


def save_viewer(replay, path: Path) -> Path:
    data = json.dumps(viewer_data(replay), separators=(",", ":")).replace("</", "<\\/")
    html = TEMPLATE.read_text(encoding="utf-8")
    html = html.replace("__TITLE__", f"{replay.data.name} – MAPLE assembly replay").replace("__DATA__", data)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    return path

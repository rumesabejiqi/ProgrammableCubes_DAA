"""Phase 2: analyse the three official scenarios and draw them.

Run from the project root:
    .\\.venv\\Scripts\\python.exe -m experiments.phase2_analysis

Writes results/phase2/summary.json and PNG figures. Every number comes from the
official data and simulator; nothing is estimated.
"""

from __future__ import annotations

import json
import time
from collections import Counter
from pathlib import Path

import numpy as np

from src.core.moves import can_detach, legal_moves
from src.core.official import PROBLEMS, OfficialEvaluator
from src.evaluation.metrics import best_possible_fitness, l1_assignment_lower_bound, target_mask
from src.visualization.plot3d import save_initial_vs_target, save_start_overlap

OUT = Path(__file__).resolve().parents[1] / "results" / "phase2"


def analyse(name: str) -> dict:
    ev = OfficialEvaluator(name)
    d = ev.data
    ens = ev.new_ensemble()

    mask = target_mask(d.initial_positions, d.initial_types, d.target_positions, d.target_types)

    t0 = time.perf_counter()
    detachable = [c for c in range(d.num_cubes) if can_detach(ens, c)]
    t_detach = time.perf_counter() - t0

    t0 = time.perf_counter()
    moves = legal_moves(ens)
    t_moves = time.perf_counter() - t0
    kinds = Counter(m.kind for m in moves)

    lb = l1_assignment_lower_bound(d)
    init_set = {tuple(p) for p in d.initial_positions.tolist()}
    target_set = {tuple(p) for p in d.target_positions.tolist()}

    save_initial_vs_target(d, OUT / f"{name}_initial_vs_target.png")
    save_start_overlap(d, mask, OUT / f"{name}_target_overlap_at_start.png")

    return {
        "problem": name,
        "num_cubes": d.num_cubes,
        "num_cube_types": d.num_cube_types,
        "cubes_per_type": np.bincount(d.target_types).tolist(),
        "max_cmds": d.max_cmds,
        "initial_bbox": [d.initial_positions.min(0).tolist(), d.initial_positions.max(0).tolist()],
        "target_bbox": [d.target_positions.min(0).tolist(), d.target_positions.max(0).tolist()],
        "cells_shared_by_initial_and_target_any_type": len(init_set & target_set),
        "C0_correct_at_start": int(mask.sum()),
        "detachable_cubes": len(detachable),
        "blocked_by_connectivity": d.num_cubes - len(detachable),
        "cubes_with_a_legal_move": len({m.cube for m in moves}),
        "legal_moves_total": len(moves),
        "legal_moves_traversal": kinds.get("traversal", 0),
        "legal_moves_pivot": kinds.get("pivot", 0),
        "seconds_connectivity_all_cubes": round(t_detach, 4),
        "seconds_enumerate_all_legal_moves": round(t_moves, 4),
        "lower_bound_total_L1": lb["min_total_L1"],
        "lower_bound_commands": lb["min_commands"],
        "best_fitness_possible_at_lower_bound": round(best_possible_fitness(d, lb["min_commands"]), 6),
        "value_of_one_cube_in_commands": round(9 * d.max_cmds / d.num_cubes, 1),
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for name in PROBLEMS:
        r = analyse(name)
        rows.append(r)
        print(json.dumps(r, indent=2))
    (OUT / "summary.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(f"\nSaved {OUT / 'summary.json'} and figures in {OUT}")


if __name__ == "__main__":
    main()

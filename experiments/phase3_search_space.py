"""Phase 3: how big is the search space? Exact log10 counts from the official data.

Run from the project root:
    .\\.venv\\Scripts\\python.exe -m experiments.phase3_search_space
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from src.core.official import PROBLEMS, load_problem_data

OUT = Path(__file__).resolve().parents[1] / "results" / "phase3"
LN10 = math.log(10)


def log10_multinomial(counts) -> float:
    """log10( N! / (n_1! n_2! ... n_K!) ) using lgamma (no overflow)."""
    n = sum(counts)
    return (math.lgamma(n + 1) - sum(math.lgamma(c + 1) for c in counts)) / LN10


def log10_geometric_sum(base: int, max_len: int) -> float:
    """log10( sum_{L=0}^{max_len} base^L ) = log10( (base^(max_len+1) - 1) / (base - 1) )."""
    return ((max_len + 1) * math.log(base) - math.log(base - 1)) / LN10  # the -1 is negligible here


def analyse(name: str, legal_moves_at_start: int, lower_bound_cmds: int) -> dict:
    d = load_problem_data(name)
    counts = np.bincount(d.target_types).tolist()
    return {
        "problem": name,
        # Decision space: every chromosome the bounds allow (each pair: N cubes x 6 commands).
        "log10_chromosomes": round(log10_geometric_sum(6 * d.num_cubes, d.max_cmds), 1),
        # Ways to put the given cube types onto the target shape alone (exact, a lower bound on states).
        "log10_type_arrangements_on_target_shape": round(log10_multinomial(counts), 1),
        "type_arrangements_that_score_100pct": 1,
        # Exhaustive tree search to the depth of our lower bound, with the branching factor at the start.
        "branching_factor_at_start": legal_moves_at_start,
        "depth_lower_bound": lower_bound_cmds,
        "log10_tree_nodes_to_lower_bound_depth": round(lower_bound_cmds * math.log10(legal_moves_at_start), 1),
    }


def main() -> None:
    phase2 = {r["problem"]: r for r in json.loads((OUT.parent / "phase2" / "summary.json").read_text(encoding="utf-8"))}
    rows = [analyse(p, phase2[p]["legal_moves_total"], phase2[p]["lower_bound_commands"]) for p in PROBLEMS]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "search_space.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    for r in rows:
        print(json.dumps(r))


if __name__ == "__main__":
    main()

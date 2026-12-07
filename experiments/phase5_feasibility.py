"""Phase 5: evidence for the algorithm design.

Questions:
  Q1  How much faster is the O(N) Tarjan detachability check than N official checks?
  Q2  At the states where greedy gets stuck, can single-cube paths (macro-moves) still
      place cubes? How long are the paths compared with the L1 lower bound?
  Q3  Target cells occupied by a wrong-type cube: can the occupant leave?

Run from the project root:
    .\\.venv\\Scripts\\python.exe -m experiments.phase5_feasibility
"""

from __future__ import annotations

import json
import statistics
import time
from pathlib import Path

import numpy as np

from src.algorithms.greedy import run_greedy
from src.core.graph import detachable_mask
from src.core.moves import can_detach
from src.core.official import OfficialEvaluator
from src.core.path_planner import planner_for
from src.core.state import AssemblyState

OUT = Path(__file__).resolve().parents[1] / "results" / "phase5"


def analyse_state(label: str, s: AssemblyState) -> dict:
    n = s.data.num_cubes
    # Q1: detachability, official (N separate BFS) vs. Tarjan (one DFS)
    t0 = time.perf_counter()
    official = np.array([can_detach(s.ens, i) for i in range(n)])
    t_official = time.perf_counter() - t0
    t0 = time.perf_counter()
    tarjan = detachable_mask(s.ens.cube_position)
    t_tarjan = time.perf_counter() - t0
    assert np.array_equal(official, tarjan)

    occupied = {s.position(i) for i in range(n)}
    misplaced = [i for i in range(n) if not s.correct[i]]
    movable = [i for i in misplaced if tarjan[i]]

    # Q2: shortest single-cube path to a free target cell of the cube's own type
    lengths, ratios, expansions, times, unreachable = [], [], [], [], 0
    for cube in movable:
        planner = planner_for(s, cube)
        t = s.types[cube]
        goal = lambda c, t=t: s.target_type.get(c) == t and c not in occupied  # noqa: E731
        t0 = time.perf_counter()
        path = planner.shortest_path(s.position(cube), goal)
        times.append(time.perf_counter() - t0)
        expansions.append(planner.expanded)
        if path is None:
            unreachable += 1
            continue
        lengths.append(len(path))
        start = np.array(s.position(cube))
        l1 = int(np.abs(np.array(path[-1][1]) - start).sum())
        ratios.append(len(path) / max(1, -(-l1 // 2)))  # path length / ceil(L1/2)

    # Q3: target cells blocked by a cube of the wrong type
    blockers = [i for i in range(n) if not s.correct[i] and s.position(i) in s.target_type]
    return {
        "state": label,
        "C": s.C,
        "misplaced": len(misplaced),
        "misplaced_detachable": len(movable),
        "official_detach_all_seconds": round(t_official, 4),
        "tarjan_detach_all_seconds": round(t_tarjan, 4),
        "speedup": round(t_official / max(t_tarjan, 1e-9), 1),
        "movable_with_path_to_free_target": len(lengths),
        "movable_without_path": unreachable,
        "path_len_min": min(lengths) if lengths else None,
        "path_len_median": statistics.median(lengths) if lengths else None,
        "path_len_max": max(lengths) if lengths else None,
        "path_len_over_lower_bound_median": round(statistics.median(ratios), 2) if ratios else None,
        "bfs_expansions_median": statistics.median(expansions) if expansions else None,
        "bfs_ms_median": round(1000 * statistics.median(times), 2) if times else None,
        "wrong_type_blockers": len(blockers),
        "wrong_type_blockers_detachable": int(sum(tarjan[i] for i in blockers)),
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for name in ("ISS", "JWST", "Enterprise"):
        ev = OfficialEvaluator(name)
        rows.append(analyse_state(f"{name} start", AssemblyState(ev.data)))
        print(json.dumps(rows[-1]))
    ev = OfficialEvaluator("ISS")
    for seed in range(3):
        captured = {}
        run_greedy(ev, seed=seed, state_hook=lambda st: captured.setdefault("s", st))
        rows.append(analyse_state(f"ISS greedy-stuck seed {seed}", captured["s"]))
        print(json.dumps(rows[-1]))
    (OUT / "feasibility.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

"""Phase 6: why does MAPLE stop before placing every cube? Inspect the final state.

Run from the project root:
    .\\.venv\\Scripts\\python.exe -m experiments.phase6_diagnose --problem ISS --seeds 5
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from src.algorithms.maple import MapleConstruction, MapleParams
from src.core.graph import FACE_DIRS, detachable_mask
from src.core.official import PROBLEMS, OfficialEvaluator
from src.core.path_planner import planner_for

OUT = Path(__file__).resolve().parents[1] / "results" / "phase6"


def diagnose(ev: OfficialEvaluator, seed: int) -> dict:
    con = MapleConstruction(ev, seed, MapleParams())
    stop = con.run()
    s = con.state
    n = ev.data.num_cubes
    occupied = {s.position(i) for i in range(n)}
    det = detachable_mask(s.ens.cube_position)
    misplaced = [i for i in range(n) if not s.correct[i]]

    # Unfilled target cells: empty, or occupied by a wrong-type cube?
    filled = {s.position(i) for i in range(n) if s.correct[i]}
    unfilled = [c for c in s.target_type if c not in filled]
    empty_unfilled = [c for c in unfilled if c not in occupied]
    sealed = [c for c in empty_unfilled if all((c[0] + d[0], c[1] + d[1], c[2] + d[2]) in occupied for d in FACE_DIRS)]

    # Misplaced cubes: why can they not be placed?
    reasons = Counter()
    for i in misplaced:
        if not det[i]:
            reasons["not detachable (articulation point)"] += 1
            continue
        planner = planner_for(s, i)
        t = s.types[i]
        path = planner.shortest_path(s.position(i), lambda c, t=t: s.target_type.get(c) == t and c not in occupied, 50000)
        reasons["detachable, but no path to a free own-type cell" if path is None else "has a path (should not happen)"] += 1

    # Which types are the missing ones?
    missing_types = Counter(s.target_type[c] for c in unfilled)
    return {
        "seed": seed, "stop": stop, "C": s.C, "misplaced": len(misplaced),
        "unfilled_target_cells": len(unfilled),
        "unfilled_but_occupied_by_wrong_type": len(unfilled) - len(empty_unfilled),
        "unfilled_empty": len(empty_unfilled),
        "unfilled_empty_sealed_all_6_faces_occupied": len(sealed),
        "misplaced_reasons": dict(reasons),
        "missing_by_type": dict(sorted(missing_types.items())),
        "misplaced_on_non_target_cells": sum(1 for i in misplaced if s.position(i) not in s.target_type),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--problem", choices=PROBLEMS, default="ISS")
    parser.add_argument("--seeds", type=int, default=5)
    args = parser.parse_args()
    ev = OfficialEvaluator(args.problem)
    rows = [diagnose(ev, s) for s in range(args.seeds)]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{args.problem}_stuck_diagnosis.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    for r in rows:
        print(json.dumps(r))


if __name__ == "__main__":
    main()

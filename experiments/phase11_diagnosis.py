r"""Phase 11: why does MAPLE stop with target cells still empty? A diagnosis of stored final states.

    .\.venv\Scripts\python.exe -m experiments.phase11_diagnosis

Every final state is rebuilt by replaying the stored chromosome with our simulator; the replay must give the
stored number of correct cubes C, otherwise the script stops. For each run it measures:

* empty target cells, split into
    - "open":     connected through empty cells to a cell outside the target (a cube can still reach it in principle),
    - "enclosed": in a pocket of empty target cells walled in by cubes (a single enclosed cell is "sealed",
                  which Phase 7's anti-sealing rule proves can never be entered while its neighbours stay);
* misplaced cubes (not on a target cell of their own type), split into
    - "articulation": removing it would disconnect the structure, so it may not move at all (Tarjan),
    - "detachable, path": it can reach a free target cell of its own type (exact single-cube BFS, Lemma 2),
    - "detachable, no path": it can move, but no free cell of its own type is reachable on its own;
* per cube type: misplaced cubes versus free target cells of that type.

Outputs results/phase11/diagnosis.json.
"""

from __future__ import annotations

import json
import statistics
from collections import Counter
from pathlib import Path

from src.core.chromosome import decode
from src.core.graph import detachable_mask
from src.core.official import OfficialEvaluator
from src.core.path_planner import planner_for
from src.core.state import AssemblyState

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "phase11"
FACES = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
BFS_LIMIT = 200_000  # cells; far above the size of any reachable set seen on these problems

# (label, runs file, config, seeds or None for all)
SOURCES = {
    "JWST": [
        ("Phase 8 MAPLE", "results/phase8/runs/compare_JWST.jsonl", "maple", None),
        ("Phase 11 inside-out (mu10_slack3)", "results/phase11/runs/JWST.jsonl", "mu10_slack3", None),
    ],
    "Enterprise": [
        ("Phase 8 MAPLE (no time limit)", "results/phase8/runs/timing_Enterprise.jsonl", "maple", None),
        ("Phase 11 inside-out (mu10_slack3)", "results/phase11/runs/Enterprise.jsonl", "mu10_slack3", None),
    ],
}


def final_state(data, rec) -> AssemblyState:
    s = AssemblyState(data)
    for cube, cmd in decode(rec["chromosome"]):
        if s.apply(cube, cmd) is None:
            raise RuntimeError("stored chromosome contains an illegal command")
    if s.C != rec["correct"]:
        raise RuntimeError("replay disagrees with the stored result")
    return s


def empty_cells(s: AssemblyState, occupied: set) -> Counter:
    tgt = s.target_type
    out, seen = Counter(), set()
    for e in (c for c in tgt if c not in occupied):
        if e in seen:
            continue
        comp, stack, is_open = 0, [e], False
        seen.add(e)
        while stack:
            c = stack.pop()
            comp += 1
            for f in FACES:
                n = (c[0] + f[0], c[1] + f[1], c[2] + f[2])
                if n in occupied:
                    continue
                if n in tgt:
                    if n not in seen:
                        seen.add(n)
                        stack.append(n)
                else:
                    is_open = True
        out["open" if is_open else ("enclosed: sealed single cell" if comp == 1 else "enclosed: pocket")] += comp
    return out


def misplaced_cubes(s: AssemblyState, occupied: set) -> Counter:
    det = detachable_mask(s.ens.cube_position)
    out = Counter()
    for i in range(s.data.num_cubes):
        if s.correct[i]:
            continue
        if not det[i]:
            out["articulation"] += 1
            continue
        t = s.types[i]
        path = planner_for(s, i).shortest_path(
            s.position(i), lambda c, t=t: s.target_type.get(c) == t and c not in occupied, BFS_LIMIT)
        out["detachable, path" if path is not None else "detachable, no path"] += 1
    return out


def type_balance(s: AssemblyState, occupied: set) -> dict:
    free = Counter(int(s.target_type[c]) for c in s.target_type if c not in occupied)
    mis = Counter(int(s.types[i]) for i in range(s.data.num_cubes) if not s.correct[i])
    return {str(t): {"misplaced cubes": mis.get(t, 0), "free target cells": free.get(t, 0)}
            for t in sorted(set(free) | set(mis))}


def diagnose(problem: str, path: str, config: str, seeds) -> dict:
    ev = OfficialEvaluator(problem)
    runs = []
    for line in (ROOT / path).read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["config"] != config or r.get("memory") or (seeds is not None and r["seed"] not in seeds):
            continue
        s = final_state(ev.data, r)
        occupied = {s.position(i) for i in range(ev.data.num_cubes)}
        runs.append({"seed": r["seed"], "C": s.C, "empty": empty_cells(s, occupied),
                     "misplaced": misplaced_cubes(s, occupied), "types": type_balance(s, occupied)})
    if not runs:
        return {}

    def share(key: str, part: str) -> float:
        return statistics.mean(r[key][part] / max(1, sum(r[key].values())) for r in runs)

    empty_kinds = sorted({k for r in runs for k in r["empty"]})
    mis_kinds = sorted({k for r in runs for k in r["misplaced"]})
    return {
        "runs": len(runs), "seeds": [r["seed"] for r in runs],
        "mean_C": statistics.mean(r["C"] for r in runs),
        "mean_empty_target_cells": statistics.mean(sum(r["empty"].values()) for r in runs),
        "empty_cells_share": {k: share("empty", k) for k in empty_kinds},
        "mean_misplaced_cubes": statistics.mean(sum(r["misplaced"].values()) for r in runs),
        "misplaced_share": {k: share("misplaced", k) for k in mis_kinds},
        "type_balance_per_run": {str(r["seed"]): r["types"] for r in runs},
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    result = {}
    for problem, sources in SOURCES.items():
        for label, path, config, seeds in sources:
            if not (ROOT / path).exists():
                continue
            d = diagnose(problem, path, config, seeds)
            if not d:
                continue
            result.setdefault(problem, {})[label] = d
            print(f"{problem} | {label}: {d['runs']} runs, mean C = {d['mean_C']:.1f}, "
                  f"empty target cells {d['mean_empty_target_cells']:.1f} "
                  + str({k: f"{v:.0%}" for k, v in d["empty_cells_share"].items()})
                  + f", misplaced cubes {d['mean_misplaced_cubes']:.1f} "
                  + str({k: f"{v:.0%}" for k, v in d["misplaced_share"].items()}), flush=True)
    (OUT / "diagnosis.json").write_text(json.dumps(result, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

r"""Phase 9: visualisations of the best MAPLE solutions, plus an analysis of the cells MAPLE leaves empty.

    .\.venv\Scripts\python.exe -m experiments.phase9_visualize
    .\.venv\Scripts\python.exe -m experiments.phase9_visualize --gif ISS JWST
    .\.venv\Scripts\python.exe -m experiments.phase9_visualize --submissions results/phase11/submissions         --out results/phase11/figures --runs "results/phase11/runs/{problem}.jsonl" --config mu10_slack3

Inputs: results/phase8/submissions/<problem>.json (best solutions) and results/phase8/runs/compare_*.jsonl.
Every replay is verified against ESA's evaluator before anything is drawn (src/visualization/replay.py).
Outputs in results/phase9/:
  <P>_start_result_target.png   start | result | target, coloured by cube type (ESA colours)
  <P>_result_status.png         result vs target in 3D (correct / wrong type / empty / outside)
  <P>_result_layers.png         the same, one map per z-layer (shows hidden interior cells)
  <P>_assembly.gif              animation (only for the problems given with --gif)
  viewer_<P>.html               interactive replay, one self-contained file, works offline
  unfilled_cells.json           are the target cells MAPLE leaves empty mostly interior cells?
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

import numpy as np

from src.core.chromosome import decode
from src.core.official import PROBLEMS, OfficialEvaluator, ProblemData
from src.core.state import AssemblyState
from src.visualization.animate import save_assembly_gif
from src.visualization.plot3d import save_result_status, save_start_result_target, save_status_slices
from src.visualization.replay import load_best_replay, target_status
from src.visualization.viewer import save_viewer

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "phase9"
RUNS = ROOT / "results" / "phase8" / "runs"
FACES = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


def interior_cells(data: ProblemData) -> set:
    """Target cells whose six face neighbours are all target cells."""
    tgt = {tuple(p) for p in np.asarray(data.target_positions).tolist()}
    return {c for c in tgt if all((c[0] + a, c[1] + b, c[2] + e) in tgt for a, b, e in FACES)}


def unfilled_analysis(problem: str, ev: OfficialEvaluator, runs: str | None = None, config: str = "maple") -> dict:
    """For every stored run of ``config`` (default: Phase 8's compare experiment): share of interior cells among
    empty target cells. ``runs`` is a path pattern with {problem}, relative to the project root."""
    data = ev.data
    interior = interior_cells(data)
    base = len(interior) / data.num_cubes
    shares, empties = [], []
    path = ROOT / runs.format(problem=problem) if runs else RUNS / f"compare_{problem}.jsonl"
    for line in path.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["config"] != config or r.get("memory"):
            continue
        s = AssemblyState(data)
        for cube, cmd in decode(r["chromosome"]):
            if s.apply(cube, cmd) is None:
                raise RuntimeError("stored chromosome contains an illegal command")
        if s.C != r["correct"]:
            raise RuntimeError("replay disagrees with the stored result")
        empty = [tuple(c) for c in target_status(data, s.ens.cube_position)["empty"].tolist()]
        empties.append(len(empty))
        if empty:
            shares.append(sum(c in interior for c in empty) / len(empty))
    return {
        "runs": len(empties),
        "interior_share_of_all_target_cells": base,
        "mean_empty_target_cells": statistics.mean(empties),
        "runs_with_empty_cells": len(shares),
        "interior_share_of_empty_cells_mean": statistics.mean(shares) if shares else None,
        "interior_share_of_empty_cells_min": min(shares) if shares else None,
        "interior_share_of_empty_cells_max": max(shares) if shares else None,
        "enrichment": (statistics.mean(shares) / base) if shares else None,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--problems", nargs="+", default=list(PROBLEMS))
    ap.add_argument("--gif", nargs="*", default=["ISS"], help="problems to animate as GIF (slow for large ones)")
    ap.add_argument("--submissions", default=None, help="folder with <problem>.json (default: results/phase8/submissions)")
    ap.add_argument("--out", default=None, help="output folder (default: results/phase9)")
    ap.add_argument("--runs", default=None, help='runs file pattern, e.g. "results/phase11/runs/{problem}.jsonl"')
    ap.add_argument("--config", default="maple", help="config name of the runs used for the unfilled-cell analysis")
    args = ap.parse_args()
    out = ROOT / args.out if args.out else OUT
    folder = {"folder": ROOT / args.submissions} if args.submissions else {}
    out.mkdir(parents=True, exist_ok=True)
    analysis = {}
    for p in args.problems:
        t0 = time.perf_counter()
        ev = OfficialEvaluator(p)
        replay = load_best_replay(p, ev, **folder)
        print(f"{p}: replay verified ({replay.num_commands} commands, C = {replay.correct[-1]}, "
              f"f = {replay.official_fitness:.4f})", flush=True)
        save_start_result_target(replay, out / f"{p}_start_result_target.png")
        save_result_status(replay, out / f"{p}_result_status.png")
        save_status_slices(replay, out / f"{p}_result_layers.png")
        save_viewer(replay, out / f"viewer_{p}.html")
        if p in args.gif:
            save_assembly_gif(replay, out / f"{p}_assembly.gif")
        analysis[p] = unfilled_analysis(p, ev, args.runs, args.config)
        print(f"  figures, viewer{' and GIF' if p in args.gif else ''} done in {time.perf_counter() - t0:.0f} s; "
              f"unfilled cells: {analysis[p]}", flush=True)
    (out / "unfilled_cells.json").write_text(json.dumps(analysis, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

"""Phase 7: measure every MAPLE improvement separately (cumulative configurations).

Run from the project root:
    .\\.venv\\Scripts\\python.exe -m experiments.phase7_optimization --problem ISS --seeds 10
    .\\.venv\\Scripts\\python.exe -m experiments.phase7_optimization --problem ISS --seeds 10 --configs F --no-grasp
    .\\.venv\\Scripts\\python.exe -m experiments.phase7_optimization --from-json results/phase7/ISS_ABCDE.json results/phase7/ISS_F.json
    .\\.venv\\Scripts\\python.exe -m experiments.phase7_optimization --problem JWST --seeds 1 --configs B,E --no-grasp

Configurations (each adds one change to the previous one):
  A  Phase 6 decisions, bitmask move rules         (no caches, no new neighbourhoods)
  B  + successor cache and PLACE cache             (must give identical solutions to A)
  C  + anti-sealing rule
  D  + RELAY neighbourhood
  E  + PEEL neighbourhood                          (= MAPLE Phase 7 default)
  F  E without anti-sealing                        (leave-one-out check)
GRASP: best of the starts of E, sequential vs parallel processes (identical result expected).
Every solution is re-scored by ESA's evaluator inside ``finalize``.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import statistics
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from experiments.phase4_baselines import peak_memory_mb  # noqa: E402
from src.algorithms.maple import run_maple, run_maple_multistart  # noqa: E402
from src.core.chromosome import decode  # noqa: E402
from src.core.official import OfficialEvaluator  # noqa: E402
from src.core.state import AssemblyState  # noqa: E402
from src.evaluation.metrics import sealed_target_cells  # noqa: E402
from src.visualization.style import ALGORITHM_COLOURS, INK, INK_SECONDARY, apply_axes_style  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "phase7"
OFF = dict(anti_seal=False, use_relay=False, use_peel=False)
CONFIGS = {
    "A": ("Phase 6 + bitmask rules", dict(use_cache=False, **OFF)),
    "B": ("+ caches", dict(**OFF)),
    "C": ("+ anti-sealing", dict(use_relay=False, use_peel=False)),
    "D": ("+ relay", dict(use_peel=False)),
    "E": ("+ peeling (full)", {}),
    # leave-one-out check: is anti-sealing still useful once RELAY can refill holes?
    "F": ("full without anti-sealing", dict(anti_seal=False)),
}


def final_sealed(ev: OfficialEvaluator, chromosome: list[int]) -> int:
    """Sealed target cells in the final (post-processed) configuration."""
    s = AssemblyState(ev.data)
    for cube, cmd in decode(chromosome):
        s.apply(cube, cmd)
    return sealed_target_cells(ev.data, s.ens.cube_position)


def run_config(ev: OfficialEvaluator, key: str, seeds: int) -> dict:
    label, kw = CONFIGS[key]
    runs = []
    for seed in range(seeds):
        r = run_maple(ev, seed, **kw)
        st = r.params["stats"]
        runs.append({"seed": seed, "official_fitness": r.official_fitness, "correct": r.correct, "commands": r.commands,
                     "raw_commands": r.raw_commands, "seconds": r.seconds, "bfs_calls": r.candidate_evaluations,
                     "stop_reason": r.stop_reason, "macros": st["macros"], "commands_by_kind": st["commands"],
                     "trials": st["trials"], "undone_commands": st["undone_commands"],
                     "sealing_goals_skipped": st["sealing_goals_skipped"],
                     "sealed_at_end": final_sealed(ev, r.chromosome), "chromosome": r.chromosome})
        print(f"  {key} seed {seed}: C={r.correct} L={r.commands} f={r.official_fitness:.4f} {r.seconds:.1f}s "
              f"bfs={r.candidate_evaluations} {st['macros']}", flush=True)
    mem = peak_memory_mb(run_maple, ev, 0, **kw) if seeds > 1 else None
    f = [r["official_fitness"] for r in runs]
    summary = {
        "label": label, "params": kw, "runs": len(runs),
        "best_fitness": min(f), "mean_fitness": statistics.mean(f), "worst_fitness": max(f),
        "std_fitness": statistics.stdev(f) if len(f) > 1 else 0.0,
        "mean_correct": statistics.mean(r["correct"] for r in runs), "best_correct": max(r["correct"] for r in runs),
        "mean_commands": statistics.mean(r["commands"] for r in runs),
        "mean_seconds": statistics.mean(r["seconds"] for r in runs),
        "mean_bfs_calls": statistics.mean(r["bfs_calls"] for r in runs),
        "mean_sealed_at_end": statistics.mean(r["sealed_at_end"] for r in runs),
        "peak_memory_mb_seed0": mem,
    }
    return {"summary": summary, "runs": runs}


def grasp_check(ev: OfficialEvaluator, starts: int, workers: int) -> dict:
    out = {}
    for w in (1, workers):
        t = time.perf_counter()
        r = run_maple_multistart(ev, seed=0, starts=starts, workers=w)
        wall = round(time.perf_counter() - t, 2)
        out[f"workers_{w}"] = {"wall_seconds": wall, "best_fitness": r.official_fitness, "correct": r.correct,
                               "commands": r.commands, "start_fitness": r.params["start_fitness"],
                               "chromosome": r.chromosome}
        print(f"  GRASP workers={w}: f={r.official_fitness:.4f} C={r.correct} wall={wall}s", flush=True)
    out["identical"] = out["workers_1"]["chromosome"] == out[f"workers_{workers}"]["chromosome"]
    out["speedup"] = round(out["workers_1"]["wall_seconds"] / out[f"workers_{workers}"]["wall_seconds"], 2)
    return out


def plot(problem: str, n: int, results: dict, path: Path) -> None:
    """Two small multiples with separate x-scales: mean time per run, and correct cubes per seed."""
    keys = list(results)[::-1]  # A at the top
    labels = [f"{k}  {results[k]['summary']['label']}" for k in keys]
    colour = ALGORITHM_COLOURS["maple"]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 0.55 * len(keys) + 1.6), sharey=True)
    for ax in (a1, a2):
        apply_axes_style(ax)
    secs = [results[k]["summary"]["mean_seconds"] for k in keys]
    a1.barh(labels, secs, color=colour, height=0.5)
    for y, v in enumerate(secs):
        a1.text(v, y, f" {v:.1f} s", va="center", fontsize=8, color=INK_SECONDARY)
    a1.set_xlim(0, max(secs) * 1.25)
    a1.set_xlabel("mean seconds per run")
    for y, k in enumerate(keys):
        cs = [r["correct"] for r in results[k]["runs"]]
        a2.plot([min(cs), max(cs)], [y, y], color=colour, linewidth=2, alpha=0.4)
        a2.plot(cs, [y] * len(cs), "o", color=colour, markersize=6, alpha=0.6)
        m = statistics.mean(cs)
        a2.plot([m], [y], "|", color=INK, markersize=14, markeredgewidth=2)
        a2.text(max(cs), y, f"  mean {m:.1f}", va="center", fontsize=8, color=INK_SECONDARY)
    lo = min(r["correct"] for v in results.values() for r in v["runs"])
    a2.set_xlim(lo - 2, n + 2)
    a2.set_xlabel(f"correct cubes per seed (of {n}); | = mean")
    runs = results[keys[0]]["summary"]["runs"]
    note = "; F = E without anti-sealing" if "F" in results else ""
    fig.suptitle(f"{problem}: effect of each Phase 7 change ({runs} seeds; A-E each add one change{note})",
                 x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=140, bbox_inches="tight")
    plt.close(fig)


def write_outputs(report: dict, n_cubes: int) -> str:
    results = report["configs"]
    tag = f"{report['problem']}_{''.join(results)}"
    (OUT / f"{tag}.json").write_text(json.dumps(report, indent=1))
    with open(OUT / f"{tag}_summary.csv", "w", newline="") as fh:
        rows = [{"config": k, **{kk: vv for kk, vv in v["summary"].items() if kk != "params"}} for k, v in results.items()]
        fields = list(dict.fromkeys(f for r in rows for f in r))
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    if report["seeds"] > 1:
        plot(report["problem"], n_cubes, results, OUT / f"{tag}.png")
    for k, v in results.items():
        s = v["summary"]
        print(f"{k} {s['label']:<26} mean f {s['mean_fitness']:.4f} best {s['best_fitness']:.4f} "
              f"C {s['mean_correct']:.1f} L {s['mean_commands']:.0f} t {s['mean_seconds']:.1f}s "
              f"sealed {s['mean_sealed_at_end']:.1f}", flush=True)
    return tag


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--problem", default="ISS")
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--configs", default="A,B,C,D,E")
    ap.add_argument("--no-grasp", action="store_true")
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--from-json", nargs="+", help="merge saved reports (same problem/seeds) and redraw; no new runs")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.from_json:
        parts = [json.loads(Path(f).read_text()) for f in args.from_json]
        report = {"problem": parts[0]["problem"], "seeds": parts[0]["seeds"], "configs": {}}
        for part in parts:
            assert (part["problem"], part["seeds"]) == (report["problem"], report["seeds"]), "reports do not match"
            report["configs"].update(part["configs"])
            if "grasp" in part:
                report["grasp"] = part["grasp"]
        report["configs"] = dict(sorted(report["configs"].items()))
        write_outputs(report, OfficialEvaluator(report["problem"]).data.num_cubes)
        return
    ev = OfficialEvaluator(args.problem)
    results = {}
    for key in args.configs.split(","):
        print(f"config {key}: {CONFIGS[key][0]}", flush=True)
        results[key] = run_config(ev, key, args.seeds)
    if "A" in results and "B" in results:
        results["B"]["summary"]["identical_to_A"] = all(
            a["chromosome"] == b["chromosome"] for a, b in zip(results["A"]["runs"], results["B"]["runs"]))
    report = {"problem": args.problem, "seeds": args.seeds, "configs": results}
    if not args.no_grasp:
        report["grasp"] = grasp_check(ev, starts=args.seeds, workers=args.workers)
    write_outputs(report, ev.data.num_cubes)


if __name__ == "__main__":
    main()

"""Phase 4: run the baselines with several seeds, measure them, and save tables and charts.

Run from the project root, e.g.:
    .\\.venv\\Scripts\\python.exe -m experiments.phase4_baselines --problem ISS --seeds 10

Protocol
* Seeds 0..S-1 for every algorithm. Same seed, same result (tested).
* Timing runs have no memory instrumentation, because tracemalloc slows Python down.
* One extra run per algorithm (seed 0) measures peak Python memory with tracemalloc.
  It counts Python-level allocations only, not numba's internal buffers.
* Every solution is re-scored by ESA's evaluator inside ``finalize``. A mismatch with
  our predicted score aborts the experiment.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import platform
import statistics
import time
import tracemalloc
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from src.algorithms.greedy import run_greedy  # noqa: E402
from src.algorithms.random_walk import run_random_walk  # noqa: E402
from src.core.official import PROBLEMS, OfficialEvaluator  # noqa: E402
from src.visualization.style import ALGORITHM_COLOURS, ALGORITHM_LABELS, INK, INK_SECONDARY, REFERENCE, apply_axes_style  # noqa: E402

ALGORITHMS = {"random_walk": run_random_walk, "greedy": run_greedy}
OUT = Path(__file__).resolve().parents[1] / "results" / "phase4"
log = logging.getLogger("cubes")


def peak_memory_mb(fn, *args, **kwargs) -> float:
    tracemalloc.start()
    try:
        fn(*args, **kwargs)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return peak / 2**20


def summarise(runs: list[dict], peak_mb: float) -> dict:
    f = [r["official_fitness"] for r in runs]
    return {
        "runs": len(runs),
        "valid_runs": len(runs),  # finalize raises on any invalid solution
        "best_fitness": min(f),
        "mean_fitness": statistics.mean(f),
        "worst_fitness": max(f),
        "std_fitness": statistics.stdev(f) if len(f) > 1 else 0.0,
        "mean_correct": statistics.mean(r["correct"] for r in runs),
        "best_correct": max(r["correct"] for r in runs),
        "mean_commands": statistics.mean(r["commands"] for r in runs),
        "mean_raw_commands": statistics.mean(r["raw_commands"] for r in runs),
        "mean_seconds": statistics.mean(r["seconds"] for r in runs),
        "mean_candidate_evaluations": statistics.mean(r["candidate_evaluations"] for r in runs),
        "peak_python_memory_mb_seed0": round(peak_mb, 2),
        "stop_reasons": {s: sum(r["stop_reason"] == s for r in runs) for s in sorted({r["stop_reason"] for r in runs})},
    }


def plot_convergence(problem: str, data, traces: dict[str, list[list]], path: Path) -> None:
    """Small multiples: correct cubes vs. applied commands, one panel per algorithm, shared y."""
    fig, axes = plt.subplots(1, len(traces), figsize=(6 * len(traces), 4.2), sharey=True)
    axes = np.atleast_1d(axes)
    for ax, (algo, runs) in zip(axes, traces.items()):
        apply_axes_style(ax)
        for tr in runs:
            steps = [s for s, _, _ in tr]
            cs = [c for _, c, _ in tr]
            ax.plot(steps, cs, color=ALGORITHM_COLOURS[algo], linewidth=1.2, alpha=0.55)
        c0 = runs[0][0][1]  # C before the first command (same for every run)
        for y, label in [(data.num_cubes, f"all {data.num_cubes} cubes"), (c0, f"start, C0 = {c0}")]:
            ax.axhline(y, color=REFERENCE, linewidth=1, linestyle="--")
            ax.text(ax.get_xlim()[1], y, f" {label}", color=INK_SECONDARY, fontsize=8, va="center", ha="left", clip_on=False)
        ax.set_title(f"{ALGORITHM_LABELS[algo]} ({len(runs)} seeds)", fontsize=11, loc="left")
        ax.set_xlabel("commands applied (before post-processing)")
    axes[0].set_ylabel("correctly placed cubes C")
    fig.suptitle(f"{problem}: convergence of the baselines", x=0.01, ha="left", color=INK, fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=140, bbox_inches="tight")
    plt.close(fig)


def plot_final_fitness(problem: str, results: dict[str, list[dict]], path: Path) -> None:
    """Dot strip: official fitness of every run (lower is better), one row per algorithm."""
    fig, ax = plt.subplots(figsize=(8, 1.2 + 0.7 * len(results)))
    apply_axes_style(ax)
    rng = np.random.default_rng(0)
    names = list(results)
    for row, algo in enumerate(names):
        f = [r["official_fitness"] for r in results[algo]]
        jitter = rng.uniform(-0.12, 0.12, len(f))
        ax.scatter(f, row + jitter, s=42, color=ALGORITHM_COLOURS[algo], edgecolor="white", linewidth=1.5, zorder=3)
        ax.text(min(f), row + 0.32, f"best {min(f):.4f}", color=INK_SECONDARY, fontsize=8, ha="center")
    ax.set_yticks(range(len(names)), [ALGORITHM_LABELS[a] for a in names])
    ax.set_ylim(-0.6, len(names) - 0.4)
    ax.axvline(0, color=REFERENCE, linewidth=1, linestyle="--")
    ax.text(0, len(names) - 0.45, " do nothing (0)", color=INK_SECONDARY, fontsize=8, va="top")
    ax.set_xlabel("official fitness f(x)  (lower is better, −1 is the theoretical best)")
    ax.set_title(f"{problem}: final fitness of every run", fontsize=11, loc="left")
    fig.tight_layout()
    fig.savefig(path, dpi=140, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--problem", choices=PROBLEMS, default="ISS")
    parser.add_argument("--seeds", type=int, default=10)
    parser.add_argument("--algorithms", nargs="+", choices=list(ALGORITHMS), default=list(ALGORITHMS))
    parser.add_argument("--time-limit", type=float, default=None, help="seconds per run")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "solutions").mkdir(exist_ok=True)
    ev = OfficialEvaluator(args.problem)
    all_runs: dict[str, list[dict]] = {}
    traces: dict[str, list[list]] = {}
    summary: dict[str, dict] = {}

    for algo in args.algorithms:
        fn = ALGORITHMS[algo]
        results = [fn(ev, seed=s, time_limit=args.time_limit) for s in range(args.seeds)]
        all_runs[algo] = [r.summary() for r in results]
        traces[algo] = [r.trace for r in results]
        best = min(results, key=lambda r: r.official_fitness)
        (OUT / "solutions" / f"{args.problem}_{algo}_best.json").write_text(
            json.dumps({"seed": best.seed, "official_fitness": best.official_fitness, "chromosome": best.chromosome}), encoding="utf-8"
        )
        peak = peak_memory_mb(fn, ev, seed=0, time_limit=args.time_limit)
        summary[algo] = summarise(all_runs[algo], peak)
        log.info("%s summary: %s", algo, json.dumps(summary[algo]))

    meta = {"problem": args.problem, "seeds": args.seeds, "time_limit": args.time_limit,
            "python": platform.python_version(), "machine": platform.processor(), "date": time.strftime("%Y-%m-%d %H:%M")}
    (OUT / f"{args.problem}_runs.json").write_text(
        json.dumps({"meta": meta, "summary": summary, "runs": all_runs, "traces": traces}), encoding="utf-8"
    )
    with open(OUT / f"{args.problem}_summary.csv", "w", newline="", encoding="utf-8") as fh:
        cols = [k for k in next(iter(summary.values())) if k != "stop_reasons"]
        w = csv.writer(fh)
        w.writerow(["algorithm", *cols, "stop_reasons"])
        for algo, s in summary.items():
            w.writerow([algo, *[s[c] for c in cols], json.dumps(s["stop_reasons"])])
    plot_convergence(args.problem, ev.data, traces, OUT / f"{args.problem}_convergence.png")
    plot_final_fitness(args.problem, all_runs, OUT / f"{args.problem}_final_fitness.png")
    log.info("Saved results to %s", OUT)


if __name__ == "__main__":
    main()

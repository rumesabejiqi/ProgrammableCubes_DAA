"""Phase 6: MAPLE on a problem, compared with the Phase 4 baselines.

Run from the project root:
    .\\.venv\\Scripts\\python.exe -m experiments.phase6_maple --problem ISS --seeds 10

* MAPLE (k = 3): one randomised construction per seed, seeds 0..S-1.
* MAPLE deterministic (k = 1): one run (with k = 1 the seed has no effect; tested).
* GRASP (R = S): the best of the S randomised constructions. This is exactly what
  run_maple_multistart would return with those seeds, so we report it without re-running.
Baselines are read from results/phase4/<problem>_runs.json (same code, same machine).
"""

from __future__ import annotations

import argparse
import json
import logging
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from experiments.phase4_baselines import peak_memory_mb, summarise  # noqa: E402
from src.algorithms.maple import MapleParams, run_maple  # noqa: E402
from src.core.official import PROBLEMS, OfficialEvaluator  # noqa: E402
from src.visualization.style import ALGORITHM_COLOURS, ALGORITHM_LABELS, INK_SECONDARY, REFERENCE, apply_axes_style  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "phase6"
log = logging.getLogger("cubes")


def plot_convergence(problem: str, n: int, traces: dict[str, list[list]], path: Path) -> None:
    """Greedy vs MAPLE on one shared axis (same x-range: commands applied)."""
    fig, ax = plt.subplots(figsize=(9, 4.8))
    apply_axes_style(ax)
    for algo, runs in traces.items():
        for k, tr in enumerate(runs):
            ax.plot([s for s, _, _ in tr], [c for _, c, _ in tr], color=ALGORITHM_COLOURS[algo], linewidth=1.4,
                    alpha=0.6, label=ALGORITHM_LABELS[algo] if k == 0 else None)
        last = max(runs, key=lambda tr: tr[-1][1])[-1]
        ax.annotate(ALGORITHM_LABELS[algo], (last[0], last[1]), xytext=(6, 0), textcoords="offset points",
                    color=INK_SECONDARY, fontsize=9, va="center")
    c0 = next(iter(traces.values()))[0][0][1]
    ax.set_ylim(0, n * 1.12)
    for y, label in [(n, f"all {n} cubes"), (c0, f"start, C0 = {c0}")]:
        ax.axhline(y, color=REFERENCE, linewidth=1, linestyle="--")
        ax.text(1.0, y, f" {label}", color=INK_SECONDARY, fontsize=8, va="center", ha="left",
                transform=ax.get_yaxis_transform(), clip_on=False)
    ax.set_xlabel("commands applied (before post-processing)")
    ax.set_ylabel("correctly placed cubes C")
    ax.set_title(f"{problem}: greedy descent vs MAPLE ({len(next(iter(traces.values())))} seeds each)", loc="left", fontsize=11, pad=12)
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    fig.tight_layout()
    fig.savefig(path, dpi=140, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--problem", choices=PROBLEMS, default="ISS")
    parser.add_argument("--seeds", type=int, default=10)
    parser.add_argument("--time-limit", type=float, default=None)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "solutions").mkdir(exist_ok=True)
    ev = OfficialEvaluator(args.problem)

    maple = [run_maple(ev, seed=s, params=MapleParams(time_limit=args.time_limit)) for s in range(args.seeds)]
    det = run_maple(ev, seed=0, params=MapleParams(rcl_size=1, time_limit=args.time_limit))
    det.algorithm = "maple_deterministic"
    peak = peak_memory_mb(run_maple, ev, seed=0, params=MapleParams(time_limit=args.time_limit))

    runs = {"maple": [r.summary() for r in maple], "maple_deterministic": [det.summary()]}
    summary = {"maple": summarise(runs["maple"], peak), "maple_deterministic": summarise(runs["maple_deterministic"], float("nan"))}
    best = min(maple, key=lambda r: r.official_fitness)
    summary["maple_grasp_best_of_seeds"] = {"starts": args.seeds, "fitness": best.official_fitness, "correct": best.correct,
                                            "commands": best.commands, "total_seconds": round(sum(r.seconds for r in maple), 2)}
    summary["maple_stats_mean"] = {
        key: statistics.mean(r.params["stats"]["macros"][key] for r in maple) for key in ("place", "evict", "lookahead")
    }
    summary["maple_stop_reasons"] = {s: sum(r.stop_reason == s for r in maple) for s in {r.stop_reason for r in maple}}
    (OUT / "solutions" / f"{args.problem}_maple_best.json").write_text(
        json.dumps({"seed": best.seed, "official_fitness": best.official_fitness, "chromosome": best.chromosome}), encoding="utf-8")

    baseline_file = ROOT / "results" / "phase4" / f"{args.problem}_runs.json"
    traces = {}
    if baseline_file.exists():
        base = json.loads(baseline_file.read_text(encoding="utf-8"))
        summary["baselines_phase4"] = base["summary"]
        traces["greedy"] = base["traces"]["greedy"]
    traces["maple"] = [r.trace for r in maple]
    (OUT / f"{args.problem}_runs.json").write_text(json.dumps({"summary": summary, "runs": runs, "traces": {"maple": traces["maple"]}}), encoding="utf-8")
    plot_convergence(args.problem, ev.data.num_cubes, traces, OUT / f"{args.problem}_convergence.png")
    print(json.dumps({k: v for k, v in summary.items() if k != "baselines_phase4"}, indent=2))


if __name__ == "__main__":
    main()

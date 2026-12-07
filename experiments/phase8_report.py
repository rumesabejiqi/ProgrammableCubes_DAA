"""Phase 8 report: statistics, tables, charts and submission files from results/phase8/runs/*.jsonl.

    .\\.venv\\Scripts\\python.exe -m experiments.phase8_evaluation report

Nothing here runs an algorithm. Everything is computed from the stored runs, so the report can
be regenerated at any time and gives the same output for the same data.

Statistics (all on the official fitness f, lower is better):
* mean with a 95% bootstrap confidence interval (10,000 resamples, fixed seed);
* two-sided Mann-Whitney U test (no normality assumption; fitness values are bounded and skewed);
* Vargha-Delaney A12 effect size: probability that a run of A gives a lower (better) f than a run of B
  (0.5 = no difference; >= 0.71 is conventionally called a large effect);
* Holm correction where one experiment makes several comparisons with the same reference;
* GRASP: the exact expected best of R independent starts, from the n stored runs (order statistics,
  sampling R of n without replacement), so no extra runs or random resampling are needed.
"""

from __future__ import annotations

import csv
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from scipy.stats import mannwhitneyu  # noqa: E402

from src.core.official import PROBLEMS, load_problem_data  # noqa: E402
from src.evaluation.metrics import best_possible_fitness  # noqa: E402
from src.visualization.style import (  # noqa: E402
    ALGORITHM_COLOURS, ALGORITHM_LABELS, INK, INK_SECONDARY, REFERENCE, apply_axes_style)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "phase8"
RUNS = OUT / "runs"
FIG = OUT / "figures"
SUB = OUT / "submissions"
COMPARE_ORDER = ["random_walk", "greedy", "maple"]


# ----- statistics ------------------------------------------------------------------------------
def bootstrap_ci(values: list[float], b: int = 10_000, seed: int = 0) -> tuple[float, float]:
    v = np.asarray(values, dtype=float)
    if len(v) < 2:
        return (float(v[0]), float(v[0]))
    rng = np.random.default_rng(seed)
    means = rng.choice(v, size=(b, len(v)), replace=True).mean(axis=1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def a12(x: list[float], y: list[float]) -> float:
    """P(X < Y) + 0.5 P(X = Y): chance that a run of X is better (lower f) than a run of Y."""
    wins = sum((a < b) + 0.5 * (a == b) for a in x for b in y)
    return wins / (len(x) * len(y))


def holm(pvalues: list[float]) -> list[float]:
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: pvalues[i])
    adjusted, running = [0.0] * m, 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvalues[i]))
        adjusted[i] = running
    return adjusted


def expected_best_of(values: list[float], r: int) -> float:
    """E[min of r values drawn without replacement from the n stored runs] (exact)."""
    v = sorted(values)
    n = len(v)
    total = math.comb(n, r)
    return sum(v[i] * math.comb(n - 1 - i, r - 1) for i in range(n - r + 1)) / total


def compare(x: list[float], y: list[float]) -> dict:
    if len(x) < 2 or len(y) < 2:
        return {"U": None, "p": None, "A12": a12(x, y)}
    u, p = mannwhitneyu(x, y, alternative="two-sided")
    return {"U": float(u), "p": float(p), "A12": a12(x, y)}


# ----- loading and summarising ------------------------------------------------------------------
def load() -> dict:
    """{(experiment, problem): {config: {"runs": [...], "memory": rec | None}}}"""
    data: dict = defaultdict(lambda: defaultdict(lambda: {"runs": [], "memory": None}))
    for path in sorted(RUNS.glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            slot = data[(rec["experiment"], rec["problem"])][rec["config"]]
            if rec.get("memory"):
                slot["memory"] = rec
            else:
                slot["runs"].append(rec)
    for groups in data.values():
        for slot in groups.values():
            slot["runs"].sort(key=lambda r: r["seed"])
    return data


def summarise(slot: dict) -> dict:
    runs = slot["runs"]
    f = [r["official_fitness"] for r in runs]
    lo, hi = bootstrap_ci(f)
    stops = defaultdict(int)
    for r in runs:
        stops[r["stop_reason"]] += 1
    return {
        "runs": len(runs), "valid": len(runs),  # finalize raises on any invalid solution
        "best_f": min(f), "mean_f": statistics.mean(f), "ci95_f": [lo, hi], "median_f": statistics.median(f),
        "worst_f": max(f), "std_f": statistics.stdev(f) if len(f) > 1 else 0.0,
        "mean_correct": statistics.mean(r["correct"] for r in runs), "best_correct": max(r["correct"] for r in runs),
        "worst_correct": min(r["correct"] for r in runs),
        "mean_commands": statistics.mean(r["commands"] for r in runs),
        "mean_seconds": statistics.mean(r["seconds"] for r in runs),
        "mean_total_seconds": statistics.mean(r["total_seconds"] for r in runs),
        "mean_cpu_seconds": statistics.mean(r["cpu_seconds"] for r in runs),
        "mean_evaluations": statistics.mean(r["evaluations"] for r in runs),
        "peak_memory_mb_seed0": slot["memory"]["peak_memory_mb"] if slot["memory"] else None,
        "stop_reasons": dict(stops),
    }


# ----- charts --------------------------------------------------------------------------------------
def _save(fig, name: str) -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / name, dpi=140, bbox_inches="tight")
    plt.close(fig)


def plot_compare(data: dict) -> None:
    """Small multiples, one per problem (own x-scale): final fitness of every run, mean marked."""
    problems = [p for p in PROBLEMS if ("compare", p) in data]
    fig, axes = plt.subplots(1, len(problems), figsize=(4.6 * len(problems), 2.9), squeeze=False)
    for ax, p in zip(axes[0], problems):
        apply_axes_style(ax)
        groups = data[("compare", p)]
        algos = [a for a in COMPARE_ORDER if a in groups][::-1]
        for y, a in enumerate(algos):
            f = [r["official_fitness"] for r in groups[a]["runs"]]
            jitter = np.random.default_rng(y).uniform(-0.12, 0.12, len(f))
            ax.plot(f, y + jitter, "o", color=ALGORITHM_COLOURS[a], markersize=5, alpha=0.65)
            ax.plot([statistics.mean(f)] * 2, [y - 0.3, y + 0.3], color=INK, linewidth=2)
        ax.set_yticks(range(len(algos)), [ALGORITHM_LABELS[a].replace(" (k = 3)", "") for a in algos])
        ax.set_ylim(-0.6, len(algos) - 0.4)
        n = len(groups[algos[0]]["runs"])
        ax.set_title(f"{p} ({n} seeds)", loc="left", fontsize=10)
        ax.set_xlabel("official fitness f (lower is better)")
    fig.suptitle("Final fitness of every run; black bar = mean", x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    _save(fig, "compare_final_fitness.png")


def _step_interp(trace: list, grid: np.ndarray, col: int, xcol: int) -> np.ndarray:
    xs = np.array([t[xcol] for t in trace], dtype=float)
    ys = np.array([t[col] for t in trace], dtype=float)
    idx = np.searchsorted(xs, grid, side="right") - 1
    return ys[np.clip(idx, 0, len(ys) - 1)]


def plot_convergence(data: dict) -> None:
    """C vs commands applied: median and inter-quartile band over seeds, per algorithm and problem."""
    problems = [p for p in PROBLEMS if ("compare", p) in data]
    fig, axes = plt.subplots(1, len(problems), figsize=(4.6 * len(problems), 3.4), squeeze=False)
    for ax, p in zip(axes[0], problems):
        apply_axes_style(ax)
        d = load_problem_data(p)
        groups = data[("compare", p)]
        # x-range: until the last greedy / MAPLE step (+15%); the random walk would stretch it to L_max
        xmax = 1.15 * max(r["trace"][-1][0] for a in groups if a != "random_walk" for r in groups[a]["runs"])
        grid = np.linspace(0, xmax, 300)
        for a in COMPARE_ORDER:
            if a not in groups:
                continue
            curves = np.array([_step_interp(r["trace"], grid, 1, 0) for r in groups[a]["runs"]])
            # a run that stopped early keeps its final C (it would not change any more)
            med, q1, q3 = np.median(curves, 0), np.percentile(curves, 25, 0), np.percentile(curves, 75, 0)
            ax.fill_between(grid, q1, q3, color=ALGORITHM_COLOURS[a], alpha=0.2, linewidth=0)
            ax.plot(grid, med, color=ALGORITHM_COLOURS[a], linewidth=2, label=ALGORITHM_LABELS[a].replace(" (k = 3)", ""))
        ax.axhline(d.num_cubes, color=REFERENCE, linestyle="--", linewidth=1)
        ax.text(0.99, d.num_cubes, f"all {d.num_cubes}", transform=ax.get_yaxis_transform(), ha="right", va="bottom",
                fontsize=8, color=INK_SECONDARY)
        ax.set_ylim(0, d.num_cubes * 1.08)
        ax.set_xlim(0, xmax)
        if "random_walk" in groups:
            ax.annotate(f"random walk continues to {d.max_cmds:,} commands", (xmax, d.num_cubes * 0.03), ha="right",
                        fontsize=7.5, color=INK_SECONDARY)
        ax.set_title(p, loc="left", fontsize=10)
        ax.set_xlabel("commands applied (before post-processing)")
    axes[0][0].set_ylabel("correct cubes C")
    axes[0][0].legend(frameon=False, fontsize=8, loc="center right")
    fig.suptitle("Convergence: median over seeds, band = 25th-75th percentile; a stopped run keeps its final C",
                 x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    _save(fig, "convergence.png")


def plot_anytime(data: dict) -> None:
    """Best fitness reached so far vs time (log scale): what each algorithm gives when stopped early."""
    problems = [p for p in PROBLEMS if ("compare", p) in data]
    fig, axes = plt.subplots(1, len(problems), figsize=(4.6 * len(problems), 3.4), squeeze=False)
    for ax, p in zip(axes[0], problems):
        apply_axes_style(ax)
        d = load_problem_data(p)
        groups = data[("compare", p)]
        tmax = max(r["trace"][-1][2] for a in groups for r in groups[a]["runs"])
        grid = np.logspace(-2, math.log10(max(tmax, 0.02)), 200)
        for a in COMPARE_ORDER:
            if a not in groups:
                continue
            curves = []
            for r in groups[a]["runs"]:
                tr = [(t, best_possible_fitness(d, L, C)) for L, C, t in r["trace"]]
                best = np.minimum.accumulate([f for _, f in tr])
                curves.append(_step_interp([(t, f) for (t, _), f in zip(tr, best)], grid, 1, 0))
            ax.plot(grid, np.median(curves, 0), color=ALGORITHM_COLOURS[a], linewidth=2,
                    label=ALGORITHM_LABELS[a].replace(" (k = 3)", ""))
        ax.set_xscale("log")
        ax.set_title(p, loc="left", fontsize=10)
        ax.set_xlabel("seconds (log scale)")
    axes[0][0].set_ylabel("best f so far (median)")
    axes[0][0].legend(frameon=False, fontsize=8, loc="lower left")
    fig.suptitle("Anytime behaviour: fitness if the run were stopped at that moment (before post-processing; "
                 "compare runs, timed under load)",
                 x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    _save(fig, "anytime.png")


def plot_configs(groups: dict, reference: str, title: str, name: str) -> None:
    """Dot plot: every run's f per configuration, mean with 95% bootstrap CI, reference mean as a line."""
    configs = list(groups)[::-1]
    colour = ALGORITHM_COLOURS["maple"]
    fig, ax = plt.subplots(figsize=(8, 0.42 * len(configs) + 1.3))
    apply_axes_style(ax)
    for y, c in enumerate(configs):
        f = [r["official_fitness"] for r in groups[c]["runs"]]
        ax.plot(f, [y] * len(f), "o", color=colour, alpha=0.35, markersize=4)
        lo, hi = bootstrap_ci(f)
        ax.plot([lo, hi], [y, y], color=INK, linewidth=2)
        ax.plot([statistics.mean(f)], [y], "|", color=INK, markersize=12, markeredgewidth=2)
    ref = statistics.mean(r["official_fitness"] for r in groups[reference]["runs"])
    ax.axvline(ref, color=REFERENCE, linestyle="--", linewidth=1)
    ax.set_yticks(range(len(configs)), configs)
    ax.set_xlabel("official fitness f (lower is better); bar = mean with 95% CI; dashed = reference mean")
    ax.set_title(title, loc="left", fontsize=11)
    fig.tight_layout()
    _save(fig, name)


def plot_best_of(curves: dict[str, list[float]], problem: str) -> None:
    fig, ax = plt.subplots(figsize=(7, 3.6))
    apply_axes_style(ax)
    styles = {"k1": ("maple_deterministic", "k = 1 (greedy choice)"), "default": ("maple", "k = 3 (default)")}
    for key, vals in curves.items():
        colour_key, label = styles[key]
        r = np.arange(1, len(vals) + 1)
        ax.plot(r, vals, "o-", color=ALGORITHM_COLOURS[colour_key], markersize=3, linewidth=1.8)
        ax.annotate(label, (r[-1], vals[-1]), xytext=(6, 0), textcoords="offset points", fontsize=8,
                    color=INK_SECONDARY, va="center")
    ax.set_xlabel("number of independent starts R (time grows linearly with R)")
    ax.set_ylabel("expected best f of R starts")
    ax.set_title(f"{problem}: GRASP restarts, exact expectation from the stored runs", loc="left", fontsize=11)
    fig.tight_layout()
    _save(fig, f"grasp_best_of_R_{problem}.png")


def plot_scaling(summary: dict) -> dict:
    """Mean time per run vs N (log-log) per algorithm; fitted exponent where >= 2 problems exist."""
    fig, ax = plt.subplots(figsize=(6.5, 3.8))
    apply_axes_style(ax)
    fits = {}
    for a in COMPARE_ORDER:
        # only the clean timing runs (nothing else running); compare runs were timed under load
        pts = [(load_problem_data(p).num_cubes, summary[f"timing/{p}"][a]["mean_total_seconds"])
               for p in PROBLEMS if f"timing/{p}" in summary and a in summary[f"timing/{p}"]]
        if not pts:
            continue
        n, t = zip(*pts)
        ax.plot(n, t, "o-", color=ALGORITHM_COLOURS[a], linewidth=1.8)
        label = ALGORITHM_LABELS[a].replace(" (k = 3)", "")
        if len(pts) >= 2:
            slope = float(np.polyfit(np.log(n), np.log(t), 1)[0])
            fits[a] = slope
            label += f"  (slope {slope:.2f})"
        ax.annotate(label, (n[-1], t[-1]), xytext=(6, 0), textcoords="offset points", fontsize=8,
                    color=INK_SECONDARY, va="center")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("number of cubes N (log)")
    ax.set_ylabel("mean seconds per run (log)")
    ax.set_title("Empirical scaling (whole run incl. post-processing; clean timing runs only)",
                 loc="left", fontsize=10)
    fig.tight_layout()
    _save(fig, "scaling.png")
    return fits


# ----- submissions ---------------------------------------------------------------------------------
def write_submission(problem: str, rec: dict, folder: Path | None = None, algorithm: str = "MAPLE (Phase 7)") -> None:
    """ESA's submission format (Tutorial 4): a list with one dict; vector padded to 2*max_cmds+1."""
    d = load_problem_data(problem)
    x = list(rec["chromosome"])  # ends with -1
    # x has length 2L+1 and ends with -1 in a cube slot. The official vector has length 2M+1 with
    # cube slots (even index, bounds [-1, N-1]) and command slots (odd index, bounds [0, 5]); the
    # last entry must be -1. Fill with (command 0, cube -1) pairs: everything after the first -1 is ignored.
    x += [0, -1] * ((2 * d.max_cmds + 1 - len(x)) // 2)
    assert len(x) == 2 * d.max_cmds + 1 and x[-1] == -1
    folder = folder or SUB
    folder.mkdir(parents=True, exist_ok=True)
    entry = {"decisionVector": x, "problem": problem.lower(), "challenge": "spoc-3-programmable-cubes",
             "name": f"MAPLE {problem}", "description": f"{algorithm}, experiment {rec['experiment']}, "
             f"config {rec['config']}, seed {rec['seed']}"}
    (folder / f"{problem}.json").write_text(json.dumps([entry]), encoding="utf-8")
    meta = {k: rec[k] for k in ("problem", "experiment", "config", "seed", "official_fitness", "correct", "commands")}
    (folder / f"{problem}.meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")


# ----- report --------------------------------------------------------------------------------------
def fmt(x, nd=4):
    return "—" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


def report() -> None:
    data = load()
    summary: dict = {}
    tests: dict = {}
    lines = ["# Phase 8 tables (generated by experiments/phase8_report.py)\n"]

    for (exp, prob), groups in sorted(data.items()):
        key = f"{exp}/{prob}"
        summary[key] = {c: summarise(s) for c, s in groups.items() if s["runs"]}
        lines.append(f"\n## {exp} – {prob}\n")
        lines.append("| Config | Runs | Best f | Mean f [95% CI] | Worst f | Std | Mean C | Best C | Mean L | "
                     "Search s | Total s | CPU s | Evaluations | Peak MB |")
        lines.append("|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for c, s in summary[key].items():
            lines.append(
                f"| {c} | {s['runs']} | {s['best_f']:.4f} | {s['mean_f']:.4f} [{s['ci95_f'][0]:.4f}, {s['ci95_f'][1]:.4f}] | "
                f"{s['worst_f']:.4f} | {s['std_f']:.4f} | {s['mean_correct']:.1f} | {s['best_correct']} | "
                f"{s['mean_commands']:.0f} | {s['mean_seconds']:.1f} | {s['mean_total_seconds']:.1f} | "
                f"{s['mean_cpu_seconds']:.1f} | {s['mean_evaluations']:.0f} | {fmt(s['peak_memory_mb_seed0'], 2)} |")
        f = {c: [r["official_fitness"] for r in s["runs"]] for c, s in groups.items() if s["runs"]}
        if exp == "timing":
            continue  # wall-clock reference only; quality is compared in the compare experiment
        if exp == "compare":
            pairs = [(a, b) for a, b in [("maple", "greedy"), ("maple", "random_walk"), ("greedy", "random_walk")]
                     if a in f and b in f]
            tests[key] = {f"{a} vs {b}": compare(f[a], f[b]) for a, b in pairs}
        else:
            ref = "full" if exp == "ablation" else "default"
            others = [c for c in f if c != ref]
            raw = {c: compare(f[c], f[ref]) for c in others}
            adj = holm([raw[c]["p"] if raw[c]["p"] is not None else 1.0 for c in others])
            tests[key] = {f"{c} vs {ref}": {**raw[c], "p_holm": a} for c, a in zip(others, adj)}
            plot_configs(groups, ref, f"{prob}: {exp} ({len(f[ref])} seeds per configuration)", f"{exp}_{prob}.png")
        lines.append("\n| Comparison | U | p | p (Holm) | A12 (first better) |")
        lines.append("|---|---:|---:|---:|---:|")
        for name, t in tests[key].items():
            lines.append(f"| {name} | {fmt(t['U'], 1)} | {fmt(t['p'], 6) if t['p'] is not None else '—'} | "
                         f"{fmt(t.get('p_holm'), 6) if t.get('p_holm') is not None else '—'} | {t['A12']:.3f} |")

    # H3: GRASP from the sensitivity runs (k = 1 vs default k = 3)
    grasp = {}
    for (exp, prob), groups in data.items():
        if exp == "sensitivity" and "k1" in groups and "default" in groups:
            curves = {c: [expected_best_of([r["official_fitness"] for r in groups[c]["runs"]], r)
                          for r in range(1, len(groups[c]["runs"]) + 1)] for c in ("k1", "default")}
            grasp[prob] = curves
            plot_best_of(curves, prob)
            lines.append(f"\n## GRASP expected best of R starts – {prob}\n")
            lines.append("| R | k = 1 | k = 3 (default) |")
            lines.append("|---:|---:|---:|")
            for r in (1, 2, 5, 10, 20, len(curves["default"])):
                if r <= len(curves["default"]) and r <= len(curves["k1"]):
                    lines.append(f"| {r} | {curves['k1'][r - 1]:.4f} | {curves['default'][r - 1]:.4f} |")

    if any(k[0] == "compare" for k in data):
        plot_compare(data)
        plot_convergence(data)
        plot_anytime(data)
        fits = plot_scaling(summary) if any(k.startswith("timing/") for k in summary) else {}
        lines.append("\n## Empirical scaling exponents (log time vs log N)\n")
        for a, s in fits.items():
            lines.append(f"* {ALGORITHM_LABELS[a]}: {s:.2f}")
    else:
        fits = {}

    # submission files: best MAPLE run per problem over all experiments
    best: dict[str, dict] = {}
    for (exp, prob), groups in data.items():
        for c, s in groups.items():
            for r in s["runs"]:
                if r["algorithm"] == "maple" and (prob not in best or r["official_fitness"] < best[prob]["official_fitness"]):
                    best[prob] = r
    for prob, rec in best.items():
        write_submission(prob, rec)
    lines.append("\n## Best solution per problem (written to results/phase8/submissions/)\n")
    lines.append("| Problem | Experiment / config / seed | f | C | L |")
    lines.append("|---|---|---:|---:|---:|")
    for prob in PROBLEMS:
        if prob in best:
            r = best[prob]
            lines.append(f"| {prob} | {r['experiment']} / {r['config']} / {r['seed']} | {r['official_fitness']:.4f} | "
                         f"{r['correct']} | {r['commands']} |")

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps({"summary": summary, "tests": tests, "grasp_expected_best": grasp,
                                                   "scaling_exponents": fits}, indent=1), encoding="utf-8")
    (OUT / "tables.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with open(OUT / "summary.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["experiment", "problem", "config", "runs", "best_f", "mean_f", "ci_lo", "ci_hi", "worst_f", "std_f",
                    "mean_correct", "mean_commands", "mean_seconds", "mean_total_seconds", "mean_cpu_seconds",
                    "mean_evaluations", "peak_memory_mb_seed0"])
        for key, configs in summary.items():
            exp, prob = key.split("/")
            for c, s in configs.items():
                w.writerow([exp, prob, c, s["runs"], s["best_f"], s["mean_f"], *s["ci95_f"], s["worst_f"], s["std_f"],
                            s["mean_correct"], s["mean_commands"], s["mean_seconds"], s["mean_total_seconds"],
                            s["mean_cpu_seconds"], s["mean_evaluations"], s["peak_memory_mb_seed0"]])
    print((OUT / "tables.md").read_text(encoding="utf-8"))

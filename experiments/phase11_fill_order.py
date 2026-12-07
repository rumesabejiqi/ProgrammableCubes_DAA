r"""Phase 11: does an inside-out fill order help MAPLE place more cubes?

    .\.venv\Scripts\python.exe -m experiments.phase11_fill_order run --problem JWST --seeds 4 --workers 4
    .\.venv\Scripts\python.exe -m experiments.phase11_fill_order report
    .\.venv\Scripts\python.exe -m experiments.phase11_fill_order submit
    .\.venv\Scripts\python.exe -m experiments.phase11_fill_order figure   (after phase9_visualize --out results/phase11/figures)

Each configuration is MAPLE (Phase 7 default) plus the Phase 11 option ``depth_weight`` (mu): a goal cell
at depth k inside the target gets a bonus of mu * k in the PLACE score, so deep cells are filled before the
cells around them close. ``base`` is mu = 0, i.e. exactly the Phase 7/8 algorithm (same chromosome for the
same seed). Runs are appended to results/phase11/runs/<problem>.jsonl and skipped if already present.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

for _v in ("NUMBA_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

from experiments.phase8_evaluation import run_job  # noqa: E402  (same measurement code as Phase 8)
from experiments.phase8_report import a12, bootstrap_ci, compare, holm, write_submission  # noqa: E402
from scipy.stats import wilcoxon  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "phase11"
RUNS = OUT / "runs"

CONFIGS: dict[str, dict] = {
    "base": {},
    "slack3": {"goal_slack": 3},  # control: the wider goal search alone, without depth
    "mu1": {"depth_weight": 1.0},
    "mu3": {"depth_weight": 3.0},
    "mu3_slack3": {"depth_weight": 3.0, "goal_slack": 3},
    "mu6": {"depth_weight": 6.0},
    "mu10": {"depth_weight": 10.0},
    "mu10_slack3": {"depth_weight": 10.0, "goal_slack": 3},
}


def load(problem: str) -> list[dict]:
    path = RUNS / f"{problem}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def run(args) -> None:
    RUNS.mkdir(parents=True, exist_ok=True)
    done = {(r["config"], r["seed"]) for r in load(args.problem)}
    configs = args.configs or list(CONFIGS)
    jobs = [{"experiment": "fill_order", "config": c, "problem": args.problem, "algorithm": "maple", "seed": s,
             "kwargs": CONFIGS[c], "time_limit": args.time_limit}
            for s in range(args.seed_from, args.seed_from + args.seeds) for c in configs if (c, s) not in done]
    print(f"{len(jobs)} runs to do ({len(done)} already stored)", flush=True)
    path = RUNS / f"{args.problem}.jsonl"
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(run_job, j) for j in jobs]
        for f in as_completed(futures):
            r = f.result()
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(r) + "\n")
            print(f"{r['config']:>12} seed {r['seed']:>2}: C = {r['correct']}, L = {r['commands']}, "
                  f"f = {r['official_fitness']:.5f}, {r['total_seconds']:.0f} s", flush=True)


# Seeds used to choose the setting (Phase 11 tuning). Results on them are reported apart from the held-out seeds.
TUNING_SEEDS = {"JWST": set(range(4))}
CHOSEN = "mu10_slack3"  # chosen on the JWST tuning seeds; see docs/phase11_fill_order.md


def summarise(problem: str, seeds: set | None = None) -> list[dict]:
    runs = [r for r in load(problem) if seeds is None or r["seed"] in seeds]
    base = {r["seed"]: r for r in runs if r["config"] == "base"}
    rows = []
    for c in CONFIGS:
        rs = sorted((r for r in runs if r["config"] == c), key=lambda r: r["seed"])
        if not rs:
            continue
        f = [r["official_fitness"] for r in rs]
        paired = [r["correct"] - base[r["seed"]]["correct"] for r in rs if r["seed"] in base]
        lo, hi = bootstrap_ci(f) if len(f) > 1 else (f[0], f[0])
        rows.append({
            "config": c, "kwargs": CONFIGS[c], "runs": len(rs), "seeds": [r["seed"] for r in rs],
            "mean_f": statistics.mean(f), "ci95_f": [lo, hi], "best_f": min(f),
            "mean_C": statistics.mean(r["correct"] for r in rs), "mean_L": statistics.mean(r["commands"] for r in rs),
            "mean_seconds": statistics.mean(r["total_seconds"] for r in rs),
            "mean_C_gain_vs_base_same_seed": statistics.mean(paired) if paired else None,
            "A12_vs_base_f": a12(f, [base[s]["official_fitness"] for s in base]) if base and c != "base" else None,
        })
    return rows


def report(_args) -> None:
    out = {}
    for path in sorted(RUNS.glob("*.jsonl")):
        groups = {"all seeds": None}
        if path.stem in TUNING_SEEDS:
            tuning = TUNING_SEEDS[path.stem]
            seen = {r["seed"] for r in load(path.stem)}
            groups = {"tuning seeds": tuning, "held-out seeds": seen - tuning}
        out[path.stem] = {}
        for label, seeds in groups.items():
            out[path.stem][label] = rows = summarise(path.stem, seeds)
            print(f"{path.stem} ({label})")
            for r in rows:
                gain = r["mean_C_gain_vs_base_same_seed"]
                print(f"  {r['config']:>12}: n = {r['runs']:>2}, mean f = {r['mean_f']:.4f} "
                      f"[{r['ci95_f'][0]:.4f}, {r['ci95_f'][1]:.4f}], best {r['best_f']:.4f}, mean C = {r['mean_C']:.1f}, "
                      f"mean L = {r['mean_L']:.0f}, {r['mean_seconds']:.0f} s"
                      + ("" if gain is None or r["config"] == "base" else f", C gain vs base (same seeds) = {gain:+.1f}"))
    out["base_identical_to_phase8"] = same = baseline_check()
    print(f"base runs identical to the stored Phase 8 runs (same seed, same chromosome): {same}")
    out["tests"] = tests = significance()
    print("Chosen setting vs base on the seeds NOT used for tuning (Holm over the three problems):")
    for k, v in tests.items():
        print(f"  {k}: n = {v['n']}, Mann-Whitney p = {v['p']:.2e} (Holm {v['p_holm']:.2e}), A12 = {v['A12']:.3f}, "
              f"Wilcoxon paired p = {v['p_paired']:.2e}, C better/equal/worse on {v['C_wins_ties_losses']}")
    (OUT / "summary.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


def baseline_check() -> dict:
    """Is every Phase 11 'base' run the very same command sequence as the Phase 8 MAPLE run with that seed?"""
    res = {}
    for problem in ("ISS", "JWST", "Enterprise"):
        p8 = {}  # default MAPLE, no time limit, from the compare and timing experiments of Phase 8
        for path in (ROOT / "results" / "phase8" / "runs").glob(f"*_{problem}.jsonl"):
            for line in path.read_text(encoding="utf-8").splitlines():
                r = json.loads(line)
                if (r["config"] == "maple" and r["algorithm"] == "maple" and not r["kwargs"] and not r.get("memory")
                        and r.get("time_limit") is None):
                    p8[r["seed"]] = r["chromosome"]
        base = [r for r in load(problem) if r["config"] == "base" and r["seed"] in p8]
        if base:
            res[problem] = {"compared": len(base), "identical": sum(r["chromosome"] == p8[r["seed"]] for r in base)}
    return res


def significance() -> dict:
    """CHOSEN vs base on held-out seeds only: Mann-Whitney U (two-sided) with Holm over the problems,
    Vargha-Delaney A12 (chance a CHOSEN run has lower f than a base run) and a paired Wilcoxon test (same seed)."""
    raw = {}
    for problem in ("ISS", "JWST", "Enterprise"):
        runs = [r for r in load(problem) if r["seed"] not in TUNING_SEEDS.get(problem, set())]
        a = {r["seed"]: r for r in runs if r["config"] == CHOSEN}
        b = {r["seed"]: r for r in runs if r["config"] == "base"}
        seeds = sorted(a.keys() & b.keys())
        if len(seeds) < 2:
            continue
        x = [a[s]["official_fitness"] for s in seeds]
        y = [b[s]["official_fitness"] for s in seeds]
        dc = [a[s]["correct"] - b[s]["correct"] for s in seeds]
        res = compare(x, y)
        diffs = [u - v for u, v in zip(x, y)]
        res["p_paired"] = float(wilcoxon(diffs).pvalue) if any(diffs) else 1.0
        res |= {"n": len(seeds), "seeds": seeds, "mean_f_chosen": statistics.mean(x), "mean_f_base": statistics.mean(y),
                "mean_C_gain": statistics.mean(dc),
                "C_wins_ties_losses": [sum(d > 0 for d in dc), sum(d == 0 for d in dc), sum(d < 0 for d in dc)]}
        raw[f"{problem}: {CHOSEN} vs base"] = res
    for (k, v), adj in zip(raw.items(), holm([v["p"] for v in raw.values()])):
        v["p_holm"] = adj
    return raw


def submit(_args) -> None:
    """Best Phase 11 run (any depth-weighted setting, any seed) per problem -> results/phase11/submissions."""
    for problem in ("ISS", "JWST", "Enterprise"):
        runs = [r for r in load(problem) if r["config"] != "base"]
        if not runs:
            continue
        best = min(runs, key=lambda r: r["official_fitness"])
        write_submission(problem, best, OUT / "submissions", algorithm="MAPLE + inside-out fill order (Phase 11)")
        print(f"{problem}: {best['config']} seed {best['seed']}, C = {best['correct']}, L = {best['commands']}, "
              f"f = {best['official_fitness']:.5f}")


def figure(_args) -> None:
    """Phase 8 vs Phase 11 best JWST solution, layer by layer, one above the other (both images are drawn from
    replays verified against ESA by phase9_visualize)."""
    import matplotlib  # noqa: PLC0415

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    for problem in ("JWST", "Enterprise", "ISS"):
        old = ROOT / "results" / "phase9" / f"{problem}_result_layers.png"
        new = OUT / "figures" / f"{problem}_result_layers.png"
        if not (old.exists() and new.exists()):
            continue
        a, b = plt.imread(old), plt.imread(new)
        fig, axes = plt.subplots(2, 1, figsize=(a.shape[1] / 100, (a.shape[0] + b.shape[0]) / 100 + 0.8))
        for ax, img, title in zip(axes, (a, b), ("MAPLE, Phase 8 (best solution)",
                                                 "MAPLE + inside-out fill order, Phase 11 (best solution)")):
            ax.imshow(img)
            ax.set_axis_off()
            ax.set_title(title, fontsize=15, fontweight="bold", loc="left")
        fig.tight_layout()
        fig.savefig(OUT / "figures" / f"{problem}_phase8_vs_phase11.png", dpi=100)
        plt.close(fig)
        print("wrote", OUT / "figures" / f"{problem}_phase8_vs_phase11.png")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run")
    p.add_argument("--problem", default="JWST")
    p.add_argument("--seeds", type=int, default=4)
    p.add_argument("--seed-from", type=int, default=0)
    p.add_argument("--configs", nargs="*", choices=list(CONFIGS))
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--time-limit", type=float, default=None)
    sub.add_parser("report")
    sub.add_parser("submit")
    sub.add_parser("figure")
    args = ap.parse_args()
    {"run": run, "report": report, "submit": submit, "figure": figure}[args.cmd](args)


if __name__ == "__main__":
    main()

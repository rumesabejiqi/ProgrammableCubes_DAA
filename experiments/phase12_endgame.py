r"""Phase 12: entry-pair anti-sealing + endgame transactions on top of Phase 11's MAPLE.

    .\.venv\Scripts\python.exe -m experiments.phase12_endgame run --problem JWST --seeds 20 --workers 8
    .\.venv\Scripts\python.exe -m experiments.phase12_endgame report
    .\.venv\Scripts\python.exe -m experiments.phase12_endgame polish --problem Enterprise
    .\.venv\Scripts\python.exe -m experiments.phase12_endgame submit

Configurations (src/algorithms/phase12.py):
  p11_endgame  construction = Phase 11 exactly (entry_rule off; tested to be the same chromosome), then the endgame.
               Its stored 'construction' result IS the Phase 11 run with that seed: the control.
  p12          entry-pair rule in stage 1, Phase 7 rule in stage 2, then the endgame: the Phase 12 algorithm.
  p12_pocket   p12 + the pocket check (ablation)
  p12_one_stage p12 without stage 2 (ablation: the strict rule alone deadlocks)
  p12_phase7_order  p12 with Phase 7's fill order (cheapest goal first) instead of inside-out
  p12_polish   (subcommand polish) a second endgame pass with larger limits on the best p12 run of a problem
Every run stores the construction alone and the final result, both scored by ESA's evaluator.
Runs are appended to results/phase12/runs/<problem>.jsonl and skipped if already present.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

for _v in ("NUMBA_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

from experiments.phase8_evaluation import _evaluator, downsample  # noqa: E402
from experiments.phase8_report import a12, bootstrap_ci, compare, holm, write_submission  # noqa: E402
from scipy.stats import wilcoxon  # noqa: E402
from src.algorithms.phase12 import polish, run_phase12  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "phase12"
RUNS = OUT / "runs"

CONFIGS: dict[str, dict] = {
    "p11_endgame": {"entry_rule": False},
    "p12": {},
    "p12_pocket": {"pocket": True},
    "p12_one_stage": {"two_stage": False},
    "p12_phase7_order": {"depth_weight": 0.0, "goal_slack": 1},  # Phase 7 fill order (cheapest goal first) + Phase 12
}
MAIN = ("p11_endgame", "p12")
# Seeds looked at while designing Phase 12 (prototype runs on JWST). Reported apart from the held-out seeds.
TUNING_SEEDS = {"JWST": set(range(8))}


def load(problem: str) -> list[dict]:
    path = RUNS / f"{problem}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def run_job(job: dict) -> dict:
    ev = _evaluator(job["problem"])
    cpu0, wall0 = time.process_time(), time.perf_counter()
    r = run_phase12(ev, job["seed"], **job["kwargs"])
    stats = r.params["stats"]
    return {**job, "official_fitness": r.official_fitness, "correct": r.correct, "commands": r.commands,
            "raw_commands": r.raw_commands, "seconds": r.seconds, "total_seconds": round(time.perf_counter() - wall0, 3),
            "cpu_seconds": round(time.process_time() - cpu0, 3), "evaluations": r.candidate_evaluations,
            "stop_reason": r.stop_reason, "construction": stats.get("construction"), "stats": stats,
            "trace": downsample(r.trace), "chromosome": r.chromosome}


def run(args) -> None:
    RUNS.mkdir(parents=True, exist_ok=True)
    done = {(r["config"], r["seed"]) for r in load(args.problem)}
    configs = args.configs or list(MAIN)
    jobs = [{"experiment": "endgame", "config": c, "problem": args.problem, "seed": s, "kwargs": CONFIGS[c]}
            for s in range(args.seed_from, args.seed_from + args.seeds) for c in configs if (c, s) not in done]
    print(f"{len(jobs)} runs to do ({len(done)} already stored)", flush=True)
    path = RUNS / f"{args.problem}.jsonl"
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(run_job, j) for j in jobs]
        for f in as_completed(futures):
            r = f.result()
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(r) + "\n")
            c = r["construction"] or {}
            print(f"{r['config']:>13} seed {r['seed']:>2}: construction C = {c.get('correct')}, L = {c.get('commands')}"
                  f" -> final C = {r['correct']}, L = {r['commands']}, f = {r['official_fitness']:.5f}, "
                  f"{r['total_seconds']:.0f} s", flush=True)


def _rows(problem: str, seeds: set | None) -> list[dict]:
    runs = [r for r in load(problem) if seeds is None or r["seed"] in seeds]
    rows = []
    for c in [*CONFIGS, "p12_polish"]:
        rs = sorted((r for r in runs if r["config"] == c), key=lambda r: r["seed"])
        if not rs:
            continue
        for stage in ("construction", "final"):
            get = (lambda r: r["construction"]) if stage == "construction" else (lambda r: r)
            f = [get(r)["official_fitness"] for r in rs]
            lo, hi = bootstrap_ci(f)
            rows.append({"config": c, "stage": stage, "runs": len(rs), "seeds": [r["seed"] for r in rs],
                         "mean_f": statistics.mean(f), "ci95_f": [lo, hi], "best_f": min(f),
                         "mean_C": statistics.mean(get(r)["correct"] for r in rs),
                         "best_C": max(get(r)["correct"] for r in rs),
                         "mean_L": statistics.mean(get(r)["commands"] for r in rs),
                         "mean_seconds": statistics.mean(r["total_seconds"] for r in rs)})
    return rows


def significance() -> dict:
    """On held-out seeds, paired by seed: (a) Phase 12 vs Phase 11 (= p11_endgame's construction),
    (b) Phase 12 vs p11_endgame (what the entry-pair rule adds when both have the endgame).
    Mann-Whitney U (two-sided), Holm over all tests, A12, paired Wilcoxon."""
    raw = {}
    for problem in ("ISS", "JWST", "Enterprise"):
        runs = [r for r in load(problem) if r["seed"] not in TUNING_SEEDS.get(problem, set())]
        p12 = {r["seed"]: r for r in runs if r["config"] == "p12"}
        ctl = {r["seed"]: r for r in runs if r["config"] == "p11_endgame"}
        seeds = sorted(p12.keys() & ctl.keys())
        if len(seeds) < 2:
            continue
        for label, other in (("Phase 12 vs Phase 11", lambda s: ctl[s]["construction"]),
                             ("Phase 12 vs Phase 11 + endgame", lambda s: ctl[s])):
            x = [p12[s]["official_fitness"] for s in seeds]
            y = [other(s)["official_fitness"] for s in seeds]
            dc = [p12[s]["correct"] - other(s)["correct"] for s in seeds]
            res = compare(x, y)
            diffs = [u - v for u, v in zip(x, y)]
            res["p_paired"] = float(wilcoxon(diffs).pvalue) if any(diffs) else 1.0
            res |= {"n": len(seeds), "seeds": seeds, "mean_f_phase12": statistics.mean(x), "mean_f_other": statistics.mean(y),
                    "mean_C_gain": statistics.mean(dc),
                    "C_wins_ties_losses": [sum(d > 0 for d in dc), sum(d == 0 for d in dc), sum(d < 0 for d in dc)]}
            raw[f"{problem}: {label}"] = res
    ps = [v["p"] for v in raw.values()]
    for v, adj in zip(raw.values(), holm(ps) if ps else []):
        v["p_holm"] = adj
    return raw


def control_check() -> dict:
    """Is every p11_endgame construction the very same run as the stored Phase 11 run (mu10_slack3, same seed)?"""
    res = {}
    for problem in ("ISS", "JWST", "Enterprise"):
        path = ROOT / "results" / "phase11" / "runs" / f"{problem}.jsonl"
        if not path.exists():
            continue
        p11 = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r["config"] == "mu10_slack3":
                p11[r["seed"]] = (r["correct"], r["commands"], r["official_fitness"])
        ctl = [r for r in load(problem) if r["config"] == "p11_endgame" and r["seed"] in p11]
        if ctl:
            same = sum((r["construction"]["correct"], r["construction"]["commands"], r["construction"]["official_fitness"])
                       == p11[r["seed"]] for r in ctl)
            res[problem] = {"compared": len(ctl), "identical": same}
    return res


def report(_args) -> None:
    out = {}
    for path in sorted(RUNS.glob("*.jsonl")):
        problem = path.stem
        groups = {"all seeds": None}
        if problem in TUNING_SEEDS:
            seen = {r["seed"] for r in load(problem)}
            groups = {"tuning seeds": TUNING_SEEDS[problem], "held-out seeds": seen - TUNING_SEEDS[problem]}
        out[problem] = {}
        for label, seeds in groups.items():
            out[problem][label] = rows = _rows(problem, seeds)
            print(f"{problem} ({label})")
            for r in rows:
                print(f"  {r['config']:>13} {r['stage']:>12}: n = {r['runs']:>2}, mean f = {r['mean_f']:.4f} "
                      f"[{r['ci95_f'][0]:.4f}, {r['ci95_f'][1]:.4f}], best f {r['best_f']:.4f}, mean C = {r['mean_C']:.1f} "
                      f"(best {r['best_C']}), mean L = {r['mean_L']:.0f}, {r['mean_seconds']:.0f} s")
    out["control_identical_to_phase11"] = same = control_check()
    print(f"p11_endgame constructions identical to the stored Phase 11 runs: {same}")
    out["tests"] = tests = significance()
    print("Held-out seeds, paired by seed (Holm over all tests):")
    for k, v in tests.items():
        print(f"  {k}: n = {v['n']}, mean C gain = {v['mean_C_gain']:+.1f}, Mann-Whitney p = {v['p']:.2e} "
              f"(Holm {v['p_holm']:.2e}), A12 = {v['A12']:.3f}, Wilcoxon paired p = {v['p_paired']:.2e}, "
              f"C better/equal/worse {v['C_wins_ties_losses']}")
    (OUT / "summary.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


def polish_best(args) -> None:
    """Second, deeper endgame pass (phase12.DEEP) on the best p12 run of a problem; stored as config 'p12_polish'."""
    runs = [r for r in load(args.problem) if r["config"] == "p12"]
    best = min(runs, key=lambda r: r["official_fitness"])
    ev = _evaluator(args.problem)
    wall0 = time.perf_counter()
    r = polish(ev, best["chromosome"], seed=best["seed"])
    rec = {"experiment": "endgame", "config": "p12_polish", "problem": args.problem, "seed": best["seed"],
           "kwargs": {"polish_of": "p12"}, "official_fitness": r.official_fitness, "correct": r.correct,
           "commands": r.commands, "raw_commands": r.raw_commands, "seconds": r.seconds,
           "total_seconds": round(time.perf_counter() - wall0, 3), "cpu_seconds": None, "evaluations": 0,
           "stop_reason": r.stop_reason,
           "construction": {"correct": best["correct"], "commands": best["commands"],
                            "official_fitness": best["official_fitness"]},  # here: the input of the polish pass
           "stats": r.params["stats"], "trace": r.trace, "chromosome": r.chromosome}
    with (RUNS / f"{args.problem}.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")
    print(f"{args.problem} seed {best['seed']}: C {best['correct']} L {best['commands']} f {best['official_fitness']:.5f} -> "
          f"C {r.correct} L {r.commands} f {r.official_fitness:.5f} ({rec['total_seconds']:.0f} s)")


def submit(_args) -> None:
    """Best Phase 12 run per problem (configs p12*, any seed) -> results/phase12/submissions."""
    for problem in ("ISS", "JWST", "Enterprise"):
        runs = [r for r in load(problem) if r["config"].startswith("p12")]
        if not runs:
            continue
        best = min(runs, key=lambda r: r["official_fitness"])
        write_submission(problem, best, OUT / "submissions",
                         algorithm="MAPLE + inside-out order + entry-pair anti-sealing + endgame (Phase 12)")
        print(f"{problem}: {best['config']} seed {best['seed']}, C = {best['correct']}, L = {best['commands']}, "
              f"f = {best['official_fitness']:.5f}")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run")
    p.add_argument("--problem", default="JWST")
    p.add_argument("--seeds", type=int, default=4)
    p.add_argument("--seed-from", type=int, default=0)
    p.add_argument("--configs", nargs="*", choices=list(CONFIGS))
    p.add_argument("--workers", type=int, default=4)
    sub.add_parser("report")
    sub.add_parser("submit")
    q = sub.add_parser("polish")
    q.add_argument("--problem", default="JWST")
    args = ap.parse_args()
    {"run": run, "report": report, "submit": submit, "polish": polish_best}[args.cmd](args)


if __name__ == "__main__":
    main()

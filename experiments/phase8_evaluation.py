"""Phase 8: experimental evaluation (protocol: docs/phase8_experimental_evaluation.md).

Run from the project root, for example:
    .\\.venv\\Scripts\\python.exe -m experiments.phase8_evaluation run --experiment compare --problem ISS --seeds 30
    .\\.venv\\Scripts\\python.exe -m experiments.phase8_evaluation run --experiment ablation --problem ISS --seeds 30 --workers 4
    .\\.venv\\Scripts\\python.exe -m experiments.phase8_evaluation report

Every finished run is appended at once to results/phase8/runs/<experiment>_<problem>.jsonl.
A repeated command skips runs that are already stored, so an interrupted experiment can be resumed.
Every solution is re-scored by ESA's evaluator inside ``finalize`` (a mismatch stops the run).

Timing: ``compare`` runs one job at a time (workers = 1) so wall times are comparable.
Experiments with workers > 1 run independent jobs in parallel processes. Their times are
measured under load, so for them we compare CPU time and BFS calls, not wall time.
"""

from __future__ import annotations

import argparse
import json
import os
import time
import tracemalloc
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

# One thread per process for numeric libraries: parallel runs then do not compete through
# hidden thread pools, and CPU time stays comparable. This does not change any result.
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMBA_NUM_THREADS"):
    os.environ.setdefault(_var, "1")

from src.algorithms.greedy import run_greedy  # noqa: E402
from src.algorithms.maple import run_maple  # noqa: E402
from src.algorithms.random_walk import run_random_walk  # noqa: E402
from src.core.official import OfficialEvaluator  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "phase8"
RUNS = OUT / "runs"
ALGORITHMS = {"random_walk": run_random_walk, "greedy": run_greedy, "maple": run_maple}

# experiment -> config -> (algorithm, keyword arguments)
EXPERIMENTS: dict[str, dict[str, tuple[str, dict]]] = {
    "compare": {
        "random_walk": ("random_walk", {}),
        "greedy": ("greedy", {}),
        "maple": ("maple", {}),
    },
    # clean wall-clock times: the compare configs, run with NOTHING else running on the machine
    "timing": {
        "random_walk": ("random_walk", {}),
        "greedy": ("greedy", {}),
        "maple": ("maple", {}),
    },
    # H4: leave one neighbourhood (or rule) out of the Phase 7 default
    "ablation": {
        "full": ("maple", {}),
        "no_relay": ("maple", {"use_relay": False}),
        "no_peel": ("maple", {"use_peel": False}),
        "no_lookahead": ("maple", {"use_lookahead": False}),
        "no_evict": ("maple", {"use_evict": False}),
        "no_anti_seal": ("maple", {"anti_seal": False}),
        "place_only": ("maple", {"use_relay": False, "use_peel": False, "use_lookahead": False, "use_evict": False}),
    },
    # H3 and parameter sensitivity: one factor at a time around the default (k=3, lambda=1, slack=1)
    "sensitivity": {
        "default": ("maple", {}),
        "k1": ("maple", {"rcl_size": 1}),
        "k2": ("maple", {"rcl_size": 2}),
        "k5": ("maple", {"rcl_size": 5}),
        "k8": ("maple", {"rcl_size": 8}),
        "lambda0": ("maple", {"enclosure_weight": 0.0}),
        "lambda0.5": ("maple", {"enclosure_weight": 0.5}),
        "lambda2": ("maple", {"enclosure_weight": 2.0}),
        "slack0": ("maple", {"goal_slack": 0}),
        "slack2": ("maple", {"goal_slack": 2}),
    },
}

_EV: dict[str, OfficialEvaluator] = {}


def _evaluator(problem: str) -> OfficialEvaluator:
    if problem not in _EV:
        _EV[problem] = OfficialEvaluator(problem)
    return _EV[problem]


def downsample(trace: list, keep: int = 400) -> list:
    """Keep at most ``keep`` trace points (always the first and the last)."""
    if len(trace) <= keep:
        return trace
    step = (len(trace) - 1) / (keep - 1)
    return [trace[round(i * step)] for i in range(keep)]


def run_job(job: dict) -> dict:
    """One run in the current process. With job['memory'] the run is repeated under tracemalloc."""
    ev = _evaluator(job["problem"])
    fn = ALGORITHMS[job["algorithm"]]
    kw = dict(job["kwargs"])
    if job.get("time_limit") is not None:
        kw["time_limit"] = job["time_limit"]
    if job.get("memory"):
        fn(ev, job["seed"], **{**kw, "max_steps": 5})  # warm-up: load numba code and caches outside the measurement
        tracemalloc.start()
        try:
            r = fn(ev, job["seed"], **kw)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        return {**job, "peak_memory_mb": round(peak / 2**20, 3), "official_fitness": r.official_fitness}
    cpu0, wall0 = time.process_time(), time.perf_counter()
    r = fn(ev, job["seed"], **kw)
    cpu, wall = time.process_time() - cpu0, time.perf_counter() - wall0
    stats = r.params.get("stats") if isinstance(r.params, dict) else None
    return {
        **job,
        "official_fitness": r.official_fitness, "correct": r.correct, "commands": r.commands,
        "raw_commands": r.raw_commands,
        "seconds": r.seconds,  # search only (as in Phases 4-7)
        "total_seconds": round(wall, 3), "cpu_seconds": round(cpu, 3),  # whole call: + post-processing + ESA re-scoring
        "evaluations": r.candidate_evaluations, "stop_reason": r.stop_reason, "stats": stats,
        "trace": downsample(r.trace), "chromosome": r.chromosome,
    }


def jobs_for(experiment: str, problem: str, seeds: int, time_limit: float | None, memory: bool) -> list[dict]:
    jobs = []
    for config, (algorithm, kwargs) in EXPERIMENTS[experiment].items():
        for seed in range(seeds):
            jobs.append({"experiment": experiment, "config": config, "problem": problem, "algorithm": algorithm,
                         "seed": seed, "kwargs": kwargs, "time_limit": time_limit})
        if memory:
            jobs.append({"experiment": experiment, "config": config, "problem": problem, "algorithm": algorithm,
                         "seed": 0, "kwargs": kwargs, "time_limit": time_limit, "memory": True})
    return jobs


def load_runs(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _key(j: dict) -> tuple:
    return (j["config"], j["seed"], bool(j.get("memory")))


def run(args) -> None:
    RUNS.mkdir(parents=True, exist_ok=True)
    path = RUNS / f"{args.experiment}_{args.problem}.jsonl"
    done = {_key(r) for r in load_runs(path)}
    configs = set(args.configs.split(",")) if args.configs else None
    todo = [j for j in jobs_for(args.experiment, args.problem, args.seeds, args.time_limit, not args.no_memory)
            if _key(j) not in done and (configs is None or j["config"] in configs)]
    print(f"{len(todo)} runs to do ({len(done)} already stored in {path.name})", flush=True)

    def store(rec: dict) -> None:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        if rec.get("memory"):
            print(f"  {rec['config']:<14} memory seed 0: {rec['peak_memory_mb']} MB", flush=True)
        else:
            print(f"  {rec['config']:<14} seed {rec['seed']:>2}: f={rec['official_fitness']:.4f} C={rec['correct']} "
                  f"L={rec['commands']} {rec['seconds']:.1f}s cpu={rec['cpu_seconds']:.1f}s {rec['stop_reason']}", flush=True)

    if args.workers <= 1:
        for job in todo:
            store(run_job(job))
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            futures = [pool.submit(run_job, j) for j in todo]
            for fut in as_completed(futures):
                store(fut.result())


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--experiment", choices=list(EXPERIMENTS), required=True)
    r.add_argument("--problem", required=True)
    r.add_argument("--seeds", type=int, default=30)
    r.add_argument("--configs", help="comma-separated subset of the experiment's configs")
    r.add_argument("--time-limit", type=float, default=None, help="per-run limit in seconds (all algorithms)")
    r.add_argument("--workers", type=int, default=1)
    r.add_argument("--no-memory", action="store_true", help="skip the extra tracemalloc run per config")
    sub.add_parser("report")
    args = ap.parse_args()
    if args.cmd == "run":
        run(args)
    else:
        from experiments.phase8_report import report  # noqa: PLC0415

        report()


if __name__ == "__main__":
    main()

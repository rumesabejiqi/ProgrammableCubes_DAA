"""Command-line entry point.

    python -m src.main smoke --problem ISS
    python -m src.main run --algorithm greedy --problem ISS --seed 0 --out greedy_iss.json
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from pathlib import Path

import numpy as np

from src.core.chromosome import encode
from src.core.official import PROBLEMS, OfficialEvaluator
from src.evaluation.metrics import count_correct

log = logging.getLogger("cubes")


def smoke(problem: str, seed: int) -> None:
    t0 = time.perf_counter()
    ev = OfficialEvaluator(problem)
    d = ev.data
    log.info("Loaded %s in %.1fs (includes numba compilation on first run)", problem, time.perf_counter() - t0)
    log.info("cubes=%d types=%d max_cmds=%d fitness_offset=%.6f", d.num_cubes, d.num_cube_types, d.max_cmds, d.fitness_offset)

    c0 = count_correct(d.initial_positions, d.initial_types, d.target_positions, d.target_types)
    f0 = 0.9 * c0 / d.num_cubes + 0.1
    log.info("C0 = %d cubes already correct -> F0 = %.6f (json says %.6f)", c0, f0, d.fitness_offset)

    # 1) Empty chromosome: must score 0 by definition of the official fitness.
    log.info("Fitness of empty chromosome [-1]: %.3e  (expected ~0)", ev.evaluate(np.array([-1])))

    # 2) 100 random commands, like ESA's tutorials: shows how many are illegal.
    rng = np.random.default_rng(seed)
    moves = [(int(rng.integers(d.num_cubes)), int(rng.integers(6))) for _ in range(100)]
    sim = ev.new_ensemble()
    legal = sum(sim.apply_single_update_step(c, m) for c, m in moves)
    t1 = time.perf_counter()
    fit = ev.evaluate(encode(moves))
    log.info("100 random commands: %d legal, %d illegal; fitness = %.6f (%.3fs)", legal, 100 - legal, fit, time.perf_counter() - t1)


# Phase 11: MAPLE with the inside-out fill order (docs/phase11_fill_order.md). "maple" stays the Phase 8 version.
# Phase 12 ("phase12"): Phase 11 + entry-pair anti-sealing + endgame transactions (docs/phase12_endgame.md).
INSIDE_OUT = {"depth_weight": 10.0, "goal_slack": 3}


def run(algorithm: str, problem: str, seed: int, time_limit: float | None, out: str | None) -> None:
    from src.algorithms.greedy import run_greedy
    from src.algorithms.maple import run_maple
    from src.algorithms.phase12 import run_phase12
    from src.algorithms.random_walk import run_random_walk

    fn = {"greedy": run_greedy, "random_walk": run_random_walk, "maple": run_maple, "maple_inside_out": run_maple,
          "phase12": run_phase12}[algorithm]
    extra = INSIDE_OUT if algorithm == "maple_inside_out" else {}
    result = fn(OfficialEvaluator(problem), seed=seed, time_limit=time_limit, **extra)
    print(json.dumps(result.summary(), indent=2))
    if out:
        Path(out).write_text(json.dumps({"summary": result.summary(), "chromosome": result.chromosome}), encoding="utf-8")
        log.info("Saved solution to %s", out)


def main() -> None:
    parser = argparse.ArgumentParser(description="Programmable Cubes optimizer")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_smoke = sub.add_parser("smoke", help="check that the official evaluator works")
    p_smoke.add_argument("--problem", choices=PROBLEMS, default="ISS")
    p_smoke.add_argument("--seed", type=int, default=0)
    p_run = sub.add_parser("run", help="run one algorithm once and validate it with ESA's evaluator")
    p_run.add_argument("--algorithm", choices=["random_walk", "greedy", "maple", "maple_inside_out", "phase12"], required=True)
    p_run.add_argument("--problem", choices=PROBLEMS, default="ISS")
    p_run.add_argument("--seed", type=int, default=0)
    p_run.add_argument("--time-limit", type=float, default=None, help="seconds")
    p_run.add_argument("--out", default=None, help="optional JSON file for the solution")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    if args.cmd == "smoke":
        smoke(args.problem, args.seed)
    elif args.cmd == "run":
        run(args.algorithm, args.problem, args.seed, args.time_limit, args.out)


if __name__ == "__main__":
    main()

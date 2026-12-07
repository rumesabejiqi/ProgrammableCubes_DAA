"""Shared result type and finalisation for every algorithm.

``finalize`` turns a raw move history into a validated solution:
post-processing (Theorem 3), conversion to the official chromosome, and a
check that ESA's evaluator gives exactly the score we predicted. A mismatch
raises an error, so a bug cannot silently produce a wrong result.
"""

from __future__ import annotations

import logging
import time
from dataclasses import asdict, dataclass, field

import numpy as np

from src.core.chromosome import encode
from src.core.official import OfficialEvaluator
from src.core.state import AssemblyState
from src.evaluation.metrics import best_possible_fitness
from src.optimization.postprocess import best_prefix, correct_count_trace, merge_same_cube_runs, remove_reversals

log = logging.getLogger("cubes")


@dataclass
class RunResult:
    algorithm: str
    problem: str
    seed: int
    params: dict
    stop_reason: str
    seconds: float
    candidate_evaluations: int  # how many (cube, command) candidates were scored
    raw_commands: int  # before post-processing
    commands: int  # L(x) after post-processing
    correct: int  # C(x)
    official_fitness: float  # ESA's udp.fitness (lower is better)
    trace: list = field(default_factory=list)  # [(step, C, elapsed_seconds), ...]
    chromosome: list | None = None

    def summary(self) -> dict:
        d = asdict(self)
        d.pop("trace")
        d.pop("chromosome")
        return d


def finalize(
    algorithm: str, state: AssemblyState, evaluator: OfficialEvaluator, *, seed: int, params: dict,
    stop_reason: str, t_start: float, candidate_evaluations: int, trace: list, keep_chromosome: bool = True,
    merge_runs: bool = False,
) -> RunResult:
    seconds = time.perf_counter() - t_start
    d = state.data
    raw = list(state.history)
    moves = remove_reversals(raw)
    if merge_runs:  # merge, then remove reversals that merging brought next to each other, then merge again
        moves = merge_same_cube_runs(d, remove_reversals(merge_same_cube_runs(d, moves)))
    c0 = int(sum(state.target_type.get(tuple(p)) == t for p, t in zip(d.initial_positions.tolist(), d.initial_types.tolist())))
    c_trace = correct_count_trace(moves, c0, state.types, state.target_type)
    moves, c_final = best_prefix(moves, c_trace, state.w)

    chromosome = encode((m.cube, m.command) for m in moves)
    predicted = best_possible_fitness(d, len(moves), n_correct=c_final)
    official = evaluator.evaluate(chromosome)  # validates the format, then runs ESA's code
    if abs(official - predicted) > 1e-9:
        raise RuntimeError(f"Validation failed: official {official} != predicted {predicted}")
    log.info(
        "%s %s seed=%d: C=%d/%d L=%d (raw %d) f=%.6f in %.1fs [%s]",
        algorithm, d.name, seed, c_final, d.num_cubes, len(moves), len(raw), official, seconds, stop_reason,
    )
    return RunResult(
        algorithm=algorithm, problem=d.name, seed=seed, params=params, stop_reason=stop_reason, seconds=round(seconds, 4),
        candidate_evaluations=candidate_evaluations, raw_commands=len(raw), commands=len(moves), correct=c_final,
        official_fitness=official, trace=trace, chromosome=chromosome.tolist() if keep_chromosome else None,
    )


def rng_from_seed(seed: int) -> np.random.Generator:
    return np.random.default_rng(seed)

"""Baseline 1: random legal walk.

Pick (cube, command) uniformly at random. If ESA's simulator says it is legal,
keep it; otherwise discard it and draw again (rejection sampling). Because every
pair is drawn with equal probability and only legal ones are kept, each step is
uniform over the legal moves of the current state, without listing them.

Unlike ESA's tutorial (random commands including illegal ones), no illegal
command ever enters the solution. Post-processing then keeps the best prefix.

Pseudocode
    S <- S0; A <- []
    while |A| < max_steps:
        draw cube c ~ U{0..N-1}, command m ~ U{0..5}
        if legal(S, c, m): S <- T(S, (c, m)); append (c, m) to A
    return finalize(A)          # remove reversals, best prefix, official check
"""

from __future__ import annotations

import time

from src.algorithms.base import RunResult, finalize, rng_from_seed
from src.core.official import OfficialEvaluator
from src.core.state import AssemblyState


def run_random_walk(evaluator: OfficialEvaluator, seed: int, max_steps: int | None = None, time_limit: float | None = None) -> RunResult:
    d = evaluator.data
    max_steps = d.max_cmds if max_steps is None else max_steps
    params = {"max_steps": max_steps, "time_limit": time_limit}
    rng = rng_from_seed(seed)
    t0 = time.perf_counter()
    state = AssemblyState(d)
    trace = [(0, state.C, 0.0)]
    draws = 0
    stop = "max_steps"
    while state.L < max_steps:
        draws += 1
        if state.apply(int(rng.integers(d.num_cubes)), int(rng.integers(6))) is not None:
            trace.append((state.L, state.C, round(time.perf_counter() - t0, 4)))
        if time_limit is not None and time.perf_counter() - t0 > time_limit:
            stop = "time_limit"
            break
    return finalize("random_walk", state, evaluator, seed=seed, params=params, stop_reason=stop,
                    t_start=t0, candidate_evaluations=draws, trace=trace)

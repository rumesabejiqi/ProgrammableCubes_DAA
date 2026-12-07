"""Baseline 2: greedy best-improvement descent.

At every step, list all legal moves and score each one with a lexicographic key

    key(move) = ( dC , -dD )

* dC in {-1, 0, +1}: change in the number of correctly placed cubes.
* dD: change in the moved cube's L1 distance to the nearest unfilled target cell
  of its own type (only for cubes that are not yet correct).

Take the move with the largest key, breaking ties at random with the seed. Stop
when no move has key > (0, 0): a local optimum of the heuristic.

Pseudocode
    S <- S0; A <- []
    loop until |A| = max_steps:
        best <- argmax_{(c,m) legal in S} ( dC(c,m), -dD(c,m) )     # random tie-break
        if key(best) <= (0, 0): stop  ("local optimum")
        S <- T(S, best); append best to A
    return finalize(A)

Cost per step: enumerating legal moves is O(N * B), where B is the detachability
check (O(N^2) worst case, Phase 3). Scoring is O(log n) per candidate via the k-d tree.
"""

from __future__ import annotations

import time

from src.algorithms.base import RunResult, finalize, rng_from_seed
from src.core.distance import UnfilledTargetIndex
from src.core.moves import legal_moves
from src.core.official import OfficialEvaluator
from src.core.state import AssemblyState


def run_greedy(
    evaluator: OfficialEvaluator, seed: int, max_steps: int | None = None, time_limit: float | None = None, state_hook=None
) -> RunResult:
    """``state_hook(state)``, if given, sees the final state before post-processing (for analysis)."""
    d = evaluator.data
    max_steps = d.max_cmds if max_steps is None else max_steps
    params = {"max_steps": max_steps, "time_limit": time_limit}
    rng = rng_from_seed(seed)
    t0 = time.perf_counter()
    state = AssemblyState(d)
    index = UnfilledTargetIndex(state)
    trace = [(0, state.C, 0.0)]
    evaluations = 0
    stop = "max_steps"

    while state.L < max_steps:
        index.refresh()
        best_key, best_moves, old_dist = None, [], {}
        for mv in legal_moves(state.ens):
            evaluations += 1
            dC = state.delta_C(mv.cube, mv.new_position)
            if state.correct[mv.cube]:
                dD = 0.0
            else:
                t = int(state.types[mv.cube])
                if mv.cube not in old_dist:
                    old_dist[mv.cube] = index.distance(t, state.position(mv.cube))
                dD = index.distance(t, mv.new_position) - old_dist[mv.cube]
            key = (dC, -dD)
            if best_key is None or key > best_key:
                best_key, best_moves = key, [mv]
            elif key == best_key:
                best_moves.append(mv)

        if best_key is None or best_key <= (0, 0.0):
            stop = "local_optimum" if best_key is not None else "no_legal_move"
            break
        choice = best_moves[int(rng.integers(len(best_moves)))]
        state.apply(choice.cube, choice.command)
        trace.append((state.L, state.C, round(time.perf_counter() - t0, 4)))
        if time_limit is not None and time.perf_counter() - t0 > time_limit:
            stop = "time_limit"
            break

    if state_hook is not None:
        state_hook(state)
    return finalize("greedy", state, evaluator, seed=seed, params=params, stop_reason=stop,
                    t_start=t0, candidate_evaluations=evaluations, trace=trace)

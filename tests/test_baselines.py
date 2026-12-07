"""Phase 4: incremental state, post-processing and the two baselines."""

import numpy as np
import pytest

from src.algorithms.greedy import run_greedy
from src.algorithms.random_walk import run_random_walk
from src.core.moves import legal_moves
from src.core.official import OfficialEvaluator
from src.core.state import AppliedMove, AssemblyState
from src.evaluation.metrics import count_correct
from src.optimization.postprocess import best_prefix, remove_reversals


@pytest.fixture(scope="module")
def iss():
    return OfficialEvaluator("ISS")


def test_incremental_C_matches_official_count(iss):
    d = iss.data
    s = AssemblyState(d)
    rng = np.random.default_rng(3)
    for _ in range(150):
        moves = legal_moves(s.ens)
        mv = moves[int(rng.integers(len(moves)))]
        s.apply(mv.cube, mv.command)
        assert s.C == count_correct(s.ens.cube_position, d.initial_types, d.target_positions, d.target_types)


def test_illegal_command_is_not_recorded(iss):
    s = AssemblyState(iss.data)
    # A cube that cannot detach: every command is illegal.
    from src.core.moves import can_detach
    blocked = next(i for i in range(iss.data.num_cubes) if not can_detach(s.ens, i))
    assert s.apply(blocked, 0) is None and s.L == 0


def _m(cube, a, b):
    return AppliedMove(cube, 0, a, b)


def test_remove_reversals_handles_nested_pairs():
    A, B, C, D, E = (0, 0, 0), (1, 0, 0), (5, 5, 5), (6, 5, 5), (9, 9, 9)
    keep = _m(3, A, E)
    seq = [keep, _m(1, A, B), _m(2, C, D), _m(2, D, C), _m(1, B, A)]
    assert remove_reversals(seq) == [keep]
    # Same cells but a different cube: not a reversal.
    assert len(remove_reversals([_m(1, A, B), _m(2, B, A)])) == 2


def test_best_prefix_prefers_shortest_maximum():
    moves = [_m(0, (0, 0, 0), (1, 0, 0))] * 4
    # C after 0..4 moves; with w = 10: Phi = 0, 9, 18, 17, 16 -> cut after 2 moves.
    prefix, c = best_prefix(moves, [0, 1, 2, 2, 2], w=10)
    assert len(prefix) == 2 and c == 2


def test_random_walk_is_reproducible_and_valid(iss):
    a = run_random_walk(iss, seed=5, max_steps=300)
    b = run_random_walk(iss, seed=5, max_steps=300)
    assert a.chromosome == b.chromosome  # same seed -> same solution
    assert a.official_fitness <= 0.0  # best prefix never worse than doing nothing


def test_greedy_never_loses_a_cube_and_is_reproducible(iss):
    a = run_greedy(iss, seed=2, max_steps=40)
    b = run_greedy(iss, seed=2, max_steps=40)
    assert a.chromosome == b.chromosome
    cs = [c for _, c, _ in a.trace]
    assert all(y >= x for x, y in zip(cs, cs[1:]))  # dC >= 0 for every chosen move
    assert a.correct >= 22  # never worse than the start (C0 = 22)

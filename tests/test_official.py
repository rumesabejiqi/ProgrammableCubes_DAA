"""Phase 1 tests: our adapter reproduces the official evaluator's behaviour."""

import numpy as np
import pytest

from src.core.chromosome import decode, encode, num_commands
from src.core.official import OfficialEvaluator, load_problem_data
from src.evaluation.metrics import count_correct


@pytest.fixture(scope="module")
def iss():
    return OfficialEvaluator("ISS")


@pytest.mark.parametrize("name, n, k, lmax, c0", [("ISS", 148, 3, 6000, 22), ("JWST", 643, 6, 30000, 143), ("Enterprise", 1472, 10, 100000, 336)])
def test_data_shapes_and_offset(name, n, k, lmax, c0):
    d = load_problem_data(name)
    assert d.initial_positions.shape == d.target_positions.shape == (n, 3)
    assert d.num_cubes == n and d.num_cube_types == k and d.max_cmds == lmax
    # Same multiset of types at start and target, so every cube can in principle be placed.
    assert np.array_equal(np.bincount(d.initial_types), np.bincount(d.target_types))
    # The JSON fitness_offset equals F0 = 0.9*C0/N + 0.1 (our reading of the fitness is right).
    assert count_correct(d.initial_positions, d.initial_types, d.target_positions, d.target_types) == c0
    assert 0.9 * c0 / n + 0.1 == pytest.approx(d.fitness_offset, abs=1e-12)


def test_empty_chromosome_scores_zero(iss):
    assert iss.evaluate(np.array([-1])) == pytest.approx(0.0, abs=1e-12)


def test_encode_decode_roundtrip():
    moves = [(3, 0), (10, 5), (0, 2)]
    x = encode(moves)
    assert x.tolist() == [3, 0, 10, 5, 0, 2, -1]
    assert decode(x) == moves and num_commands(x) == 3


def test_illegal_moves_still_cost(iss):
    """An illegal command changes nothing but still increases L(x), so fitness gets worse."""
    # Fresh simulator per probe: a legal probe would otherwise change the state for the next one.
    illegal = next(
        (c, m) for c in range(iss.data.num_cubes) for m in range(6) if iss.new_ensemble().apply_single_update_step(c, m) == 0
    )
    f = iss.evaluate(encode([illegal]))
    expected = -(0.1 * (-1 / iss.data.max_cmds)) / (1 - iss.data.fitness_offset)
    assert f == pytest.approx(expected, rel=1e-9)
    assert f > 0  # worse than doing nothing


def test_validation_rejects_bad_input(iss):
    with pytest.raises(ValueError):
        iss.evaluate([0, 1, -1])  # plain list
    with pytest.raises(ValueError):
        iss.evaluate(np.array([0, 1]))  # no end marker
    with pytest.raises(ValueError):
        iss.evaluate(np.array([148, 0, -1]))  # cube index out of range
    with pytest.raises(ValueError):
        iss.evaluate(np.array([0, 6, -1]))  # move out of range

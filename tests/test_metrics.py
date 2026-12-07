"""Phase 2: the analysis metrics on tiny, hand-checkable problems."""

import numpy as np
import pytest

from src.core.official import ProblemData, load_problem_data
from src.evaluation.metrics import best_possible_fitness, l1_assignment_lower_bound, target_mask


def toy(initial, init_types, target, target_types, offset=0.1):
    return ProblemData(
        name="toy", num_cubes=len(initial), num_cube_types=int(max(init_types)) + 1, max_cmds=100,
        fitness_offset=offset, colours=("red", "blue"),
        initial_positions=np.array(initial), initial_types=np.array(init_types),
        target_positions=np.array(target), target_types=np.array(target_types),
    )


def test_lower_bound_zero_when_already_assembled():
    d = toy([[0, 0, 0], [1, 0, 0]], [0, 1], [[0, 0, 0], [1, 0, 0]], [0, 1])
    assert l1_assignment_lower_bound(d)["min_commands"] == 0


def test_lower_bound_counts_a_diagonal_as_one_command():
    # One cube must go from (0,1,0) to (1,0,0): L1 = 2, one pivot could do it.
    d = toy([[0, 0, 0], [0, 1, 0]], [0, 0], [[0, 0, 0], [1, 0, 0]], [0, 0])
    lb = l1_assignment_lower_bound(d)
    assert lb["min_total_L1"] == 2 and lb["min_commands"] == 1


def test_lower_bound_respects_types():
    # Same cells, but the two types are swapped: each cube must travel 1 -> total L1 2.
    d = toy([[0, 0, 0], [1, 0, 0]], [0, 1], [[0, 0, 0], [1, 0, 0]], [1, 0])
    assert l1_assignment_lower_bound(d)["min_total_L1"] == 2
    assert target_mask(d.initial_positions, d.initial_types, d.target_positions, d.target_types).sum() == 0


def test_best_possible_fitness_matches_formula_limits():
    d = load_problem_data("ISS")
    assert best_possible_fitness(d, 0) == pytest.approx(-1.0)  # perfect and free: theoretical -1
    assert best_possible_fitness(d, 0, n_correct=22) == pytest.approx(0.0, abs=1e-12)  # do nothing

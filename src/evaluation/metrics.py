"""Problem metrics that are not part of the official score but help us analyse it."""

from __future__ import annotations

import math

import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import cdist

from src.core.official import ProblemData


def target_mask(positions: np.ndarray, types: np.ndarray, target_pos: np.ndarray, target_types: np.ndarray) -> np.ndarray:
    """Boolean per target cell: is it occupied by a cube of the required type? (official rule)"""
    occupied = {(tuple(p), int(t)) for p, t in zip(positions.tolist(), types.tolist())}
    return np.array([(tuple(p), int(t)) in occupied for p, t in zip(target_pos.tolist(), target_types.tolist())])


def count_correct(positions, types, target_pos, target_types) -> int:
    """C(x) in the official fitness."""
    return int(target_mask(positions, types, target_pos, target_types).sum())


def l1_assignment_lower_bound(data: ProblemData) -> dict:
    """Lower bound on the number of commands needed to place *every* cube correctly.

    Argument (proof sketch, ours, not from ESA):
      * One command moves one cube by (±1 along one axis) [traversal, L1 = 1]
        or (±1, ±1 along two axes) [pivot, L1 = 2]. So one command lowers the
        total L1 distance to the final positions by at most 2.
      * In a perfect assembly the cubes of type t end on the target cells of type t
        (a bijection). The total L1 distance they must travel is at least the
        minimum-cost bijection, found exactly by the Hungarian algorithm.
      => commands >= ceil(min_assignment_L1 / 2).
    """
    per_type = {}
    total = 0
    for t in range(data.num_cube_types):
        src = data.initial_positions[data.initial_types == t]
        dst = data.target_positions[data.target_types == t]
        cost = cdist(src, dst, metric="cityblock")
        rows, cols = linear_sum_assignment(cost)
        c = int(cost[rows, cols].sum())
        per_type[t] = c
        total += c
    return {"min_total_L1": total, "per_type_L1": per_type, "min_commands": math.ceil(total / 2)}


def cube_weight(data: ProblemData) -> float:
    """w = 9 * L_max / N: how many commands one correctly placed cube is worth."""
    return 9 * data.max_cmds / data.num_cubes


def phi(data: ProblemData, n_correct: int, n_commands: int) -> float:
    """Equivalent objective Phi = w*C - L (maximise). Official f is a decreasing affine map of Phi:

        F = 0.9*C/N + 0.1*(1 - L/L_max) = (0.1/L_max) * Phi + 0.1
        f = -(F - F0) / (1 - F0)
    """
    return cube_weight(data) * n_correct - n_commands


def best_possible_fitness(data: ProblemData, n_commands: int, n_correct: int | None = None) -> float:
    """Official fitness formula for given C(x) and L(x) (default: all cubes correct)."""
    c = data.num_cubes if n_correct is None else n_correct
    F = 0.9 * c / data.num_cubes + 0.1 * (1 - n_commands / data.max_cmds)
    return -(F - data.fitness_offset) / (1 - data.fitness_offset)


def sealed_target_cells(data: ProblemData, positions: np.ndarray) -> int:
    """Empty target cells whose six face neighbours are all occupied.

    No move can enter such a cell while its neighbours stay (verified for all 48 ESA
    patterns in tests/test_maple.py), so it is lost unless a neighbour moves away.
    """
    occupied = {tuple(p) for p in np.asarray(positions).tolist()}
    faces = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
    sealed = 0
    for x, y, z in np.asarray(data.target_positions).tolist():
        if (x, y, z) not in occupied and all((x + a, y + b, z + c) in occupied for a, b, c in faces):
            sealed += 1
    return sealed

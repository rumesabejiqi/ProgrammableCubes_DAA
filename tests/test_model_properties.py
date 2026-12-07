"""Phase 3: properties of the formal model, checked against the official simulator.

These are the properties our algorithms will rely on, so each one is tested:
  P1  a legal move keeps the state valid (no overlap, still connected)
  P2  every legal move can be undone by the opposite command (m XOR 1)
  P3  a move changes one cube's position by L1 distance 1 (traversal) or 2 (pivot)
  P4  the official connectivity check == "removing the cube leaves the face-graph connected"
  P5  the official fitness is a decreasing affine function of Phi = w*C - L
"""

import random
from collections import deque

import numpy as np
import pytest

from src.core.moves import can_detach, legal_moves, probe
from src.core.official import OfficialEvaluator, load_problem_data
from src.evaluation.metrics import best_possible_fitness, phi

FACE_DIRS = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]


def is_connected(cells) -> bool:
    cells = set(cells)
    if not cells:
        return True
    start = next(iter(cells))
    seen, queue = {start}, deque([start])
    while queue:
        x = queue.popleft()
        for d in FACE_DIRS:
            y = (x[0] + d[0], x[1] + d[1], x[2] + d[2])
            if y in cells and y not in seen:
                seen.add(y)
                queue.append(y)
    return len(seen) == len(cells)


@pytest.fixture(scope="module")
def iss():
    return OfficialEvaluator("ISS")


def test_random_legal_walk_keeps_invariants_and_is_reversible(iss):
    e = iss.new_ensemble()
    rng = random.Random(7)
    for _ in range(200):
        mv = rng.choice(legal_moves(e))
        old = tuple(int(v) for v in e.cube_position[mv.cube])
        assert e.apply_single_update_step(mv.cube, mv.command) == 1
        cells = [tuple(p) for p in e.cube_position.tolist()]
        assert len(set(cells)) == len(cells)  # P1: no two cubes share a cell
        assert is_connected(cells)  # P1: still one connected ensemble
        step = np.abs(np.array(mv.new_position) - np.array(old)).sum()
        assert step == (1 if mv.kind == "traversal" else 2)  # P3
        back = probe(e, mv.cube, mv.command ^ 1)  # P2
        assert back is not None and back.new_position == old


def test_official_detach_equals_graph_connectivity(iss):
    """P4 on the real ISS start: can_detach(i) <=> face-graph without cube i is connected."""
    e = iss.new_ensemble()
    cells = [tuple(p) for p in e.cube_position.tolist()]
    for i in range(len(cells)):
        expected = is_connected(cells[:i] + cells[i + 1 :])
        assert can_detach(e, i) == expected, f"cube {i}"


@pytest.mark.parametrize("name", ["ISS", "JWST", "Enterprise"])
def test_fitness_is_decreasing_affine_in_phi(name):
    """P5: f = a*Phi + b with a < 0, so maximising Phi == minimising f."""
    d = load_problem_data(name)
    rng = np.random.default_rng(0)
    samples = [(int(rng.integers(0, d.num_cubes + 1)), int(rng.integers(0, d.max_cmds + 1))) for _ in range(50)]
    a = -(0.1 / d.max_cmds) / (1 - d.fitness_offset)
    b = -(0.1 - d.fitness_offset) / (1 - d.fitness_offset)
    for c, L in samples:
        assert best_possible_fitness(d, L, n_correct=c) == pytest.approx(a * phi(d, c, L) + b, abs=1e-12)

"""Phase 2: the move rules, checked on tiny hand-built ensembles and on real data.

Each hand-built case was worked out on paper from CubeMoveset.py first, then
confirmed against the official simulator. Commands: 0/1 = ccw/cw around z,
2/3 = around x, 4/5 = around y.
"""

import numpy as np
import pytest

from src.core.moves import can_detach, legal_moves, probe
from src.core.official import OfficialEvaluator, official_module

ProgrammableCubes = official_module().ProgrammableCubes


def ensemble(*cells):
    return ProgrammableCubes(np.array(cells))


def test_traversal_slides_onto_next_cube():
    # A(0,0,0) B(1,0,0) with M on top of A. Clockwise around z: M slides over to sit on B.
    e = ensemble((0, 0, 0), (1, 0, 0), (0, 1, 0))
    r = probe(e, 2, 1)
    assert r.new_position == (1, 1, 0) and r.kind == "traversal"


def test_pivot_rolls_around_an_edge():
    # Same ensemble. Counter-clockwise around z: M rolls over A's edge to A's left side.
    e = ensemble((0, 0, 0), (1, 0, 0), (0, 1, 0))
    r = probe(e, 2, 0)
    assert r.new_position == (-1, 0, 0) and r.kind == "pivot"


def test_connectivity_rule_blocks_bridge_cube():
    # Middle of a line holds the two ends together: it may not move at all.
    e = ensemble((0, 0, 0), (1, 0, 0), (2, 0, 0))
    assert not can_detach(e, 1)
    assert all(probe(e, 1, cmd) is None for cmd in range(6))
    # An end cube has one neighbour, so the official rule always lets it try.
    assert can_detach(e, 0)


def test_collision_rule_blocks_cube_in_corridor():
    # M sits between a floor and a ceiling: every rotation in the x-y and y-z planes
    # would sweep through a cube, so only the x-z plane moves (4, 5) remain.
    e = ensemble(
        (-1, 0, 0), (0, 0, 0), (1, 0, 0),  # floor
        (-1, 2, 0), (0, 2, 0), (1, 2, 0),  # ceiling
        (-1, 1, 0),  # wall linking floor and ceiling
        (0, 1, 0),  # M
    )
    assert can_detach(e, 7)
    assert [cmd for cmd in range(6) if probe(e, 7, cmd)] == [4, 5]


def test_probe_does_not_change_the_ensemble():
    e = ensemble((0, 0, 0), (1, 0, 0), (0, 1, 0))
    before = e.cube_position.copy()
    for cmd in range(6):
        probe(e, 2, cmd)
    assert np.array_equal(before, e.cube_position)


def test_probe_agrees_with_official_simulator_on_iss():
    """300 random commands on the real ISS ensemble: probe must predict every outcome."""
    ev = OfficialEvaluator("ISS")
    e = ev.new_ensemble()
    rng = np.random.default_rng(1)
    for _ in range(300):
        c, m = int(rng.integers(ev.data.num_cubes)), int(rng.integers(6))
        predicted = probe(e, c, m)
        applied = e.apply_single_update_step(c, m)
        assert applied == (predicted is not None)
        if predicted is not None:
            assert tuple(e.cube_position[c]) == predicted.new_position


def test_legal_moves_lists_only_legal_moves():
    e = ensemble((0, 0, 0), (1, 0, 0), (2, 0, 0))
    moves = legal_moves(e)
    assert {m.cube for m in moves} <= {0, 2}  # middle cube is a bridge
    assert moves, "end cubes of a line can always roll somewhere"

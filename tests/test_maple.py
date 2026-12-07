"""Phase 6: MAPLE and its new building blocks."""

import numpy as np
import pytest

from src.algorithms.maple import MapleParams, run_maple
from src.core.chromosome import decode
from src.core.moves import legal_moves
from src.core.official import OfficialEvaluator
from src.core.state import AssemblyState
from src.optimization.postprocess import merge_same_cube_runs


@pytest.fixture(scope="module")
def iss():
    return OfficialEvaluator("ISS")


@pytest.fixture(scope="module")
def maple_iss(iss):
    return run_maple(iss, seed=0, max_steps=200)


def test_undo_last_restores_state(iss):
    s = AssemblyState(iss.data)
    before_pos, before_C = s.ens.cube_position.copy(), s.C
    rng = np.random.default_rng(4)
    for _ in range(25):
        moves = legal_moves(s.ens)
        mv = moves[int(rng.integers(len(moves)))]
        s.apply(mv.cube, mv.command)
    for _ in range(25):
        s.undo_last()
    assert np.array_equal(s.ens.cube_position, before_pos) and s.C == before_C and s.L == 0


def test_merge_shortens_a_detour_and_keeps_the_end_state(iss):
    """Walk one cube 8 random legal steps; merging must reach the same final state in <= 8 steps."""
    s = AssemblyState(iss.data)
    rng = np.random.default_rng(9)
    cube = next(m.cube for m in legal_moves(s.ens))
    for _ in range(8):
        options = [m for m in legal_moves(s.ens, [cube])]
        m = options[int(rng.integers(len(options)))]
        s.apply(m.cube, m.command)
    merged = merge_same_cube_runs(iss.data, s.history)
    assert len(merged) <= len(s.history)
    replay = AssemblyState(iss.data)
    for m in merged:
        assert replay.apply(m.cube, m.command) is not None
    assert np.array_equal(replay.ens.cube_position, s.ens.cube_position)


def test_maple_is_valid_and_reproducible(iss, maple_iss):
    again = run_maple(iss, seed=0, max_steps=200)
    assert again.chromosome == maple_iss.chromosome
    # finalize already compared ESA's score with ours; check the chromosome contract too
    x = np.array(maple_iss.chromosome)
    iss.validate(x)
    assert len(decode(x)) == maple_iss.commands <= 200


def test_maple_never_loses_a_correct_cube(maple_iss):
    cs = [c for _, c, _ in maple_iss.trace]
    assert all(b >= a for a, b in zip(cs, cs[1:]))


def test_maple_beats_the_greedy_level_quickly(maple_iss):
    # Greedy reached at most 66 correct cubes on ISS (Phase 4). 200 commands of MAPLE should exceed it.
    assert maple_iss.correct > 66


def test_entering_a_cell_needs_another_free_face(iss):
    """Basis of the anti-sealing rule: for every one of ESA's 48 move patterns, some cell that
    must be EMPTY is a face neighbour of the destination (other than the cube's start).
    So a cell whose 6 face neighbours are all occupied cannot be entered by any move."""
    ms = iss.new_ensemble().moveset
    for axis in range(3):
        window = [tuple(int(v) for v in d) for d in ms.diffs_to_surrounding[axis]]
        for k in range(ms.number_moves):
            dest = tuple(int(v) for v in ms.displacements[axis * ms.number_moves + k])
            empties = [window[e] for e in ms.move_patterns_empty[k]]
            face_nbrs_of_dest = [c for c in empties if c != dest and sum(abs(a - b) for a, b in zip(c, dest)) == 1]
            assert face_nbrs_of_dest, f"axis {axis} pattern {k}"


def test_deterministic_mode_ignores_seed(iss):
    p = dict(rcl_size=1, max_steps=60, use_lookahead=False, use_relay=False, use_peel=False)
    a = run_maple(iss, seed=1, params=MapleParams(**p))
    b = run_maple(iss, seed=2, params=MapleParams(**p))
    assert a.chromosome == b.chromosome


# ----- Phase 7 -------------------------------------------------------------------------------
@pytest.mark.parametrize("phase7", [False, True])
def test_caching_does_not_change_the_result(iss, phase7):
    """Caches only skip recomputation: same seed -> identical chromosome with and without them."""
    extra = {} if phase7 else dict(anti_seal=False, use_relay=False, use_peel=False)
    on = run_maple(iss, seed=3, max_steps=250, use_cache=True, **extra)
    off = run_maple(iss, seed=3, max_steps=250, use_cache=False, **extra)
    assert on.chromosome == off.chromosome
    assert on.candidate_evaluations < off.candidate_evaluations


def test_anti_seal_check():
    """_would_seal: filling the goal closes the last open face of an empty target cell."""
    from types import SimpleNamespace

    from src.algorithms.maple import MapleConstruction

    con = MapleConstruction.__new__(MapleConstruction)
    hole = (0, 0, 0)
    con.state = SimpleNamespace(target_type={hole: 0})
    faces = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
    con.occupied = set(faces[1:])
    assert con._would_seal((1, 0, 0), vacated=(9, 9, 9))  # last free face gets filled
    assert not con._would_seal((1, 0, 0), vacated=faces[1])  # the moving cube frees another face
    con.occupied = set(faces[2:])
    assert not con._would_seal((1, 0, 0), vacated=(9, 9, 9))  # still one face open


# ----- Phase 11 ------------------------------------------------------------------------------
def test_target_depth_of_a_solid_block():
    """3x3x3 block: the centre is 2 face steps from outside, every other cell is on the surface."""
    from src.algorithms.maple import target_depth

    block = {(x, y, z): 0 for x in range(3) for y in range(3) for z in range(3)}
    depth = target_depth(block)
    assert depth[(1, 1, 1)] == 2
    assert sum(v == 1 for v in depth.values()) == 26 and len(depth) == 27


def test_depth_weight_zero_is_the_phase7_algorithm(iss):
    a = run_maple(iss, seed=5, max_steps=150)
    b = run_maple(iss, seed=5, max_steps=150, depth_weight=0.0)
    assert a.chromosome == b.chromosome


def test_depth_weighted_run_is_valid_for_esa(iss):
    r = run_maple(iss, seed=2, max_steps=150, depth_weight=3.0)
    s = AssemblyState(iss.data)
    for cube, cmd in decode(r.chromosome):
        assert s.apply(cube, cmd) is not None  # every command legal in ESA's simulator
    assert iss.evaluate(np.asarray(r.chromosome)) == pytest.approx(r.official_fitness)


def test_caching_stays_exact_with_depth_weight(iss):
    """The depth bonus depends only on the static target shape, so cached PLACE results stay exact."""
    on = run_maple(iss, seed=3, max_steps=250, use_cache=True, depth_weight=3.0)
    off = run_maple(iss, seed=3, max_steps=250, use_cache=False, depth_weight=3.0)
    assert on.chromosome == off.chromosome

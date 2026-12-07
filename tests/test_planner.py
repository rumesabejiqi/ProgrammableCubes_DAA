"""Phase 5: the O(N) detachability check and the single-cube planner agree with ESA's simulator."""

import numpy as np
import pytest

from src.core.graph import articulation_points, detachable_mask, face_adjacency
from src.core.moves import can_detach, legal_moves
from src.core.official import OfficialEvaluator
from src.core.path_planner import planner_for
from src.core.state import AssemblyState


@pytest.fixture(scope="module")
def iss():
    return OfficialEvaluator("ISS")


def test_articulation_points_on_small_graphs():
    line = np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0]])
    assert articulation_points(face_adjacency(line)).tolist() == [False, True, False]
    square = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]])
    assert not articulation_points(face_adjacency(square)).any()
    star = np.array([[0, 0, 0], [1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, 0, 1]])
    assert articulation_points(face_adjacency(star)).tolist() == [True, False, False, False, False]


@pytest.mark.parametrize("name", ["ISS", "JWST"])
def test_tarjan_matches_official_detachability_at_start(name):
    ev = OfficialEvaluator(name)
    e = ev.new_ensemble()
    official = np.array([can_detach(e, i) for i in range(ev.data.num_cubes)])
    assert np.array_equal(detachable_mask(e.cube_position), official)


def test_tarjan_matches_official_along_a_random_walk(iss):
    e = iss.new_ensemble()
    rng = np.random.default_rng(11)
    for step in range(120):
        moves = legal_moves(e)
        mv = moves[int(rng.integers(len(moves)))]
        e.apply_single_update_step(mv.cube, mv.command)
        if step % 20 == 0:
            official = np.array([can_detach(e, i) for i in range(iss.data.num_cubes)])
            assert np.array_equal(detachable_mask(e.cube_position), official)


def test_planner_successors_equal_official_legal_moves(iss):
    s = AssemblyState(iss.data)
    official = {}
    for mv in legal_moves(s.ens):
        official.setdefault(mv.cube, set()).add((mv.command, mv.new_position))
    for cube, expected in official.items():
        planner = planner_for(s, cube)
        assert set(planner.successors(s.position(cube))) == expected, f"cube {cube}"


def test_planned_paths_execute_in_the_official_simulator(iss):
    """Lemma 2: a path planned for one detachable cube is accepted step by step by ESA's code."""
    base = AssemblyState(iss.data)
    det = detachable_mask(base.ens.cube_position)
    candidates = [i for i in range(iss.data.num_cubes) if det[i] and not base.correct[i]]
    executed = 0
    for cube in candidates[:15]:
        planner = planner_for(base, cube)
        t = base.types[cube]
        goal = lambda c, t=t: base.target_type.get(c) == t and c not in planner.occ  # noqa: E731
        path = planner.shortest_path(base.position(cube), goal)
        if not path:
            continue
        s = AssemblyState(iss.data)  # fresh copy of the start
        for cmd, cell in path:
            mv = s.apply(cube, cmd)
            assert mv is not None and mv.dest == cell
        assert s.correct[cube]
        executed += 1
    assert executed >= 5  # the start state offers plenty of such paths


# ----- Phase 7: bitmask rules and the successor cache ------------------------------------------
def test_bitmask_rules_match_esa_pattern_check(iss):
    """MoveRules.first_match returns the same pattern as ESA's check_if_move_is_valid."""
    from src.core.official import official_module
    from src.core.path_planner import rules_for

    off = official_module()
    ms = iss.new_ensemble().moveset
    rules = rules_for(ms)
    rng = np.random.default_rng(7)
    matches = 0
    for density in (0.2, 0.4, 0.6, 0.8):
        for _ in range(5000):
            occ = rng.random(24) < density
            bits = sum(1 << b for b in range(24) if occ[b])
            for direction in (0, 1):
                ok, k = off.check_if_move_is_valid(
                    direction, occ, ms.move_pattern_mapping, ms.move_patterns_occupied, ms.move_patterns_empty
                )
                mine = rules.first_match(direction, bits)
                assert mine == (k if ok else None)
                matches += mine is not None
    assert matches > 1000  # the test really exercises legal moves


def test_successor_cache_matches_fresh_computation_along_a_walk(iss):
    """After local invalidation, cached successors equal a fresh computation for every cube."""
    from src.core.path_planner import SingleCubePlanner, SuccessorCache, rules_for

    s = AssemblyState(iss.data)
    ms = s.ens.moveset
    occupied = {tuple(p) for p in s.ens.cube_position.tolist()}
    cache = SuccessorCache(rules_for(ms), occupied)
    rng = np.random.default_rng(3)
    for step in range(40):
        for cube in range(0, iss.data.num_cubes, 9):
            pos = s.position(cube)
            cached = SingleCubePlanner(ms, cache=cache, exclude=pos)
            fresh = planner_for(s, cube)
            for cell in fresh.reachable(pos, max_expansions=60):  # near and far cells
                assert cached.successors(cell) == fresh.successors(cell), (step, cube, cell)
        moves = legal_moves(s.ens)
        mv = moves[int(rng.integers(len(moves)))]
        src = s.position(mv.cube)
        s.apply(mv.cube, mv.command)
        occupied.discard(src)
        occupied.add(s.position(mv.cube))
        cache.invalidate_around([src, s.position(mv.cube)])
    assert cache.hits > 0

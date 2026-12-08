"""Phase 12: entry-pair lemma, two-stage construction and endgame transactions."""

import numpy as np
import pytest

from src.algorithms.maple import MapleParams
from src.algorithms.phase12 import (
    INSIDE_OUT, PERPENDICULAR_PAIRS, Endgame, Phase12Params, has_entry_pair, pattern_violations, run_phase12,
)
from src.core.chromosome import decode
from src.core.official import OfficialEvaluator
from src.core.path_planner import rules_for
from src.core.state import AssemblyState


@pytest.fixture(scope="module")
def iss():
    return OfficialEvaluator("ISS")


@pytest.fixture(scope="module")
def p12_iss(iss):
    return run_phase12(iss, seed=0)


def test_twelve_perpendicular_pairs():
    assert len(PERPENDICULAR_PAIRS) == 12


@pytest.mark.parametrize("problem", ["ISS", "JWST", "Enterprise"])
def test_entry_pair_lemma_holds_for_every_esa_pattern(problem):
    """Proof by exhaustion over ESA's 48 move patterns (3 axes x 2 directions x 8)."""
    ms = AssemblyState(OfficialEvaluator(problem).data).ens.moveset
    assert pattern_violations(ms) == []


def test_entry_pair_lemma_on_random_occupancies(iss):
    """Necessity checked directly with ESA's patterns: whenever some cube can move into h,
    h has an entry pair whose cells are free or hold that cube."""
    rules = rules_for(AssemblyState(iss.data).ens.moveset)
    rng = np.random.default_rng(12)
    h = (0, 0, 0)
    near = [(x, y, z) for x in range(-2, 3) for y in range(-2, 3) for z in range(-2, 3) if (x, y, z) != h]
    entered = 0
    for _ in range(3000):
        occ = {c for c in near if rng.random() < 0.45}
        for q in [c for c in occ if max(map(abs, c)) <= 1]:
            if any(dest == h for _, dest in rules.successors(q, occ - {q})):
                entered += 1
                assert has_entry_pair(h, lambda c, q=q, occ=occ: c in occ and c != q)
    assert entered > 100  # the check was really exercised


def test_has_entry_pair_examples():
    blocked = set()
    assert has_entry_pair((0, 0, 0), blocked.__contains__)
    # only one free face: dead
    faces = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
    assert not has_entry_pair((0, 0, 0), set(faces[1:]).__contains__)
    # two perpendicular free faces but their diagonal blocked, all others blocked: dead
    b = set(faces) - {(1, 0, 0), (0, 1, 0)} | {(1, 1, 0)}
    assert not has_entry_pair((0, 0, 0), b.__contains__)
    assert has_entry_pair((0, 0, 0), (b - {(1, 1, 0)}).__contains__)


def test_phase12_run_is_valid_for_esa(iss, p12_iss):
    s = AssemblyState(iss.data)
    for cube, cmd in decode(p12_iss.chromosome):
        assert s.apply(cube, cmd) is not None
    assert iss.evaluate(np.asarray(p12_iss.chromosome)) == pytest.approx(p12_iss.official_fitness)


def test_each_stage_raises_phi(iss, p12_iss):
    """Stage 2 and the endgame only add correct cubes, and Phi = w*C - L never falls in the endgame."""
    st = p12_iss.params["stats"]["stages"]
    w = AssemblyState(iss.data).w
    assert all(b["C"] >= a["C"] for a, b in zip(st, st[1:]))
    if len(st) == 3:
        assert w * st[2]["C"] - st[2]["L"] >= w * st[1]["C"] - st[1]["L"]


def test_two_stage_off_and_endgame_off_is_stage_one(iss):
    r = run_phase12(iss, seed=1, two_stage=False, endgame=False, max_steps=200)
    assert len(r.params["stats"]["stages"]) == 1


def test_failed_transaction_restores_the_state_exactly(iss):
    """A rejected transaction is undone with the opposite commands (P2): same positions, same C, same L."""
    s = AssemblyState(iss.data)
    end = Endgame(s, Phase12Params(endgame_expansions=3000), iss.data.max_cmds)
    end.place_pass()
    pos, C, L = s.ens.cube_position.copy(), s.C, s.L
    holes = [c for c in s.target_type if c not in end.occupied()]
    for g in holes[:5]:
        if end.excavate(g):
            pos, C, L = s.ens.cube_position.copy(), s.C, s.L  # accepted: new reference point
        else:
            assert np.array_equal(s.ens.cube_position, pos) and s.C == C and s.L == L


def test_phase11_setting_is_the_base():
    assert INSIDE_OUT == {"depth_weight": 10.0, "goal_slack": 3}
    p = MapleParams(**INSIDE_OUT)
    assert p.depth_weight == 10.0 and p.goal_slack == 3


def test_without_the_entry_rule_the_construction_is_phase11(iss):
    """Control: entry_rule=False, endgame=False gives byte-for-byte Phase 11's MAPLE."""
    from src.algorithms.maple import run_maple

    a = run_maple(iss, seed=7, max_steps=250, **INSIDE_OUT)
    b = run_phase12(iss, seed=7, max_steps=250, entry_rule=False, endgame=False)
    assert a.chromosome == b.chromosome


def test_construction_alone_is_scored(p12_iss):
    c = p12_iss.params["stats"]["construction"]
    assert c["correct"] <= p12_iss.correct and c["official_fitness"] >= p12_iss.official_fitness


def test_dig_completes_a_buried_swap(iss):
    """ISS seed 9: the construction stops at 146/148 with two wrong cubes buried on each other's target cells.
    EVICT with lifting (dig) frees them; the result is complete, and Phi = w*C - L went up."""
    r = run_phase12(iss, seed=9)
    st = r.params["stats"]
    assert st["construction"]["correct"] == 146
    assert r.correct == 148 and st["endgame"]["accepted"]["evict"] >= 1
    w = AssemblyState(iss.data).w
    c = st["construction"]
    assert w * r.correct - r.commands > w * c["correct"] - c["commands"]


def test_lift_sets_include_two_face_neighbours(iss):
    s = AssemblyState(iss.data)
    end = Endgame(s, Phase12Params(lift_sets=1000), iss.data.max_cmds)
    cell = s.position(0)
    first = {i for i in range(len(s.types)) if sum(abs(a - b) for a, b in zip(s.position(i), cell)) == 1}
    sets = end.lift_sets(cell, keep=set(), empty=True)
    assert sets[0] == [] and all(len(x) <= 2 for x in sets)
    pairs = {frozenset(x) for x in sets if len(x) == 2 and set(x) <= first}
    assert len(pairs) == len(first) * (len(first) - 1) // 2


def test_migrate_keeps_or_restores_the_state(iss):
    """MIGRATE is one transaction: accepted only with a gain, otherwise undone exactly."""
    s = AssemblyState(iss.data)
    end = Endgame(s, Phase12Params(endgame_expansions=3000), iss.data.max_cmds)
    end.place_pass()
    for g in [c for c in s.target_type if c not in end.occupied()][:5]:
        pos, C, L = s.ens.cube_position.copy(), s.C, s.L
        if end.migrate(g):
            assert s.C > C and s.L - L < s.w * (s.C - C)
        else:
            assert np.array_equal(s.ens.cube_position, pos) and s.C == C and s.L == L

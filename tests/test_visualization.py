"""Phase 9: replays used by the visualisations agree with ESA's evaluator."""

import json
import re

import numpy as np
import pytest

from src.algorithms.maple import run_maple
from src.core.moves import legal_moves
from src.core.official import OfficialEvaluator
from src.core.state import AssemblyState
from src.evaluation.metrics import count_correct
from src.visualization.replay import SUBMISSIONS, load_best_replay, replay_solution, target_status
from src.visualization.viewer import save_viewer, viewer_data


@pytest.fixture(scope="module")
def iss():
    return OfficialEvaluator("ISS")


@pytest.fixture(scope="module")
def replay(iss):
    result = run_maple(iss, seed=0, max_steps=40)
    return replay_solution(iss, np.asarray(result.chromosome))


def test_replay_matches_esa(iss, replay):
    # replay_solution itself raises if positions or fitness differ from ESA; check the rest here.
    assert len(replay.correct) == replay.num_commands + 1
    assert replay.correct[0] == 22  # ISS starts with C0 = 22
    assert np.array_equal(replay.positions_at(replay.num_commands), replay.final)
    assert np.array_equal(replay.positions_at(0), replay.initial)
    assert replay.fitness_at(0) == pytest.approx(0.0, abs=1e-12)
    assert replay.fitness_at(replay.num_commands) == pytest.approx(replay.official_fitness, abs=1e-12)


def _count(data, positions):
    return count_correct(positions, data.initial_types, data.target_positions, data.target_types)


def test_every_intermediate_count_is_correct(iss, replay):
    for step in range(0, replay.num_commands + 1, 7):
        assert replay.correct[step] == _count(iss.data, replay.positions_at(step))


def test_illegal_chromosome_is_rejected(iss):
    legal = {(m.cube, m.command) for m in legal_moves(AssemblyState(iss.data).ens)}
    bad = next((c, k) for c in range(iss.data.num_cubes) for k in range(6) if (c, k) not in legal)
    with pytest.raises(ValueError):
        replay_solution(iss, np.array([*bad, -1]))


def test_target_status_partitions_cells(iss, replay):
    s = target_status(iss.data, replay.final)
    n = iss.data.num_cubes
    assert len(s["correct"]) == replay.correct[-1]
    assert len(s["correct"]) + len(s["wrong"]) + len(s["empty"]) == n  # every target cell exactly once
    assert len(s["correct"]) + len(s["wrong"]) + len(s["outside"]) == n  # every cube exactly once
    assert len(s["empty"]) == len(s["outside"])


def test_viewer_embeds_the_verified_replay(tmp_path, replay):
    path = save_viewer(replay, tmp_path / "viewer.html")
    html = path.read_text(encoding="utf-8")
    assert "__DATA__" not in html and "__TITLE__" not in html
    blob = re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S)
    data = json.loads(blob.group(1))  # "<\/" is a valid JSON escape for "</"
    assert data == json.loads(json.dumps(viewer_data(replay)))
    assert len(data["moves"]) == replay.num_commands
    assert data["correct"] == replay.correct
    assert data["fitness"] == pytest.approx(replay.official_fitness)
    assert len(data["initial"]) == len(data["target"]) == replay.data.num_cubes


@pytest.mark.skipif(not (SUBMISSIONS / "ISS.json").exists(), reason="Phase 8 submission not generated")
def test_best_iss_submission_replays(iss):
    r = load_best_replay("ISS", iss)
    assert r.correct[-1] == _count(iss.data, r.final)
    assert r.official_fitness < -0.9


def test_submission_in_another_folder_replays(tmp_path, iss):
    # Phase 11 keeps its submissions apart from Phase 8's; the same writer and replay must work there.
    from experiments.phase8_report import write_submission

    r = run_maple(iss, seed=1, max_steps=60, depth_weight=10.0, goal_slack=3)
    rec = {"problem": "ISS", "experiment": "test", "config": "mu10_slack3", "seed": 1, "chromosome": list(r.chromosome),
           "official_fitness": r.official_fitness, "correct": r.correct, "commands": r.commands}
    write_submission("ISS", rec, tmp_path, algorithm="MAPLE + inside-out fill order (Phase 11)")
    entry = json.loads((tmp_path / "ISS.json").read_text(encoding="utf-8"))[0]
    assert len(entry["decisionVector"]) == 2 * iss.data.max_cmds + 1 and "Phase 11" in entry["description"]
    replay = load_best_replay("ISS", iss, folder=tmp_path)
    assert replay.official_fitness == pytest.approx(r.official_fitness, abs=1e-12)
    assert replay.correct[-1] == r.correct

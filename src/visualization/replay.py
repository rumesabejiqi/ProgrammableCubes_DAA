"""Replay a solution command by command, verified against ESA's evaluator (Phase 9).

Every visualisation of an assembly (static views, GIF, interactive viewer) is drawn from a
``Replay``. It is built by executing the chromosome in ESA's simulator (through
``AssemblyState``), and it is checked twice before it is used:
  * the final positions equal ``udp.final_cube_positions`` after ESA's own ``udp.fitness`` run;
  * the fitness predicted from (C, L) equals ESA's fitness.
So a picture can never show a different assembly from the one ESA scores.
"""

from __future__ import annotations

import json
from pathlib import Path
from dataclasses import dataclass

import numpy as np

from src.core.chromosome import decode
from src.core.official import PROJECT_ROOT, OfficialEvaluator, ProblemData
from src.core.state import AssemblyState
from src.evaluation.metrics import best_possible_fitness

SUBMISSIONS = PROJECT_ROOT / "results" / "phase8" / "submissions"


@dataclass
class Replay:
    data: ProblemData
    initial: np.ndarray  # (N, 3) start positions
    moves: list[tuple[int, int, tuple, tuple]]  # (cube, command, from_cell, to_cell) per command
    correct: list[int]  # C after 0, 1, ..., L commands (length L + 1)
    final: np.ndarray  # (N, 3) positions after the last command
    official_fitness: float

    @property
    def num_commands(self) -> int:
        return len(self.moves)

    def positions_at(self, step: int) -> np.ndarray:
        """Positions after the first ``step`` commands."""
        pos = self.initial.copy()
        for cube, _, _, dst in self.moves[:step]:
            pos[cube] = dst
        return pos

    def fitness_at(self, step: int) -> float:
        """Official fitness if the chromosome ended after ``step`` commands."""
        return best_possible_fitness(self.data, step, self.correct[step])


def load_submission(problem: str, folder: Path = SUBMISSIONS) -> np.ndarray:
    """Chromosome from <folder>/<problem>.json (ESA's format; default results/phase8/submissions), cut after the first -1."""
    entry = json.loads((Path(folder) / f"{problem}.json").read_text(encoding="utf-8"))[0]
    x = np.asarray(entry["decisionVector"], dtype=np.int64)
    end = int(np.flatnonzero(x[0::2] == -1)[0]) * 2
    return x[: end + 1]


def replay_solution(evaluator: OfficialEvaluator, chromosome: np.ndarray) -> Replay:
    data = evaluator.data
    state = AssemblyState(data)
    initial = state.ens.cube_position.copy()
    moves, correct = [], [state.C]
    for cube, cmd in decode(chromosome):
        mv = state.apply(cube, cmd)
        if mv is None:
            raise ValueError(f"command {len(moves)} ({cube}, {cmd}) is illegal; this chromosome is not a MAPLE output")
        moves.append((int(cube), int(cmd), tuple(int(v) for v in mv.source), tuple(int(v) for v in mv.dest)))
        correct.append(state.C)
    final = state.ens.cube_position.copy()

    official = evaluator.evaluate(chromosome)
    if not np.array_equal(final, evaluator.final_positions()):
        raise RuntimeError("replay differs from ESA's simulator")
    predicted = best_possible_fitness(data, len(moves), correct[-1])
    if abs(predicted - official) > 1e-9:
        raise RuntimeError(f"fitness mismatch: replay {predicted}, ESA {official}")
    return Replay(data, initial, moves, correct, final, official)


def load_best_replay(problem: str, evaluator: OfficialEvaluator | None = None, folder: Path = SUBMISSIONS) -> Replay:
    return replay_solution(evaluator or OfficialEvaluator(problem), load_submission(problem, folder))


def target_status(data: ProblemData, positions: np.ndarray) -> dict[str, np.ndarray]:
    """Classify cells of a configuration against the target.

    correct: target cells holding a cube of the right type; wrong: target cells holding a cube of
    another type; empty: target cells without a cube; outside: cubes that are not on a target cell.
    """
    tgt = {tuple(p): int(t) for p, t in zip(np.asarray(data.target_positions).tolist(), data.target_types)}
    occ = {tuple(p): int(t) for p, t in zip(np.asarray(positions).tolist(), data.initial_types)}
    out = {"correct": [], "wrong": [], "empty": [], "outside": []}
    for cell, t in tgt.items():
        if cell not in occ:
            out["empty"].append(cell)
        elif occ[cell] == t:
            out["correct"].append(cell)
        else:
            out["wrong"].append(cell)
    out["outside"] = [c for c in occ if c not in tgt]
    return {k: np.array(v, dtype=int).reshape(-1, 3) for k, v in out.items()}


__all__ = ["Replay", "load_submission", "replay_solution", "load_best_replay", "target_status"]

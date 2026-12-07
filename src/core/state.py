"""Incremental assembly state: the official simulator plus O(1) bookkeeping of the score.

Re-scoring with the official ``fitness_function`` costs O(N^2) (Phase 3, section 8).
Here a move changes one cube only, so we update the number of correct cubes C in
O(1) with a hash map  target cell -> required type.

Every move still goes through ESA's ``apply_single_update_step``. The legality rules
are therefore exactly the official ones; we only add bookkeeping on top.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from src.core.official import ProblemData, official_module
from src.evaluation.metrics import cube_weight

Cell = tuple[int, int, int]


@dataclass(frozen=True)
class AppliedMove:
    cube: int
    command: int
    source: Cell
    dest: Cell


class AssemblyState:
    def __init__(self, data: ProblemData, positions: np.ndarray | None = None):
        self.data = data
        start = data.initial_positions if positions is None else positions
        self.ens = official_module().ProgrammableCubes(np.array(start, copy=True))
        self.types = data.initial_types
        self.target_type: dict[Cell, int] = {
            tuple(c): int(t) for c, t in zip(data.target_positions.tolist(), data.target_types.tolist())
        }
        self.correct = np.array([self.target_type.get(self.position(i)) == self.types[i] for i in range(data.num_cubes)])
        self.C = int(self.correct.sum())
        self.history: list[AppliedMove] = []
        self.w = cube_weight(data)

    # ----- queries -------------------------------------------------------------------
    def position(self, cube: int) -> Cell:
        p = self.ens.cube_position[cube]
        return (int(p[0]), int(p[1]), int(p[2]))

    @property
    def L(self) -> int:
        return len(self.history)

    @property
    def phi(self) -> float:
        """Phi = w*C - L (Phase 3, Theorem 1). Larger is better."""
        return self.w * self.C - self.L

    def is_correct_at(self, cube: int, cell: Cell) -> bool:
        return self.target_type.get(cell) == self.types[cube]

    def delta_C(self, cube: int, dest: Cell) -> int:
        """Change of C if ``cube`` moved to the (empty) cell ``dest``."""
        return int(self.is_correct_at(cube, dest)) - int(self.correct[cube])

    # ----- updates -------------------------------------------------------------------
    def apply(self, cube: int, command: int) -> AppliedMove | None:
        """Apply one command with the official simulator. Illegal -> None and nothing is recorded."""
        source = self.position(cube)
        if self.ens.apply_single_update_step(cube, command) != 1:
            return None
        dest = self.position(cube)
        now = self.is_correct_at(cube, dest)
        self.C += int(now) - int(self.correct[cube])
        self.correct[cube] = now
        mv = AppliedMove(cube, command, source, dest)
        self.history.append(mv)
        return mv

    def undo_last(self) -> None:
        """Undo the most recent recorded move without recording anything.

        Uses the opposite command (m XOR 1), which moves the cube back (property P2,
        verified in Phase 3). If ESA's simulator ever disagrees, we stop with an error
        instead of continuing from a state we do not understand.
        """
        mv = self.history.pop()
        if self.ens.apply_single_update_step(mv.cube, mv.command ^ 1) != 1 or self.position(mv.cube) != mv.source:
            raise RuntimeError(f"Undo failed for {mv}: reversibility (P2) violated")
        was = self.is_correct_at(mv.cube, mv.dest)
        now = self.is_correct_at(mv.cube, mv.source)
        self.C += int(now) - int(was)
        self.correct[mv.cube] = now

    def actions(self) -> list[tuple[int, int]]:
        return [(m.cube, m.command) for m in self.history]

"""Distance from a cell to the nearest *unfilled* target cell of a given type (L1 metric).

Used as a guiding heuristic by the greedy baseline. A target cell is "unfilled"
when no cube of its required type sits on it. A cube of the wrong type sitting
there does not fill it.

Data structure: one k-d tree per type over that type's unfilled target cells.
* query:   O(log n_t) on average
* rebuild: O(n_t log n_t), only when a cell of that type is filled or emptied
           (at most a few times per correct placement)
"""

from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

from src.core.state import AssemblyState, Cell


class UnfilledTargetIndex:
    def __init__(self, state: AssemblyState):
        self.state = state
        d = state.data
        self._cells_by_type = {t: [tuple(c) for c in d.target_positions[d.target_types == t].tolist()] for t in range(d.num_cube_types)}
        self._trees: dict[int, cKDTree | None] = {}
        self._snapshot_C = -1
        self.rebuilds = 0
        self.refresh()

    def _filled(self) -> set[Cell]:
        s = self.state
        return {s.position(i) for i in np.flatnonzero(s.correct)}

    def refresh(self) -> None:
        """Rebuild all trees if C changed since the last build (cheap no-op otherwise)."""
        if self.state.C == self._snapshot_C:
            return
        filled = self._filled()
        for t, cells in self._cells_by_type.items():
            free = [c for c in cells if c not in filled]
            self._trees[t] = cKDTree(np.array(free)) if free else None
        self._snapshot_C = self.state.C
        self.rebuilds += 1

    def distance(self, cube_type: int, cell: Cell) -> float:
        tree = self._trees[cube_type]
        if tree is None:
            return 0.0
        dist, _ = tree.query(cell, k=1, p=1)
        return float(dist)

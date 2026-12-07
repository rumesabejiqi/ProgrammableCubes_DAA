"""Exact shortest paths for ONE cube while all other cubes stay fixed ("macro-moves").

Validity argument (Phase 5, Lemma 2):
* While only cube i moves, the rest of the ensemble R = S minus i is the same graph
  at every step. If i is detachable at the start (R connected, Lemma 1), it stays
  detachable at every intermediate position, because the official check depends
  only on R being connected (given that i is docked, which the patterns guarantee).
* What remains per step is the local pattern rule: which of the 24 window cells
  around i are occupied. We compute that occupancy from the set of R's cells and
  apply ESA's move patterns from ``CubeMoveset`` (Phase 6 called ESA's numba
  ``check_if_move_is_valid``; Phase 7 uses an equivalent bitmask form, see below).
* Every window cell is within distance 2*sqrt(2) < 3.5 of the cube, so the official
  "surrounding" list contains all of them. Set membership therefore gives exactly
  the official occupancy vector.

tests/test_planner.py executes planned paths in the official simulator and checks
that every single step is accepted.

Search: breadth-first search over cells, because every command costs 1 and BFS then
returns a shortest path. Each cell has at most 6 successors, and each successor costs
24 set lookups plus one pattern check. With R reachable cells, BFS is O(R) time and space.

Phase 7 speed-ups (profiling showed 92% of MAPLE's time in ``successors``):
* ``MoveRules``: the official pattern check rewritten with integer bitmasks. Pattern k
  matches if  occ & OCC_k == OCC_k  and  occ & EMPTY_k == 0. Patterns are tried in ESA's
  order, so the first match is the same pattern ESA picks. This avoids calling a numba
  function from Python 6 times per cell. Checked against ESA's function in tests.
* ``SuccessorCache``: a cell's successors depend only on cells within L-infinity distance 2
  (the 5x5 windows). They are cached and invalidated only around cells that changed.
"""

from __future__ import annotations

from collections import deque
from typing import Callable

Cell = tuple[int, int, int]

# All offsets with L-infinity norm <= 2: the cells that can influence a cell's successors.
NEAR_OFFSETS = [(dx, dy, dz) for dx in range(-2, 3) for dy in range(-2, 3) for dz in range(-2, 3)]


def chebyshev(a: Cell, b: Cell) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]), abs(a[2] - b[2]))


class MoveRules:
    """ESA's move patterns as bitmasks (same patterns, same order, same result)."""

    def __init__(self, moveset):
        self.windows = [[tuple(int(v) for v in d) for d in w] for w in moveset.diffs_to_surrounding]
        occ_masks = [sum(1 << int(b) for b in p) for p in moveset.move_patterns_occupied]
        empty_masks = [sum(1 << int(b) for b in p) for p in moveset.move_patterns_empty]
        self.patterns = [[(int(k), occ_masks[int(k)], empty_masks[int(k)]) for k in moveset.move_pattern_mapping[d]] for d in (0, 1)]
        self.disp = [[tuple(int(v) for v in moveset.displacements[a * moveset.number_moves + k]) for k in range(moveset.number_moves)]
                     for a in range(3)]
        self.split = moveset.split

    def first_match(self, direction: int, bits: int) -> int | None:
        """Index of the pattern ESA would pick for this occupancy, or None (= illegal)."""
        for k, om, em in self.patterns[direction]:
            if bits & om == om and bits & em == 0:
                return k
        return None

    def successors(self, cell: Cell, occupied: set[Cell]) -> list[tuple[int, Cell]]:
        x, y, z = cell
        out = []
        for axis in range(3):
            bits = 0
            for b, (dx, dy, dz) in enumerate(self.windows[axis]):
                if (x + dx, y + dy, z + dz) in occupied:
                    bits |= 1 << b
            for direction in (0, 1):
                k = self.first_match(direction, bits)
                if k is not None:
                    d = self.disp[axis][k]
                    out.append((2 * axis + direction, (x + d[0], y + d[1], z + d[2])))
        return out


_RULES: dict[int, MoveRules] = {}


def rules_for(moveset) -> MoveRules:
    key = id(moveset)
    if key not in _RULES:
        _RULES[key] = MoveRules(moveset)
    return _RULES[key]


class SuccessorCache:
    """Successors of cells for the CURRENT set of occupied cells, with local invalidation.

    ``occupied`` is owned by the caller and must be kept up to date. The caller reports
    every changed cell with ``invalidate_around``. When planning for a cube standing at
    ``exclude``, cells within distance 2 of ``exclude`` see that cube as gone, so they are
    computed fresh (not cached). All other cells are unaffected by it.
    """

    def __init__(self, rules: MoveRules, occupied: set[Cell]):
        self.rules = rules
        self.occupied = occupied
        self.cache: dict[Cell, list] = {}
        self.hits = 0
        self.misses = 0

    def successors(self, cell: Cell, exclude: Cell | None) -> list[tuple[int, Cell]]:
        if exclude is not None and chebyshev(cell, exclude) <= 2:
            self.occupied.discard(exclude)
            try:
                return self.rules.successors(cell, self.occupied)
            finally:
                self.occupied.add(exclude)
        hit = self.cache.get(cell)
        if hit is not None:
            self.hits += 1
            return hit
        self.misses += 1
        res = self.rules.successors(cell, self.occupied)
        self.cache[cell] = res
        return res

    def invalidate_around(self, cells) -> None:
        for x, y, z in cells:
            for dx, dy, dz in NEAR_OFFSETS:
                self.cache.pop((x + dx, y + dy, z + dz), None)


class SingleCubePlanner:
    """BFS for one cube. Either with its own occupied set (no cache), or through a
    SuccessorCache with ``exclude`` = the moving cube's current cell."""

    def __init__(self, moveset, occupied_without_cube: set[Cell] | None = None,
                 cache: SuccessorCache | None = None, exclude: Cell | None = None):
        self.ms = moveset
        self.rules = rules_for(moveset)
        self.occ = occupied_without_cube
        self.cache = cache
        self.exclude = exclude
        self.expanded = 0

    def successors(self, cell: Cell) -> list[tuple[int, Cell]]:
        """All (command, next_cell) legal for the moving cube at ``cell``."""
        self.expanded += 1
        if self.cache is not None:
            return self.cache.successors(cell, self.exclude)
        return self.rules.successors(cell, self.occ)

    def shortest_path(self, start: Cell, is_goal: Callable[[Cell], bool], max_expansions: int = 20000) -> list[tuple[int, Cell]] | None:
        """BFS from ``start`` to the nearest cell with is_goal(cell). Returns [(command, cell_after), ...]."""
        if is_goal(start):
            return []
        parent: dict[Cell, tuple[Cell, int] | None] = {start: None}
        queue = deque([start])
        while queue and self.expanded < max_expansions:
            cell = queue.popleft()
            for cmd, nxt in self.successors(cell):
                if nxt in parent:
                    continue
                parent[nxt] = (cell, cmd)
                if is_goal(nxt):
                    path = []
                    cur = nxt
                    while parent[cur] is not None:
                        prev, c = parent[cur]
                        path.append((c, cur))
                        cur = prev
                    return path[::-1]
                queue.append(nxt)
        return None

    def goal_search(
        self, start: Cell, is_goal: Callable[[Cell], bool], slack: int = 0, max_depth: int | None = None, max_expansions: int = 20000
    ) -> tuple[list[tuple[Cell, int]], dict]:
        """BFS that collects every goal within (first goal depth + slack), or within max_depth.

        Returns (goals as [(cell, depth)], parent map). Use ``path_from`` to rebuild a path.
        BFS visits cells in order of depth, so stopping at the first cell deeper than the
        limit still finds every goal at depth <= limit.
        """
        parent: dict[Cell, tuple[Cell, int] | None] = {start: None}
        depth = {start: 0}
        queue = deque([start])
        goals: list[tuple[Cell, int]] = []
        limit = max_depth
        while queue and self.expanded < max_expansions:
            cell = queue.popleft()
            if limit is not None and depth[cell] >= limit:
                break
            for cmd, nxt in self.successors(cell):
                if nxt in parent:
                    continue
                parent[nxt] = (cell, cmd)
                depth[nxt] = depth[cell] + 1
                if is_goal(nxt):
                    goals.append((nxt, depth[nxt]))
                    if limit is None:
                        limit = depth[nxt] + slack
                queue.append(nxt)
        return goals, parent

    @staticmethod
    def path_from(parent: dict, cell: Cell) -> list[tuple[int, Cell]]:
        path = []
        while parent[cell] is not None:
            prev, cmd = parent[cell]
            path.append((cmd, cell))
            cell = prev
        return path[::-1]

    def reachable(self, start: Cell, max_expansions: int = 20000) -> dict[Cell, int]:
        """All cells the cube can reach (with distance in commands), up to the expansion cap."""
        dist = {start: 0}
        queue = deque([start])
        while queue and self.expanded < max_expansions:
            cell = queue.popleft()
            for _, nxt in self.successors(cell):
                if nxt not in dist:
                    dist[nxt] = dist[cell] + 1
                    queue.append(nxt)
        return dist


def planner_for(state, cube: int) -> SingleCubePlanner:
    """Planner for ``cube`` in an AssemblyState: every other cube is an obstacle/anchor."""
    me = state.position(cube)
    occupied = {tuple(p) for p in state.ens.cube_position.tolist()}
    occupied.discard(me)
    return SingleCubePlanner(state.ens.moveset, occupied)

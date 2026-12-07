"""MAPLE: Macro-move Assembly with Path planning, Lookahead and Eviction.

Design and proofs: docs/phase5_algorithm_design.md (Phase 5), first results:
docs/phase6_maple_implementation.md (Phase 6), improvements: docs/phase7_optimization.md.

One call of ``run_maple`` is one randomised construction (one GRASP start).
``run_maple_multistart`` keeps the best of several starts (optionally in parallel).

Neighbourhoods, tried in this order each iteration (VND); the first non-empty one is used:
  PLACE     misplaced detachable cube -> shortest path to a free target cell of its type
  RELAY     a correct cube moves to another free cell of its own type (C unchanged) and is
            kept only if that opens a PLACE move                                     [Phase 7]
  EVICT     wrong-type cube on a target cell -> nearest non-target cell
  LOOKAHEAD relocate a misplaced cube by <= 2 commands, keep only if a PLACE appears
  PEEL      the same with longer relocations (<= peel_depth), to free chain bridges   [Phase 7]
Anti-sealing (Phase 7): a PLACE goal is skipped if filling it would leave a neighbouring
empty target cell with all six faces occupied (such a cell can never be entered again).

Caching (Phase 7): successor lists per cell and PLACE results per cube are reused until a
cube moves within distance 2 of the cells they depend on. The result is identical to
running without caches (tested), only faster.
"""

from __future__ import annotations

import os
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field

import numpy as np

from src.algorithms.base import RunResult, finalize, rng_from_seed
from src.core.graph import FACE_DIRS, detachable_mask
from src.core.official import OfficialEvaluator
from src.core.path_planner import NEAR_OFFSETS, SingleCubePlanner, SuccessorCache, rules_for
from src.core.state import AssemblyState, Cell


@dataclass
class MapleParams:
    rcl_size: int = 3  # k: choose uniformly among the k cheapest macros (k = 1: deterministic)
    goal_slack: int = 1  # also consider goals up to this many commands beyond the nearest
    enclosure_weight: float = 1.0  # lambda: prefer goal cells with many occupied neighbours (MRV)
    use_evict: bool = True
    use_lookahead: bool = True
    lookahead_trials: int = 30  # W: relocations tried per LOOKAHEAD call
    lookahead_depth: int = 2
    max_bfs_expansions: int = 5000
    max_steps: int | None = None  # default: the problem's L_max
    time_limit: float | None = None
    # ---- Phase 7 ----
    use_cache: bool = True
    anti_seal: bool = True
    use_relay: bool = True
    relay_trials: int = 40
    use_peel: bool = True
    peel_depth: int = 6
    peel_trials: int = 60
    # ---- Phase 11 ----
    depth_weight: float = 0.0  # mu: bonus per layer of depth inside the target (inside-out fill order)


def target_depth(target_type: dict) -> dict:
    """Depth of every target cell inside the target shape (Phase 11).

    depth 1 = the cell has a face neighbour outside the target (surface); depth k = k face steps from
    the outside. Multi-source BFS from the surface over target cells: O(number of target cells).
    """
    depth, frontier = {}, []
    for c in target_type:
        if any((c[0] + d[0], c[1] + d[1], c[2] + d[2]) not in target_type for d in FACE_DIRS):
            depth[c] = 1
            frontier.append(c)
    while frontier:
        nxt = []
        for c in frontier:
            for d in FACE_DIRS:
                n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                if n in target_type and n not in depth:
                    depth[n] = depth[c] + 1
                    nxt.append(n)
        frontier = nxt
    return depth


@dataclass
class Macro:
    kind: str  # "place", "relay", "evict", "lookahead", "peel"
    cube: int
    path: list  # [(command, cell_after), ...]
    score: float


@dataclass
class _Entry:
    macro: Macro | None  # cached PLACE result (None = no admissible goal reachable)
    explored: set  # every cell the BFS discovered: the result depends only on cells near these


KINDS = ("place", "relay", "evict", "lookahead", "peel")


@dataclass
class _Stats:
    macros: dict = field(default_factory=lambda: {k: 0 for k in KINDS})
    commands: dict = field(default_factory=lambda: {k: 0 for k in KINDS})
    trials: dict = field(default_factory=lambda: {"relay": 0, "lookahead": 0, "peel": 0})
    undone_commands: int = 0
    bfs_calls: int = 0
    place_cache_hits: int = 0
    sealing_goals_skipped: int = 0
    iterations: int = 0


class MapleConstruction:
    def __init__(self, evaluator: OfficialEvaluator, seed: int, params: MapleParams):
        self.ev = evaluator
        self.p = params
        self.rng = rng_from_seed(seed)
        self.state = AssemblyState(evaluator.data)
        self.frozen = set(np.flatnonzero(self.state.correct).tolist())
        self.occupied: set[Cell] = {tuple(p) for p in self.state.ens.cube_position.tolist()}
        self.ms = self.state.ens.moveset
        self.succ = SuccessorCache(rules_for(self.ms), self.occupied) if params.use_cache else None
        self.place_cache: dict[int, _Entry] = {}
        self.depth = target_depth(self.state.target_type)  # static, so caching stays exact
        self.stats = _Stats()
        self.trace = [(0, self.state.C, 0.0)]
        self.t0 = time.perf_counter()

    # ----- planning helpers --------------------------------------------------------------
    def _planner(self, cube: int) -> SingleCubePlanner:
        self.stats.bfs_calls += 1
        pos = self.state.position(cube)
        if self.succ is not None:
            return SingleCubePlanner(self.ms, cache=self.succ, exclude=pos)
        occ = set(self.occupied)
        occ.discard(pos)
        return SingleCubePlanner(self.ms, occ)

    def _occupied_neighbours(self, cell: Cell, vacated: Cell) -> int:
        x, y, z = cell
        return sum((n := (x + d[0], y + d[1], z + d[2])) in self.occupied and n != vacated for d in FACE_DIRS)

    def _would_seal(self, goal: Cell, vacated: Cell) -> bool:
        """Would filling ``goal`` (while ``vacated`` empties) close off an empty target neighbour?"""
        for d in FACE_DIRS:
            n = (goal[0] + d[0], goal[1] + d[1], goal[2] + d[2])
            if n not in self.state.target_type or n in self.occupied:
                continue
            if all(
                (m := (n[0] + e[0], n[1] + e[1], n[2] + e[2])) == goal or (m in self.occupied and m != vacated)
                for e in FACE_DIRS
            ):
                return True
        return False

    def _movable_misplaced(self, det: np.ndarray) -> list[int]:
        return [i for i in range(len(det)) if det[i] and not self.state.correct[i] and i not in self.frozen]

    def _search_goals(self, cube: int, is_goal, *, slack: int = 0, max_depth: int | None = None):
        planner = self._planner(cube)
        goals, parent = planner.goal_search(
            self.state.position(cube), is_goal, slack=slack, max_depth=max_depth, max_expansions=self.p.max_bfs_expansions
        )
        return planner, goals, parent

    def _place_for(self, cube: int) -> _Entry:
        s = self.state
        t, pos = s.types[cube], s.position(cube)
        planner, goals, parent = self._search_goals(
            cube, lambda c: s.target_type.get(c) == t and c not in self.occupied, slack=self.p.goal_slack
        )
        best_goal, best_score = None, None
        for g, dist in goals:
            if self.p.anti_seal and self._would_seal(g, pos):
                self.stats.sealing_goals_skipped += 1
                continue
            score = dist - self.p.enclosure_weight * self._occupied_neighbours(g, pos) / 6 - self.p.depth_weight * self.depth[g]
            if best_score is None or score < best_score:
                best_goal, best_score = g, score
        macro = None if best_goal is None else Macro("place", cube, planner.path_from(parent, best_goal), best_score)
        return _Entry(macro, set(parent))

    # ----- neighbourhoods ----------------------------------------------------------------
    def place_candidates(self, first_only: bool = False) -> list[Macro]:
        det = detachable_mask(self.state.ens.cube_position)
        out = []
        for cube in self._movable_misplaced(det):
            entry = self.place_cache.get(cube) if self.p.use_cache else None
            if entry is None:
                entry = self._place_for(cube)
                if self.p.use_cache:
                    self.place_cache[cube] = entry
            else:
                self.stats.place_cache_hits += 1
            if entry.macro is not None:
                out.append(entry.macro)
                if first_only:
                    break
        return out

    def evict_candidates(self) -> list[Macro]:
        s, out = self.state, []
        det = detachable_mask(s.ens.cube_position)
        for cube in self._movable_misplaced(det):
            if s.position(cube) not in s.target_type:
                continue  # only cubes that block a target cell
            planner, goals, parent = self._search_goals(cube, lambda c: c not in s.target_type and c not in self.occupied)
            if goals:
                g, dist = goals[0]
                out.append(Macro("evict", cube, planner.path_from(parent, g), float(dist)))
        return out

    def _try_moves(self, kind: str, options: list, trials: int) -> Macro | None:
        """Execute options in random order; keep the first that opens a PLACE move, undo the others."""
        if not options:
            return None
        for idx in self.rng.permutation(len(options))[:trials]:
            cube, path = options[int(idx)]
            self.stats.trials[kind] += 1
            self._execute(cube, path)
            if self.place_candidates(first_only=True):
                return Macro(kind, cube, path, float(len(path)))  # already executed
            self._undo(cube, path)
        return None

    def relocation(self, kind: str, depth: int, trials: int) -> Macro | None:
        """LOOKAHEAD / PEEL: move a misplaced cube to a nearby non-target cell."""
        s = self.state
        det = detachable_mask(s.ens.cube_position)
        options = []
        for cube in self._movable_misplaced(det):
            planner, goals, parent = self._search_goals(
                cube, lambda c: c not in s.target_type and c not in self.occupied, max_depth=depth
            )
            options += [(cube, planner.path_from(parent, g)) for g, _ in goals]
        return self._try_moves(kind, options, trials)

    def relay(self) -> Macro | None:
        """Move a correct cube to another free cell of its own type (C unchanged) if that opens a PLACE."""
        s = self.state
        det = detachable_mask(s.ens.cube_position)
        waiting_types = {int(s.types[i]) for i in range(len(det)) if not s.correct[i]}
        options = []
        for cube in range(len(det)):
            t = int(s.types[cube])
            if not (det[cube] and s.correct[cube] and t in waiting_types):
                continue
            pos = s.position(cube)
            planner, goals, parent = self._search_goals(
                cube, lambda c, t=t: s.target_type.get(c) == t and c not in self.occupied, slack=self.p.goal_slack
            )
            for g, _ in goals:
                if not (self.p.anti_seal and self._would_seal(g, pos)):
                    options.append((cube, planner.path_from(parent, g)))
        return self._try_moves("relay", options, self.p.relay_trials)

    # ----- execution ---------------------------------------------------------------------
    def _changed(self, cube: int, cells: tuple[Cell, Cell]) -> None:
        """A cube moved between these cells: update occupancy and drop affected cache entries."""
        if self.succ is not None:
            self.succ.invalidate_around(cells)
        self.place_cache.pop(cube, None)
        if self.place_cache:
            near = {(c[0] + dx, c[1] + dy, c[2] + dz) for c in cells for dx, dy, dz in NEAR_OFFSETS}
            for other in [k for k, e in self.place_cache.items() if not near.isdisjoint(e.explored)]:
                del self.place_cache[other]

    def _execute(self, cube: int, path: list) -> None:
        src = self.state.position(cube)
        for cmd, cell in path:
            mv = self.state.apply(cube, cmd)
            if mv is None or mv.dest != cell:
                raise RuntimeError(f"Lemma 2 violated: cube {cube} command {cmd} expected {cell}, got {mv}")
        dst = self.state.position(cube)
        self.occupied.discard(src)
        self.occupied.add(dst)
        self._changed(cube, (src, dst))

    def _undo(self, cube: int, path: list) -> None:
        dst = self.state.position(cube)
        for _ in path:
            self.state.undo_last()
        src = self.state.position(cube)
        self.occupied.discard(dst)
        self.occupied.add(src)
        self._changed(cube, (src, dst))
        self.stats.undone_commands += len(path)

    def _record(self, macro: Macro) -> None:
        self.stats.macros[macro.kind] += 1
        self.stats.commands[macro.kind] += len(macro.path)
        if self.state.correct[macro.cube]:
            self.frozen.add(macro.cube)
        self.trace.append((self.state.L, self.state.C, round(time.perf_counter() - self.t0, 4)))

    def _escape(self) -> Macro | None:
        """Neighbourhoods after PLACE, in VND order. Each returns an already-executed macro or None."""
        if self.p.use_relay and (m := self.relay()):
            return m
        if self.p.use_evict:
            cands = self.evict_candidates()
            if cands:
                cands.sort(key=lambda m: m.score)
                m = cands[int(self.rng.integers(min(len(cands), self.p.rcl_size)))]
                self._execute(m.cube, m.path)
                return m
        if self.p.use_lookahead and (m := self.relocation("lookahead", self.p.lookahead_depth, self.p.lookahead_trials)):
            return m
        if self.p.use_peel and (m := self.relocation("peel", self.p.peel_depth, self.p.peel_trials)):
            return m
        return None

    def run(self) -> str:
        budget = self.p.max_steps or self.ev.data.max_cmds
        w = self.state.w
        while True:
            self.stats.iterations += 1
            if self.state.C == self.ev.data.num_cubes:
                return "all_placed"
            if self.p.time_limit is not None and time.perf_counter() - self.t0 > self.p.time_limit:
                return "time_limit"
            cands = self.place_candidates()
            if not cands:
                macro = self._escape()
                if macro is None:
                    return "no_candidate"
                self._record(macro)
                if self.state.L > budget:
                    return "budget"
                continue
            cands.sort(key=lambda m: m.score)
            rcl = cands[: self.p.rcl_size]
            macro = rcl[int(self.rng.integers(len(rcl)))]
            if len(macro.path) >= w:
                return "not_worth_it"  # Theorem 2
            if self.state.L + len(macro.path) > budget:
                return "budget"
            self._execute(macro.cube, macro.path)
            self._record(macro)


def run_maple(evaluator: OfficialEvaluator, seed: int, params: MapleParams | None = None, **overrides) -> RunResult:
    p = MapleParams(**vars(params)) if params is not None else MapleParams()
    for k, v in overrides.items():
        setattr(p, k, v)
    con = MapleConstruction(evaluator, seed, p)
    stop = con.run()
    st = con.stats
    stats = {"macros": st.macros, "commands": st.commands, "iterations": st.iterations, "trials": st.trials,
             "undone_commands": st.undone_commands, "place_cache_hits": st.place_cache_hits,
             "sealing_goals_skipped": st.sealing_goals_skipped}
    if con.succ is not None:
        stats["successor_cache"] = {"hits": con.succ.hits, "misses": con.succ.misses}
    return finalize("maple", con.state, evaluator, seed=seed, params={**vars(p), "stats": stats}, stop_reason=stop,
                    t_start=con.t0, candidate_evaluations=st.bfs_calls, trace=con.trace, merge_runs=True)


# ----- GRASP multi-start ---------------------------------------------------------------------
_WORKER_EV: dict[str, OfficialEvaluator] = {}


def _worker(args):
    """Runs in a separate process: one evaluator per process (numba compiles once per process)."""
    problem, seed, params = args
    if problem not in _WORKER_EV:
        _WORKER_EV[problem] = OfficialEvaluator(problem)
    return run_maple(_WORKER_EV[problem], seed, params)


def run_maple_multistart(evaluator: OfficialEvaluator, seed: int, starts: int = 10, params: MapleParams | None = None,
                         workers: int = 1, **overrides) -> RunResult:
    """GRASP: ``starts`` independent constructions with seeds seed*1000 + r; keep the best.

    workers > 1 runs the starts in parallel processes. The starts are independent and
    every start has its own seed, so the result is identical to the sequential run.
    """
    p = MapleParams(**vars(params)) if params is not None else MapleParams()
    for k, v in overrides.items():
        setattr(p, k, v)
    seeds = [seed * 1000 + r for r in range(starts)]
    t0 = time.perf_counter()
    if workers > 1:
        with ProcessPoolExecutor(max_workers=min(workers, os.cpu_count() or 1)) as pool:
            results = list(pool.map(_worker, [(evaluator.name, s, p) for s in seeds]))
    else:
        results = [run_maple(evaluator, s, p) for s in seeds]
    best = min(results, key=lambda r: r.official_fitness)
    best.algorithm = "maple_grasp"
    best.seed = seed
    best.seconds = round(time.perf_counter() - t0, 4)
    best.candidate_evaluations = sum(r.candidate_evaluations for r in results)
    best.params = {**best.params, "starts": starts, "workers": workers, "start_fitness": [r.official_fitness for r in results]}
    return best

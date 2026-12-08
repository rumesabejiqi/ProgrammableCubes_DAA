"""Phase 12: entry-pair anti-sealing and endgame transactions (on top of MAPLE, which stays unchanged).

Design, proofs and results: docs/phase12_endgame.md.

1. Entry-pair lemma (checked against all 48 of ESA's move patterns, ``pattern_violations``):
   a cube can enter an empty cell h only if, for two perpendicular face directions a and b,
   the cells h+a, h+b and h+a+b are each free or hold the moving cube itself.
   Consequence: if every such triple contains a correct (frozen) cube, h can never be filled
   again without moving a correct cube. Phase 7's anti-sealing only caught the case "all six
   faces occupied"; in the Phase 11 end states most holes (JWST 32/39, Enterprise 72/84) were
   dead for this stronger reason.

2. Two-stage construction (``SealGuardMaple``): MAPLE whose PLACE/RELAY goals are rejected when
   they would leave an empty target cell in the plane neighbourhood of the goal without an
   entry pair (optionally also: inside a small closed pocket). When no candidate is left, the
   rule is switched off and MAPLE continues with Phase 7's rule (stage 2). Stage 1 alone
   deadlocks: in the end every remaining hole would block a neighbour.

3. Endgame transactions (``Endgame``): multi-cube moves that MAPLE does not try:
     EXCAVATE  lift 1-3 cubes around a hole (face neighbours, or the cubes of one entry triple), bring
               a cube of the hole's type in, put the lifted cubes back onto free cells of their own type
     MIGRATE   a correct cube of the same type slides into the hole, so the hole moves one cell towards
               the surface (C unchanged); repeated up to 12 times, until a free cube can fill the hole
     EVICT     move a wrong cube off a target cell, then fill the cell; if the wrong cube is buried
               (no legal move), lift up to two cubes around it first ("dig")
     UNPEEL    take a hanging branch of misplaced cubes apart from the tip, then place the cube
               that held it
   A transaction is kept only if dC >= 1 and dL < w * dC; otherwise it is undone exactly
   (reversibility P2, ``AssemblyState.undo_last``). So Phi = w*C - L rises with every accepted
   transaction, i.e. the official fitness gets strictly better, and there are at most N - C
   accepted transactions (each one adds at least one correct cube): the endgame terminates.
"""

from __future__ import annotations

import itertools
import time
from dataclasses import dataclass, field

import numpy as np

from src.algorithms.base import RunResult, finalize
from src.algorithms.maple import MapleConstruction, MapleParams, target_depth
from src.core.graph import FACE_DIRS, detachable_mask, face_adjacency
from src.core.official import OfficialEvaluator
from src.core.path_planner import planner_for
from src.core.state import AssemblyState, Cell

PERPENDICULAR_PAIRS = tuple(
    (a, b) for a, b in itertools.combinations(FACE_DIRS, 2) if sum(x * y for x, y in zip(a, b)) == 0
)  # 12 pairs
# cells whose state can change the entry pairs of a hole next to the goal: faces and edge diagonals
PLANE_NEIGHBOURHOOD = tuple(sorted({a for a, _ in PERPENDICULAR_PAIRS} | {b for _, b in PERPENDICULAR_PAIRS}
                                   | {(a[0] + b[0], a[1] + b[1], a[2] + b[2]) for a, b in PERPENDICULAR_PAIRS}))

# Phase 11 setting (inside-out fill order), used as the base of Phase 12
INSIDE_OUT = {"depth_weight": 10.0, "goal_slack": 3}


def _add(c: Cell, d: Cell) -> Cell:
    return (c[0] + d[0], c[1] + d[1], c[2] + d[2])


def has_entry_pair(hole: Cell, blocked) -> bool:
    """Is there a perpendicular pair (a, b) with hole+a, hole+b, hole+a+b all not ``blocked``?"""
    return any(not blocked(_add(hole, a)) and not blocked(_add(hole, b)) and not blocked(_add(_add(hole, a), b))
               for a, b in PERPENDICULAR_PAIRS)


def pattern_violations(moveset) -> list[tuple]:
    """Check the entry-pair lemma against ESA's move patterns. Returns the patterns that break it.

    For a move into cell h (relative coordinates, h = origin) the pattern lists the cells that
    must be empty; the source cell holds the moving cube. The lemma says these cells always
    contain h+a, h+b, h+a+b for some perpendicular face directions a, b.
    """
    from src.core.path_planner import rules_for

    rules = rules_for(moveset)
    bad = []
    for axis in range(3):
        window = rules.windows[axis]
        for direction in (0, 1):
            for k, _, empty_mask in rules.patterns[direction]:
                d = rules.disp[axis][k]
                ok_cells = {tuple(window[b][i] - d[i] for i in range(3)) for b in range(len(window)) if empty_mask >> b & 1}
                ok_cells.add(tuple(-x for x in d))  # the source cell: the moving cube is there
                if not has_entry_pair((0, 0, 0), lambda c: c not in ok_cells):
                    bad.append((axis, direction, k, d))
    return bad


# ----- 2. two-stage construction -------------------------------------------------------------
@dataclass
class Phase12Params:
    entry_rule: bool = True  # False: the construction is exactly Phase 11's MAPLE (control)
    pocket: bool = False  # also reject goals that close a small pocket of free cells (< pocket_size)
    pocket_size: int = 40
    two_stage: bool = True  # False: only stage 1 (for the ablation)
    endgame: bool = True
    endgame_expansions: int = 30000  # BFS limit per single-cube path in the endgame
    lift_sets: int = 60  # EXCAVATE/EVICT: lift sets tried per cell
    max_hang: int = 15  # UNPEEL: largest branch taken apart
    migrate_steps: int = 12  # MIGRATE: how far a hole may be moved towards the surface; 0 = off
    endgame_time_limit: float | None = None


@dataclass
class _Stage:
    C: int
    L: int
    seconds: float


class SealGuardMaple(MapleConstruction):
    """MAPLE (Phase 11 settings) with the entry-pair anti-sealing rule in stage 1."""

    def __init__(self, evaluator: OfficialEvaluator, seed: int, params: MapleParams, p12: Phase12Params):
        super().__init__(evaluator, seed, params)
        self.p12 = p12
        self.relaxed = False
        self.entry_pair_skips = 0
        self.pocket_skips = 0
        self.type_at = {self.state.position(i): int(self.state.types[i]) for i in range(len(self.state.types))}

    def _changed(self, cube, cells) -> None:
        super()._changed(cube, cells)
        here = self.state.position(cube)
        for c in cells:
            if c != here:
                self.type_at.pop(c, None)
        self.type_at[here] = int(self.state.types[cube])

    def _frozen_cell(self, m: Cell, goal: Cell, vacated: Cell) -> bool:
        """After the move: is m the goal, or a cell holding a correct cube (which will not move again)?"""
        if m == goal:
            return True
        if m == vacated or m not in self.occupied:
            return False
        t = self.state.target_type.get(m)
        return t is not None and self.type_at.get(m) == t

    def _pocket(self, h: Cell, goal: Cell, vacated: Cell) -> bool:
        """The face-connected region of non-frozen cells around h is finite (smaller than pocket_size)."""
        seen, stack = {h}, [h]
        while stack:
            c = stack.pop()
            for d in FACE_DIRS:
                n = _add(c, d)
                if n in seen or self._frozen_cell(n, goal, vacated):
                    continue
                seen.add(n)
                stack.append(n)
                if len(seen) >= self.p12.pocket_size:
                    return False
        return True

    def _would_seal(self, goal: Cell, vacated: Cell) -> bool:
        if super()._would_seal(goal, vacated):
            return True
        if self.relaxed or not self.p12.entry_rule:
            return False
        frozen = lambda m: self._frozen_cell(m, goal, vacated)  # noqa: E731
        for d in PLANE_NEIGHBOURHOOD:
            h = _add(goal, d)
            if h not in self.state.target_type or (h in self.occupied and h != vacated):
                continue
            if self.p12.pocket and self._pocket(h, goal, vacated):
                self.pocket_skips += 1
                return True
            if not has_entry_pair(h, frozen):
                self.entry_pair_skips += 1
                return True
        return False

    def run_two_stage(self) -> tuple[str, list[_Stage]]:
        stages = []
        stop = self.run()
        stages.append(_Stage(self.state.C, self.state.L, round(time.perf_counter() - self.t0, 2)))
        if self.p12.two_stage and self.p12.entry_rule and stop == "no_candidate":
            self.relaxed = True
            self.place_cache.clear()  # cached PLACE results were computed under the stricter rule
            stop = self.run()
            stages.append(_Stage(self.state.C, self.state.L, round(time.perf_counter() - self.t0, 2)))
        return stop, stages


# ----- 3. endgame transactions ---------------------------------------------------------------
KINDS = ("place", "excavate", "migrate", "evict", "unpeel")


@dataclass
class EndgameStats:
    accepted: dict = field(default_factory=lambda: dict.fromkeys(KINDS, 0))  # cubes gained
    commands: dict = field(default_factory=lambda: dict.fromkeys(KINDS, 0))
    rejected: int = 0
    undone_commands: int = 0


class Endgame:
    """Accept-or-undo transactions on a finished construction (see the module docstring)."""

    def __init__(self, state: AssemblyState, p12: Phase12Params, max_cmds: int):
        self.s = state
        self.p = p12
        self.max_cmds = max_cmds
        self.N = len(state.types)
        self.tt = state.target_type
        self.depth = target_depth(self.tt)
        self.stats = EndgameStats()
        self.t0 = time.perf_counter()

    # ----- helpers ---------------------------------------------------------------------------
    def occupied(self) -> set[Cell]:
        return {tuple(p) for p in self.s.ens.cube_position.tolist()}

    def detachable(self) -> np.ndarray:
        return detachable_mask(self.s.ens.cube_position)

    def go(self, cube: int, is_goal) -> int | None:
        """Shortest path for one cube to a goal cell, executed. None if no path (nothing changes)."""
        path = planner_for(self.s, cube).shortest_path(self.s.position(cube), is_goal, self.p.endgame_expansions)
        if path is None:
            return None
        for cmd, cell in path:
            mv = self.s.apply(cube, cmd)
            if mv is None or mv.dest != cell:
                raise RuntimeError(f"Lemma 2 violated: cube {cube} command {cmd} expected {cell}, got {mv}")
        return len(path)

    def rollback(self, L0: int) -> None:
        self.stats.undone_commands += self.s.L - L0
        while self.s.L > L0:
            self.s.undo_last()

    def commit_or_undo(self, kind: str, L0: int, C0: int) -> bool:
        """Keep the transaction iff dC >= 1 and dL < w * dC (Phi = w*C - L rises) and the budget holds."""
        s = self.s
        if s.C > C0 and (s.L - L0) < s.w * (s.C - C0) and s.L <= self.max_cmds:
            self.stats.accepted[kind] += s.C - C0
            self.stats.commands[kind] += s.L - L0
            return True
        self.rollback(L0)
        self.stats.rejected += 1
        return False

    def free_target(self, t: int):
        occ = self.occupied()
        return lambda c: self.tt.get(c) == t and c not in occ

    def out_of_time(self) -> bool:
        return self.p.endgame_time_limit is not None and time.perf_counter() - self.t0 > self.p.endgame_time_limit

    # ----- transactions ----------------------------------------------------------------------
    def place_pass(self) -> int:
        """Repeatedly place the misplaced detachable cube with the shortest path to a free cell of its type."""
        s, gained = self.s, 0
        while not self.out_of_time():
            det, occ, best = self.detachable(), self.occupied(), None
            for i in range(self.N):
                if s.correct[i] or not det[i]:
                    continue
                t = s.types[i]
                path = planner_for(s, i).shortest_path(
                    s.position(i), lambda c, t=t: self.tt.get(c) == t and c not in occ, self.p.endgame_expansions)
                if path is not None and (best is None or len(path) < len(best[1])):
                    best = (i, path)
            if best is None:
                return gained
            L0, C0 = s.L, s.C
            for cmd, _ in best[1]:
                s.apply(best[0], cmd)
            if not self.commit_or_undo("place", L0, C0):
                return gained
            gained += 1
        return gained

    def lift_sets(self, center: Cell, keep: set, empty: bool) -> list[list[int]]:
        """Sets of 0, 1 or 2 cubes around ``center`` to lift: no lift, each face neighbour, two face neighbours, then
        a face neighbour with a cube behind it (lifted first). Shallow cubes first: they are easier to move away."""
        s = self.s
        at = {s.position(i): i for i in range(self.N)}
        first = [at[n] for n in (_add(center, d) for d in FACE_DIRS) if n in at and at[n] not in keep]
        first.sort(key=lambda b: self.depth.get(s.position(b), 0))
        # entry-pair lifts: the cubes on one triple (h+a, h+b, h+a+b); lifting them opens that entry (lemma)
        triples = []
        for a, b in PERPENDICULAR_PAIRS:
            cells = (_add(center, a), _add(center, b), _add(_add(center, a), b))
            t = sorted({at[c] for c in cells if c in at and at[c] not in keep},
                       key=lambda i: -self.depth.get(s.position(i), 0))  # cube behind first (diagonal), then faces
            if t and t not in triples:
                triples.append(t)
        triples.sort(key=len)
        sets = [[]] * empty + [[b] for b in first] + [list(pair) for pair in itertools.combinations(first, 2)]
        sets += [t for t in triples if len(t) == 3]
        for b in first:
            for n2 in (_add(s.position(b), d) for d in FACE_DIRS):
                if n2 in at and n2 != center and at[n2] != b and at[n2] not in keep:
                    sets.append([at[n2], b])
        return sets[: self.p.lift_sets]

    def lifted(self, kind: str, center: Cell, core, keep: set, empty: bool) -> bool:
        """One transaction: lift cubes around ``center`` onto free non-target cells, run ``core`` (the moves the
        lifting makes possible), put the lifted cubes back onto free cells of their own type, then commit or undo."""
        s = self.s
        L0, C0 = s.L, s.C
        for lift in self.lift_sets(center, keep, empty):
            ok, was_correct = True, {b: bool(s.correct[b]) for b in lift}
            for b in lift:  # park each lifted cube on a free non-target cell
                occ = self.occupied()
                park = lambda c, occ=occ: c not in self.tt and c not in occ and c != center  # noqa: E731
                if not self.detachable()[b] or self.go(b, park) is None:
                    ok = False
                    break
            if ok and core(lift):
                for b in reversed(lift):  # lifted cubes that were correct go back onto a free cell of their type
                    if was_correct[b] and not s.correct[b] and (
                            not self.detachable()[b] or self.go(b, self.free_target(s.types[b])) is None):
                        ok = False
                        break
                if ok and self.commit_or_undo(kind, L0, C0):
                    return True
            if s.L > L0:
                self.rollback(L0)
        return False

    def excavate(self, g: Cell) -> bool:
        """Fill hole g, lifting up to two cubes around it if needed."""
        s, t = self.s, self.tt[g]

        def core(lift):
            det = self.detachable()
            movers = [i for i in range(self.N) if det[i] and not s.correct[i] and s.types[i] == t and i not in lift]
            return any(self.go(a, lambda c: c == g) is not None for a in movers)
        return self.lifted("excavate", g, core, keep=set(), empty=False)  # no lift = PLACE, tried already

    def migrate(self, g: Cell) -> bool:
        """Move hole g towards the surface: a correct cube of the same type next to it slides in (C unchanged), so the
        hole moves to that cube's cell. After each step, try to fill the hole. One transaction (commit or undo)."""
        s, t = self.s, self.tt[g]
        L0, C0, h, seen = s.L, s.C, g, {g}
        for _ in range(self.p.migrate_steps):
            det = self.detachable()
            movers = [i for i in range(self.N) if det[i] and not s.correct[i] and s.types[i] == t]
            if any(self.go(a, lambda c, h=h: c == h) is not None for a in movers):
                return self.commit_or_undo("migrate", L0, C0)
            at = {s.position(i): i for i in range(self.N)}
            nbrs = [q for q in (_add(h, d) for d in FACE_DIRS)
                    if q in at and q not in seen and s.correct[at[q]] and s.types[at[q]] == t and det[at[q]]]
            nbrs.sort(key=lambda q: self.depth.get(q, 0))  # shallowest first: the hole moves outwards
            moved = False
            for q in nbrs:
                planner = planner_for(s, at[q])
                path = planner.shortest_path(q, lambda c, h=h: c == h, 2000)
                if path is not None and len(path) <= 4:
                    for cmd, _ in path:
                        s.apply(at[q], cmd)
                    seen.add(q)
                    h, moved = q, True
                    break
            if not moved:
                break
        if s.L > L0:
            self.rollback(L0)
        return False

    def evict(self, wc: int) -> bool:
        """A wrong cube on a target cell: move it out (to a free cell of its type if possible) and fill its cell.
        If it cannot move (buried), lift up to two cubes around it first (DIG)."""
        s, h = self.s, self.s.position(wc)

        def core(lift):
            occ, C1 = self.occupied(), s.C
            if not self.detachable()[wc]:
                return False
            out = lambda q, occ=occ: q not in self.tt and q not in occ  # noqa: E731
            if self.go(wc, self.free_target(s.types[wc])) is None and self.go(wc, out) is None:
                return False
            det, t = self.detachable(), self.tt[h]
            movers = [i for i in range(self.N) if det[i] and not s.correct[i] and s.types[i] == t and i != wc and i not in lift]
            filled = any(self.go(a, lambda c: c == h) is not None for a in movers)
            return filled or s.C > C1
        return self.lifted("evict", h, core, keep={wc}, empty=True)

    def hanging(self, x: int) -> list[int]:
        """Cubes cut off from the main body if cube x were removed."""
        adj = face_adjacency(self.s.ens.cube_position)
        comps, seen = [], {x}
        for n in adj[x]:
            if n in seen:
                continue
            stack, comp = [n], [n]
            seen.add(n)
            while stack:
                a = stack.pop()
                for b in adj[a]:
                    if b not in seen:
                        seen.add(b)
                        stack.append(b)
                        comp.append(b)
            comps.append(comp)
        comps.sort(key=len)
        return [c for comp in comps[:-1] for c in comp]

    def unpeel(self, x: int) -> bool:
        s = self.s
        H = self.hanging(x)
        if not H or len(H) > self.p.max_hang:
            return False
        L0, C0 = s.L, s.C
        blockers, todo = set(H) | {x}, list(H)
        while todo:  # take the branch apart from its tip
            det = self.detachable()
            c = next((c for c in todo if det[c]), None)
            if c is None:
                self.rollback(L0)
                return False
            occ = self.occupied()
            bpos = {s.position(b) for b in blockers if b != c}
            spot = lambda q, occ=occ, bpos=bpos: (  # noqa: E731
                q not in self.tt and q not in occ and not any(_add(q, d) in bpos for d in FACE_DIRS))
            if self.go(c, self.free_target(s.types[c])) is None and self.go(c, spot) is None:
                self.rollback(L0)
                return False
            todo.remove(c)
        if self.detachable()[x] and self.go(x, self.free_target(s.types[x])) is not None:
            if self.commit_or_undo("unpeel", L0, C0):
                return True
            return False
        self.rollback(L0)
        return False

    def run(self) -> None:
        s = self.s
        while not self.out_of_time():
            progress = self.place_pass() > 0
            for g in sorted([c for c in self.tt if c not in self.occupied()], key=lambda c: -self.depth[c]):
                if self.out_of_time():
                    break
                if g not in self.occupied() and (self.excavate(g) or (self.p.migrate_steps and self.migrate(g))):
                    progress = True
                    self.place_pass()
            if progress:
                continue
            for wc in [i for i in range(self.N) if not s.correct[i] and s.position(i) in self.tt]:
                if self.evict(wc):
                    progress = True
                    break
            if progress:
                continue
            det = self.detachable()
            for x in [i for i in range(self.N) if not s.correct[i] and not det[i]]:
                if self.out_of_time():
                    break
                if self.unpeel(x):
                    progress = True
                    break
            if not progress:
                return


# ----- driver --------------------------------------------------------------------------------
def run_phase12(evaluator: OfficialEvaluator, seed: int, params: MapleParams | None = None,
                p12: Phase12Params | None = None, **overrides) -> RunResult:
    """One Phase 12 run: two-stage construction (Phase 11 settings + entry-pair rule), then the endgame."""
    p = MapleParams(**vars(params)) if params is not None else MapleParams(**INSIDE_OUT)
    q = Phase12Params(**vars(p12)) if p12 is not None else Phase12Params()
    for k, v in overrides.items():
        setattr(q if hasattr(q, k) else p, k, v)
    con = SealGuardMaple(evaluator, seed, p, q)
    stop, stages = con.run_two_stage()
    end, construction = None, None
    if q.endgame:  # also score the construction alone (finalize only reads the history)
        c = finalize("phase12_construction", con.state, evaluator, seed=seed, params={}, stop_reason=stop, t_start=con.t0,
                     candidate_evaluations=0, trace=[], keep_chromosome=False, merge_runs=True)
        construction = {"correct": c.correct, "commands": c.commands, "official_fitness": c.official_fitness}
        end = Endgame(con.state, q, p.max_steps or evaluator.data.max_cmds)
        end.run()
        stages.append(_Stage(con.state.C, con.state.L, round(time.perf_counter() - con.t0, 2)))
        con.trace.append((con.state.L, con.state.C, round(time.perf_counter() - con.t0, 4)))
    st = con.stats
    stats = {"macros": st.macros, "commands": st.commands, "iterations": st.iterations,
             "sealing_goals_skipped": st.sealing_goals_skipped, "entry_pair_skips": con.entry_pair_skips,
             "pocket_skips": con.pocket_skips, "stages": [vars(x) for x in stages]}
    if end is not None:
        stats["endgame"] = vars(end.stats)
        stats["construction"] = construction
    return finalize("phase12", con.state, evaluator, seed=seed, params={**vars(p), **vars(q), "stats": stats},
                    stop_reason=stop, t_start=con.t0, candidate_evaluations=st.bfs_calls, trace=con.trace, merge_runs=True)


# Larger limits for a second endgame pass on a finished solution (``polish``)
DEEP = {"endgame_expansions": 100000, "lift_sets": 200, "migrate_steps": 30, "max_hang": 30}


def polish(evaluator: OfficialEvaluator, chromosome, seed: int = 0, **overrides) -> RunResult:
    """Replay a stored solution and run the endgame again with larger limits (DEEP).

    The endgame only keeps transactions that raise Phi = w*C - L (Theorem, module docstring), so the result is
    never worse than the input; finalize re-checks it with ESA's evaluator."""
    from src.core.chromosome import decode

    q = Phase12Params(**{**DEEP, **overrides})
    state = AssemblyState(evaluator.data)
    for cube, cmd in decode(chromosome):
        if state.apply(cube, cmd) is None:
            raise RuntimeError("stored chromosome contains an illegal command")
    t0 = time.perf_counter()
    C0, L0 = state.C, state.L
    end = Endgame(state, q, evaluator.data.max_cmds)
    end.run()
    stats = {"input": {"correct": C0, "commands": L0}, "endgame": vars(end.stats)}
    return finalize("phase12_polish", state, evaluator, seed=seed, params={**vars(q), "stats": stats},
                    stop_reason="polished", t_start=t0, candidate_evaluations=0,
                    trace=[(L0, C0, 0.0), (state.L, state.C, round(time.perf_counter() - t0, 4))], merge_runs=True)

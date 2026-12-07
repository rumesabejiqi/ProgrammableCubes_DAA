"""Always-safe shortening of a legal move sequence (Phase 3, Theorem 3).

Both steps only need the recorded moves (cube, source cell, destination cell),
not a re-simulation:

1. ``remove_reversals``: delete consecutive pairs where a cube goes a -> b and then
   b -> a. The state after the pair equals the state before it, so every later move
   sees exactly the same ensemble. This holds by the recorded cells, without
   relying on the reversibility property P2. A stack catches nested pairs such as
   a->b, c->d, d->c, b->a in one O(L) pass.
2. ``best_prefix``: cut the sequence where Phi = w*C - L is largest.

Both steps are O(L) time and O(L) memory.
"""

from __future__ import annotations

from src.core.official import ProblemData
from src.core.path_planner import SingleCubePlanner
from src.core.state import AppliedMove, AssemblyState


def remove_reversals(moves: list[AppliedMove]) -> list[AppliedMove]:
    stack: list[AppliedMove] = []
    for m in moves:
        top = stack[-1] if stack else None
        if top is not None and top.cube == m.cube and top.source == m.dest and top.dest == m.source:
            stack.pop()
        else:
            stack.append(m)
    return stack


def merge_same_cube_runs(data: ProblemData, moves: list[AppliedMove], max_expansions: int = 20000) -> list[AppliedMove]:
    """Replace every run of consecutive moves of ONE cube by a shortest path between its ends.

    Why it is safe: during the run no other cube moves, so the state before the run plus
    the cube's final cell fully determine the state after the run. A shortest path with
    the same end cell (Lemma 2, planned with ESA's pattern rule) leaves every later move
    unaffected. The cube was detachable at the start of the run, because its first move
    was legal. The new sequence is replayed in ESA's simulator and every step is checked.
    Cost: one replay, O(L * N^2) worst case, plus one BFS per run.
    """
    state = AssemblyState(data)
    out: list[AppliedMove] = []
    i = 0
    while i < len(moves):
        cube = moves[i].cube
        j = i
        while j + 1 < len(moves) and moves[j + 1].cube == cube:
            j += 1
        run = moves[i : j + 1]
        if state.position(cube) != run[0].source:
            raise RuntimeError("merge: replay diverged from the recorded moves")
        new_path = [(m.command, m.dest) for m in run]
        if len(run) >= 2:
            occupied = {tuple(p) for p in state.ens.cube_position.tolist()}
            occupied.discard(run[0].source)
            end = run[-1].dest
            path = SingleCubePlanner(state.ens.moveset, occupied).shortest_path(run[0].source, lambda c: c == end, max_expansions)
            if path is not None and len(path) < len(run):
                new_path = path
        for cmd, cell in new_path:
            mv = state.apply(cube, cmd)
            if mv is None or mv.dest != cell:
                raise RuntimeError(f"merge: step rejected for cube {cube} (expected {cell})")
            out.append(mv)
        i = j + 1
    return out


def correct_count_trace(moves: list[AppliedMove], c0: int, types, target_type: dict) -> list[int]:
    """C after 0, 1, ..., L moves. Delta of one move = [dest correct] - [source correct]."""
    trace = [c0]
    for m in moves:
        t = types[m.cube]
        trace.append(trace[-1] + int(target_type.get(m.dest) == t) - int(target_type.get(m.source) == t))
    return trace


def best_prefix(moves: list[AppliedMove], c_trace: list[int], w: float) -> tuple[list[AppliedMove], int]:
    """Shortest prefix with maximum Phi = w*C_k - k. Returns (prefix, C of that prefix)."""
    best_k = max(range(len(c_trace)), key=lambda k: (w * c_trace[k] - k, -k))
    return moves[:best_k], c_trace[best_k]

"""Face-adjacency graph of an ensemble and its articulation points in O(N).

Why: the official detachability check runs one BFS *per cube*, which costs O(N^2)
in the worst case. Checking all cubes that way costs O(N^3). By Lemma 1 (Phase 3),
a cube is detachable  <=>  removing it leaves the graph connected  <=>  it is not
an articulation point. Hopcroft-Tarjan finds *all* articulation points in one
DFS in O(V + E) = O(N), because every cube has at most 6 face neighbours.
"""

from __future__ import annotations

import numpy as np

FACE_DIRS = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


def face_adjacency(positions: np.ndarray) -> list[list[int]]:
    """Neighbour lists of the face graph. O(N) with a hash map from cell to cube."""
    cells = [tuple(p) for p in positions.tolist()]
    index = {c: i for i, c in enumerate(cells)}
    adj: list[list[int]] = []
    for x, y, z in cells:
        adj.append([j for d in FACE_DIRS if (j := index.get((x + d[0], y + d[1], z + d[2]))) is not None])
    return adj


def articulation_points(adj: list[list[int]]) -> np.ndarray:
    """Boolean mask of articulation points (iterative Hopcroft-Tarjan, no recursion limit).

    disc[u]: DFS discovery time. low[u]: smallest discovery time reachable from u's
    subtree using at most one back edge. A non-root u is an articulation point if a
    child v has low[v] >= disc[u]. The root is one if it has more than one DFS child.
    """
    n = len(adj)
    disc = [-1] * n
    low = [0] * n
    parent = [-1] * n
    is_ap = np.zeros(n, dtype=bool)
    timer = 0
    for root in range(n):
        if disc[root] != -1:
            continue
        disc[root] = low[root] = timer
        timer += 1
        root_children = 0
        stack = [(root, iter(adj[root]))]
        while stack:
            u, it = stack[-1]
            descended = False
            for v in it:
                if disc[v] == -1:
                    parent[v] = u
                    disc[v] = low[v] = timer
                    timer += 1
                    if u == root:
                        root_children += 1
                    stack.append((v, iter(adj[v])))
                    descended = True
                    break
                if v != parent[u]:
                    low[u] = min(low[u], disc[v])
            if not descended:
                stack.pop()
                if stack:
                    p = stack[-1][0]
                    low[p] = min(low[p], low[u])
                    if p != root and low[u] >= disc[p]:
                        is_ap[p] = True
        if root_children > 1:
            is_ap[root] = True
    return is_ap


def detachable_mask(positions: np.ndarray) -> np.ndarray:
    """True for every cube the official connectivity rule allows to move (O(N) for all cubes)."""
    return ~articulation_points(face_adjacency(positions))

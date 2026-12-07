"""Conversion between a list of moves and the official chromosome format.

Official format (SpOC3 README, "Encoding"):

    x = [c0, m0, c1, m1, ..., cN, mN, -1]

* ``c_i`` = cube index (row in Initial_Config.npy), ``m_i`` = command 0..5.
* Evaluation stops at the first -1; the number of (cube, move) pairs before it
  is L(x), which the fitness penalises. Illegal commands still count in L(x).
"""

from __future__ import annotations

from typing import Iterable, Sequence

import numpy as np

Move = tuple[int, int]  # (cube_index, command)


def encode(moves: Iterable[Move]) -> np.ndarray:
    """Turn ``[(cube, cmd), ...]`` into the official 1-D int array ending in -1."""
    flat: list[int] = []
    for cube, cmd in moves:
        flat.append(int(cube))
        flat.append(int(cmd))
    flat.append(-1)
    return np.asarray(flat, dtype=np.int64)


def decode(chromosome: Sequence[int] | np.ndarray) -> list[Move]:
    """Return the (cube, cmd) pairs that the evaluator would actually read."""
    arr = np.asarray(chromosome)
    ends = np.flatnonzero(arr == -1)
    if ends.size == 0:
        raise ValueError("Chromosome has no -1 end marker.")
    n_cmds = int(ends[0]) // 2  # same rule as ProgrammableCubes.apply_chromosome
    return [(int(arr[2 * i]), int(arr[2 * i + 1])) for i in range(n_cmds)]


def num_commands(chromosome: Sequence[int] | np.ndarray) -> int:
    """L(x): number of commands the official evaluator counts."""
    return len(decode(chromosome))

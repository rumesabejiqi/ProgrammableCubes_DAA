"""Legal-move queries on an official ``ProgrammableCubes`` ensemble, without changing it.

ESA's ``apply_single_update_step`` checks a move and applies it in one go. Search
algorithms need to *ask* "is this move legal, and where would the cube land?"
many times before choosing one. ``probe`` answers that by calling the very same
official numba functions in the same order, but skips the update.

Command encoding (official): cmd = 2*axis + direction
    axis 0 = rotation around z (x-y plane), 1 = around x (y-z), 2 = around y (x-z)
    direction 0 = counter-clockwise, 1 = clockwise

``tests/test_moves.py`` checks that ``probe`` always agrees with the official
``apply_single_update_step``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from src.core.official import official_module

_off = official_module()

NUM_COMMANDS = 6


@dataclass(frozen=True)
class MoveResult:
    cube: int
    command: int
    new_position: tuple[int, int, int]
    kind: str  # "traversal" (straight, 1 cell) or "pivot" (diagonal, 2 axes change)


def can_detach(ensemble, cube: int) -> bool:
    """Connectivity rule: removing ``cube`` must not split the ensemble (official BFS check)."""
    return bool(_off.check_connectivity_of_cubes(ensemble.cube_neighbours, cube))


def probe(ensemble, cube: int, command: int, *, detachable: bool | None = None) -> MoveResult | None:
    """Return where ``cube`` would go under ``command``, or None if the move is illegal.

    ``detachable`` lets callers reuse one connectivity check for all six commands of a cube.
    """
    if detachable is None:
        detachable = can_detach(ensemble, cube)
    if not detachable:
        return None
    ms = ensemble.moveset
    axis, direction = divmod(command, 2)
    occupancy = _off.scan_surrounding(
        ensemble.cube_position[cube],
        ms.diffs_to_surrounding[axis],
        ensemble.cube_position[ensemble.cube_surroundings[cube]],
    )
    legal, which = _off.check_if_move_is_valid(
        direction, occupancy, ms.move_pattern_mapping, ms.move_patterns_occupied, ms.move_patterns_empty
    )
    if not legal:
        return None
    new_pos = ensemble.cube_position[cube] + np.asarray(ms.displacements[axis * ms.number_moves + which])
    kind = "traversal" if which < ms.split else "pivot"
    return MoveResult(cube, command, tuple(int(v) for v in new_pos), kind)


def legal_moves(ensemble, cubes=None) -> list[MoveResult]:
    """All legal (cube, command) moves in the current state, optionally for a subset of cubes."""
    ids = range(len(ensemble.cube_position)) if cubes is None else cubes
    out: list[MoveResult] = []
    for c in ids:
        if not can_detach(ensemble, c):
            continue
        for cmd in range(NUM_COMMANDS):
            r = probe(ensemble, c, cmd, detachable=True)
            if r is not None:
                out.append(r)
    return out

"""Thin adapter around ESA's official Programmable Cubes evaluator.

We never re-implement or modify ESA's code. This module only solves two practical
problems with using it from our own project:

1. ``programmable_cubes_UDP.py`` opens ``problems/<name>.json`` and ``data/<name>/...``
   with paths *relative to the current working directory*. It therefore only works
   when Python runs inside ``Challenge 3 Programmable Cubes/``. We temporarily
   change into that folder whenever the official code touches the disk.
2. The official ``fitness`` expects a NumPy integer array that contains ``-1``.
   We validate this before calling it, so mistakes fail with a clear message
   instead of an obscure IndexError.

Official source: https://github.com/esa/SpOC3 (GPL-3.0), (c) ESA Advanced Concepts Team.
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CHALLENGE_DIR = PROJECT_ROOT / "external" / "SpOC3" / "Challenge 3 Programmable Cubes"
PROBLEMS = ("ISS", "JWST", "Enterprise")


@contextlib.contextmanager
def _inside_challenge_dir() -> Iterator[None]:
    """Run a block with the working directory set to the official challenge folder."""
    if not CHALLENGE_DIR.is_dir():
        raise FileNotFoundError(
            f"Official ESA code not found at {CHALLENGE_DIR}.\n"
            "Clone it with: git clone --depth 1 https://github.com/esa/SpOC3.git external/SpOC3"
        )
    previous = os.getcwd()
    os.chdir(CHALLENGE_DIR)
    try:
        yield
    finally:
        os.chdir(previous)


def official_module():
    """ESA's ``programmable_cubes_UDP`` module (for its simulator and numba helpers)."""
    return _import_official()


def _import_official():
    """Import ESA's module from the challenge folder (it is not an installed package)."""
    if str(CHALLENGE_DIR) not in sys.path:
        sys.path.insert(0, str(CHALLENGE_DIR))
    import programmable_cubes_UDP as official  # noqa: PLC0415  (import on demand)

    return official


@dataclass(frozen=True)
class ProblemData:
    """Everything the official files define for one scenario."""

    name: str
    num_cubes: int
    num_cube_types: int
    max_cmds: int
    fitness_offset: float
    colours: tuple[str, ...]  # matplotlib colour per cube type (from the official JSON)
    initial_positions: np.ndarray  # shape (N, 3), int
    initial_types: np.ndarray  # shape (N,), int
    target_positions: np.ndarray  # shape (N, 3), int
    target_types: np.ndarray  # shape (N,), int


def load_problem_data(name: str) -> ProblemData:
    """Load the JSON settings and the four .npy arrays of a scenario."""
    if name not in PROBLEMS:
        raise ValueError(f"Unknown problem {name!r}; choose one of {PROBLEMS}")
    with _inside_challenge_dir():
        with open(f"problems/{name}.json", "r", encoding="utf-8") as fh:
            setup = json.load(fh)
        path = setup["path"]
        arrays = {
            key: np.load(f"{path}/{key}.npy", allow_pickle=False)
            for key in ("Initial_Config", "Initial_Cube_Types", "Target_Config", "Target_Cube_Types")
        }
    return ProblemData(
        name=name,
        num_cubes=int(setup["num_cubes"]),
        num_cube_types=int(setup["num_cube_types"]),
        max_cmds=int(setup["max_cmds"]),
        fitness_offset=float(setup["fitness_offset"]),
        colours=tuple(setup["colours"]),
        initial_positions=arrays["Initial_Config"],
        initial_types=arrays["Initial_Cube_Types"],
        target_positions=arrays["Target_Config"],
        target_types=arrays["Target_Cube_Types"],
    )


class OfficialEvaluator:
    """The official UDP, usable from any working directory.

    ``evaluate`` returns exactly the number the optimize.esa.int platform reports
    (lower is better, 0 = do nothing, -1 = theoretical best).
    """

    def __init__(self, name: str):
        self.data = load_problem_data(name)
        official = _import_official()
        with _inside_challenge_dir():
            self.udp = official.programmable_cubes_UDP(name)
        self._ProgrammableCubes = official.ProgrammableCubes

    @property
    def name(self) -> str:
        return self.data.name

    def validate(self, chromosome: np.ndarray) -> None:
        """Raise ValueError if the chromosome would be rejected or misread."""
        if not isinstance(chromosome, np.ndarray):
            raise ValueError("Chromosome must be a NumPy array (the official code uses np.where on it).")
        if chromosome.ndim != 1 or not np.issubdtype(chromosome.dtype, np.integer):
            raise ValueError("Chromosome must be a 1-D integer array.")
        ends = np.flatnonzero(chromosome == -1)
        if ends.size == 0:
            raise ValueError("Chromosome must contain -1 (end marker).")
        end = int(ends[0])
        if end % 2 != 0:
            raise ValueError(f"First -1 is at odd index {end}; it must replace a cube index.")
        n_cmds = end // 2
        if n_cmds > self.data.max_cmds:
            raise ValueError(f"{n_cmds} commands exceed max_cmds={self.data.max_cmds}.")
        cubes = chromosome[0:end:2]
        moves = chromosome[1:end:2]
        if cubes.size and (cubes.min() < 0 or cubes.max() >= self.data.num_cubes):
            raise ValueError("Cube index out of range [0, num_cubes-1].")
        if moves.size and (moves.min() < 0 or moves.max() > 5):
            raise ValueError("Move command out of range [0, 5].")

    def evaluate(self, chromosome: np.ndarray, verbose: bool = False) -> float:
        """Official fitness of a chromosome (validated first)."""
        self.validate(chromosome)
        with _inside_challenge_dir():
            return float(self.udp.fitness(chromosome, verbose=verbose)[0])

    def final_positions(self) -> np.ndarray:
        """Cube positions after the most recent ``evaluate`` call."""
        return np.array(self.udp.final_cube_positions)

    def new_ensemble(self, positions: np.ndarray | None = None):
        """A fresh official ``ProgrammableCubes`` simulator (default: initial configuration)."""
        start = self.data.initial_positions if positions is None else positions
        return self._ProgrammableCubes(np.array(start, copy=True))

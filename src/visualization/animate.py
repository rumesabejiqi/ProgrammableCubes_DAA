"""Animated GIF of an assembly, drawn from a verified Replay (Phase 9).

Each frame shows the configuration after some number of commands, in ESA's colours per cube type.
Empty target cells are drawn as faint "ghost" cells, so you can watch the target fill up. The cube
moved by the latest command has a red outline. The camera turns slowly so the 3D shape is readable.
Frames are sampled evenly over the command sequence (a GIF of every single command would be too large).
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.animation import FuncAnimation, PillowWriter  # noqa: E402

GHOST = "#f0a020"  # same colour as "target cell, still empty" in the status views


def _grid(cells: np.ndarray, lo: np.ndarray, shape: tuple) -> np.ndarray:
    g = np.zeros(shape, dtype=bool)
    if len(cells):
        idx = (np.asarray(cells) - lo).astype(int)
        g[idx[:, 0], idx[:, 1], idx[:, 2]] = True
    return g


def save_assembly_gif(replay, path: Path, frames: int = 140, fps: int = 12, hold: int = 18,
                      size: tuple[float, float] = (7.0, 6.0), dpi: int = 80, zoom: float = 1.3) -> Path:
    d = replay.data
    every = [replay.initial, d.target_positions] + [np.array([m[3] for m in replay.moves])]
    lo = np.vstack(every).min(axis=0)
    hi = np.vstack(every).max(axis=0)
    shape = tuple(int(v) for v in (hi - lo + 1))
    target = np.asarray(d.target_positions)
    types = np.asarray(d.initial_types)
    L, N = replay.num_commands, d.num_cubes

    steps = sorted(set(np.linspace(0, L, frames).round().astype(int).tolist()))
    sequence = steps + [L] * hold  # hold the final state for a moment
    fig = plt.figure(figsize=size)
    ax = fig.add_subplot(1, 1, 1, projection="3d")
    fig.subplots_adjust(left=0, right=1, bottom=0, top=0.94)
    state = {"pos": replay.initial.copy(), "step": 0}

    def draw(i: int):
        step = sequence[i]
        if step < state["step"]:  # GIF loops: start again from the beginning
            state["pos"], state["step"] = replay.initial.copy(), 0
        for cube, _, _, dst in replay.moves[state["step"]:step]:
            state["pos"][cube] = dst
        state["step"] = step
        pos = state["pos"]
        ax.cla()
        occupied = {tuple(p) for p in pos.tolist()}
        ghost = np.array([c for c in target.tolist() if tuple(c) not in occupied]).reshape(-1, 3)
        ax.voxels(_grid(ghost, lo, shape), facecolors=GHOST, linewidth=0, alpha=0.18)
        moved = replay.moves[step - 1][0] if step > 0 else None
        for t in range(d.num_cube_types):
            sel = (types == t)
            if moved is not None:
                sel = sel & (np.arange(N) != moved)
            ax.voxels(_grid(pos[sel], lo, shape), facecolors=d.colours[t], edgecolors="k", linewidth=0.15)
        if moved is not None:
            ax.voxels(_grid(pos[[moved]], lo, shape), facecolors=d.colours[types[moved]], edgecolors="red", linewidth=1.6)
        ax.set_box_aspect(shape, zoom=zoom)
        ax.set_axis_off()
        ax.view_init(elev=24, azim=-60 + 100 * i / len(sequence))
        ax.set_title(f"{d.name}   command {step:,}/{L:,}   correct {replay.correct[step]}/{N}   "
                     f"f = {replay.fitness_at(step):.4f}", fontsize=10)
        return []

    anim = FuncAnimation(fig, draw, frames=len(sequence), blit=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    anim.save(path, writer=PillowWriter(fps=fps), dpi=dpi)
    plt.close(fig)
    return path

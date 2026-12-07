"""3D voxel plots of cube configurations (matplotlib, saved to PNG).

Like ESA's ``udp.plot``, but it can draw several panels with shared axes, save
to disk without opening a window, and highlight which target cells are filled.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # render to files; no window needed
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from src.core.official import ProblemData  # noqa: E402


def _bounds(*position_sets: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    allpos = np.vstack(position_sets)
    return allpos.min(axis=0), allpos.max(axis=0)


def _draw(ax, groups: list[tuple[np.ndarray, str, float]], lo: np.ndarray, hi: np.ndarray, title: str) -> None:
    """Draw groups of cells as voxels. Each group = (positions, colour, alpha)."""
    shape = tuple(int(v) for v in (hi - lo + 1))
    for positions, colour, alpha in groups:
        if len(positions) == 0:
            continue
        grid = np.zeros(shape, dtype=bool)
        idx = (positions - lo).astype(int)
        grid[idx[:, 0], idx[:, 1], idx[:, 2]] = True
        ax.voxels(grid, facecolors=colour, edgecolors="k", linewidth=0.2, alpha=alpha)
    ax.set_title(title, fontsize=11)
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    ax.set_zlabel("z")
    ax.set_box_aspect(shape)


def save_initial_vs_target(data: ProblemData, path: Path) -> Path:
    """Two panels: initial and target configuration, coloured by cube type."""
    lo, hi = _bounds(data.initial_positions, data.target_positions)
    fig = plt.figure(figsize=(13, 6))
    for k, (pos, types, label) in enumerate(
        [(data.initial_positions, data.initial_types, "Initial"), (data.target_positions, data.target_types, "Target")]
    ):
        ax = fig.add_subplot(1, 2, k + 1, projection="3d")
        groups = [(pos[types == t], data.colours[t], 0.85) for t in range(data.num_cube_types)]
        _draw(ax, groups, lo, hi, f"{data.name} – {label} ({len(pos)} cubes)")
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


def save_start_overlap(data: ProblemData, correct_mask: np.ndarray, path: Path) -> Path:
    """Target cells: green = already filled by the right type at the start, red = still to fill."""
    lo, hi = _bounds(data.target_positions)
    fig = plt.figure(figsize=(7, 6))
    ax = fig.add_subplot(1, 1, 1, projection="3d")
    groups = [
        (data.target_positions[correct_mask], "limegreen", 0.9),
        (data.target_positions[~correct_mask], "tomato", 0.35),
    ]
    _draw(ax, groups, lo, hi, f"{data.name} – target cells correct at start: {int(correct_mask.sum())}/{len(correct_mask)}")
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


# ----- Phase 9: views of a verified replay (src/visualization/replay.py) ----------------------------
STATUS_COLOURS = {  # status colours are reserved for status; every one also has a text label in the legend
    "correct": "#2e9e5b",
    "wrong": "#d64545",
    "empty": "#f0a020",
    "outside": "#555555",
}
STATUS_LABELS = {
    "correct": "target cell, right type",
    "wrong": "target cell, wrong type",
    "empty": "target cell, still empty",
    "outside": "cube outside the target",
}


def _type_groups(data: ProblemData, positions: np.ndarray, types: np.ndarray, alpha: float = 0.9):
    return [(positions[types == t], data.colours[t], alpha) for t in range(data.num_cube_types)]


def save_start_result_target(replay, path: Path) -> Path:
    """Three panels with the same axes: start, MAPLE's result, target (coloured by cube type, ESA colours)."""
    d = replay.data
    lo, hi = _bounds(replay.initial, replay.final, d.target_positions)
    fig = plt.figure(figsize=(18, 6))
    panels = [
        (replay.initial, d.initial_types, f"Start: {replay.correct[0]}/{d.num_cubes} correct"),
        (replay.final, d.initial_types,
         f"MAPLE result: {replay.correct[-1]}/{d.num_cubes} correct, {replay.num_commands} commands"),
        (d.target_positions, d.target_types, f"Target ({d.num_cubes} cubes)"),
    ]
    for k, (pos, types, title) in enumerate(panels):
        ax = fig.add_subplot(1, 3, k + 1, projection="3d")
        _draw(ax, _type_groups(d, pos, types), lo, hi, title)
    fig.suptitle(f"{d.name}: best MAPLE solution, f = {replay.official_fitness:.4f} (ESA evaluator)", fontsize=13)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def save_result_status(replay, path: Path) -> Path:
    """Where the result differs from the target: correct / wrong type / empty target cells / cubes outside."""
    from matplotlib.patches import Patch  # noqa: PLC0415

    from src.visualization.replay import target_status  # noqa: PLC0415

    d = replay.data
    status = target_status(d, replay.final)
    lo, hi = _bounds(replay.final, d.target_positions)
    fig = plt.figure(figsize=(9, 7))
    ax = fig.add_subplot(1, 1, 1, projection="3d")
    alpha = {"correct": 0.12, "wrong": 0.95, "empty": 0.85, "outside": 0.9}
    groups = [(status[k], STATUS_COLOURS[k], alpha[k]) for k in ("correct", "empty", "wrong", "outside")]
    _draw(ax, groups, lo, hi, f"{d.name}: result vs target")
    handles = [Patch(facecolor=STATUS_COLOURS[k], edgecolor="k", label=f"{STATUS_LABELS[k]}: {len(status[k])}")
               for k in ("correct", "wrong", "empty", "outside")]
    ax.legend(handles=handles, loc="upper left", fontsize=9, frameon=False)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def save_status_slices(replay, path: Path, ncols: int = 6) -> Path:
    """One 2D map per z-layer: shows target cells hidden inside the 3D shape (e.g. unfilled interior cells)."""
    from matplotlib.colors import ListedColormap  # noqa: PLC0415
    from matplotlib.patches import Patch  # noqa: PLC0415

    from src.visualization.replay import target_status  # noqa: PLC0415

    d = replay.data
    status = target_status(d, replay.final)
    order = ["outside", "correct", "wrong", "empty"]  # codes 1..4; 0 = nothing
    lo, hi = _bounds(replay.final, d.target_positions)
    shape = tuple(int(v) for v in (hi - lo + 1))
    grid = np.zeros(shape, dtype=int)
    for code, key in enumerate(order, start=1):
        if len(status[key]):
            idx = status[key] - lo
            grid[idx[:, 0], idx[:, 1], idx[:, 2]] = code
    layers = [z for z in range(shape[2]) if grid[:, :, z].any()]
    nrows = -(-len(layers) // ncols)
    cmap = ListedColormap(["white"] + [STATUS_COLOURS[k] for k in order])
    fig, axes = plt.subplots(nrows, ncols, figsize=(2.3 * ncols, 2.3 * nrows + 0.8), squeeze=False)
    for ax in axes.flat:
        ax.axis("off")
    for ax, z in zip(axes.flat, layers):
        ax.imshow(grid[:, :, z].T, origin="lower", cmap=cmap, vmin=0, vmax=len(order), interpolation="nearest")
        n_empty = int((grid[:, :, z] == 4).sum())
        ax.set_title(f"z = {z + lo[2]}" + (f"  ({n_empty} empty)" if n_empty else ""), fontsize=8)
    handles = [Patch(facecolor=STATUS_COLOURS[k], edgecolor="k", label=f"{STATUS_LABELS[k]}: {len(status[k])}")
               for k in ("correct", "wrong", "empty", "outside")]
    fig.suptitle(f"{d.name}: result vs target, layer by layer (x right, y up)", y=0.995, fontsize=11)
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 0.965), ncol=4, fontsize=9, frameon=False)
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path

"""One fixed colour per algorithm, used by every chart in the project.

Colours follow the entity, never its rank: an algorithm keeps its colour in all
charts. Slots come from a categorical palette checked for colour-blind separation
(validate_palette.js: all checks pass for slots 1-4 on white). Slots 2-4 are below
3:1 contrast on white, so charts always label series directly or by title.
"""

ALGORITHM_COLOURS = {
    "random_walk": "#257de0",  # slot 1 blue
    "greedy": "#f47230",  # slot 2 orange
    "maple": "#00b894",  # slot 3 aqua
    "maple_deterministic": "#f2a600",  # slot 4 yellow
}

ALGORITHM_LABELS = {
    "random_walk": "Random legal walk",
    "greedy": "Greedy descent",
    "maple": "MAPLE (k = 3)",
    "maple_deterministic": "MAPLE deterministic (k = 1)",
}

INK = "#191919"
INK_SECONDARY = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
REFERENCE = "#9c9c9c"


def apply_axes_style(ax) -> None:
    """Recessive grid and axes, secondary ink for ticks."""
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(AXIS)
    ax.tick_params(colors=INK_SECONDARY, labelsize=9)
    ax.xaxis.label.set_color(INK_SECONDARY)
    ax.yaxis.label.set_color(INK_SECONDARY)
    ax.title.set_color(INK)

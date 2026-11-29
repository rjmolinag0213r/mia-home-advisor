"""Shared paths and chart style for the Part 4 scripts (Group 4 - MIA)."""
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
# MIA lives in the team's Final Project folder next to this one; override with MIA_PROJECT_DIR.
MIA_DIR = Path(os.environ.get("MIA_PROJECT_DIR", HERE.parent / "Final Project")).resolve()
OUT_DIR = HERE / "outputs"
FIG_DIR = HERE / "figures"
OUT_DIR.mkdir(exist_ok=True)
FIG_DIR.mkdir(exist_ok=True)

# Chart tokens (reference data-viz palette, light surface for a printed report)
SURFACE = "#ffffff"
TEXT = "#0b0b0b"
TEXT_2 = "#52514e"
GRID = "#e4e3df"
SERIES = ["#2a78d6", "#eb6834", "#1baf7a"]          # categorical slots 1-3
STATUS = {"PASS": "#0ca30c", "FLAG": "#fab219", "FAIL": "#d03b3b"}


def style_axes(ax):
    """Recessive grid and axes."""
    ax.set_facecolor(SURFACE)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(TEXT_2)
        ax.spines[side].set_linewidth(0.8)
    ax.tick_params(colors=TEXT_2, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)

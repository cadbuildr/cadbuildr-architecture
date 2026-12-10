"""Building grids and levels.

A :class:`Grid` is the set-out of a building: lettered axes along X
(``A``, ``B``, ``C``...) and numbered axes along Y (``1``, ``2``...), each at
a position in mm (any length input works: ``"12'"``, ``"3.6 m"``).
:class:`Levels` names floor elevations (``"L0"`` = 0, ``"Loft"`` = 2467).

:class:`GridDatum` is the grid as a part: no solid, one anchor per
intersection and level (``"B2"``, ``"B2@Loft"``), each carrying a
``GridNode`` interface (+Z up, X along the lettered axis), so footings and
columns are placed with ``connect(footing.interface("grid"), datum.interface("B2"))``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from cadbuildr.foundation import Part, make_anchor
from cadbuildr.architecture._library import part  # ids architecture.<sub>:<Class>

from .errors import GridError
from .interfaces import GridNode
from .units import length, preset

__all__ = ["Grid", "Levels", "GridDatum"]


def _axes(spec: Any, default_names: str, what: str) -> Dict[str, float]:
    if isinstance(spec, Mapping):
        out = {str(k): length(v, f"grid axis {k}") for k, v in spec.items()}
    else:
        raise GridError(f"{what} axes: expected {{name: position}}, got {spec!r}")
    if not out:
        raise GridError(f"{what} axes: at least one axis")
    pos = list(out.values())
    if any(b <= a for a, b in zip(pos, pos[1:])):
        raise GridError(f"{what} axes must increase: {out}")
    return out


@dataclass
class Grid:
    """Lettered axes along X, numbered axes along Y (positions in mm)."""

    x_axes: Dict[str, float]
    y_axes: Dict[str, float]

    def __post_init__(self) -> None:
        self.x_axes = _axes(self.x_axes, "ABCDEFGHJKLMNPQRSTUVWXYZ", "lettered")
        self.y_axes = _axes(self.y_axes, "123456789", "numbered")
        clash = set(self.x_axes) & set(self.y_axes)
        if clash:
            raise GridError(f"axis names used twice: {sorted(clash)}")

    @classmethod
    def from_spacings(
        cls,
        x: Sequence[Any],
        y: Sequence[Any],
        x_names: Optional[Sequence[str]] = None,
        y_names: Optional[Sequence[str]] = None,
    ) -> "Grid":
        """``Grid.from_spacings(x=["12'", "14'"], y=[6000])`` -> axes A B C / 1 2."""
        xs = [0.0]
        for i, s in enumerate(x):
            xs.append(xs[-1] + length(s, f"x spacing {i}"))
        ys = [0.0]
        for i, s in enumerate(y):
            ys.append(ys[-1] + length(s, f"y spacing {i}"))
        xn = list(x_names or "ABCDEFGHJKLMNPQRSTUVWXYZ")[: len(xs)]
        yn = list(y_names or [str(i + 1) for i in range(len(ys))])[: len(ys)]
        if len(xn) < len(xs) or len(yn) < len(ys):
            raise GridError("not enough axis names for the spacings")
        return cls(dict(zip(xn, xs)), dict(zip(yn, ys)))

    def x(self, axis: str) -> float:
        if axis not in self.x_axes:
            raise GridError(f"no lettered axis {axis!r} (axes: {list(self.x_axes)})")
        return self.x_axes[axis]

    def y(self, axis: str) -> float:
        if axis not in self.y_axes:
            raise GridError(f"no numbered axis {axis!r} (axes: {list(self.y_axes)})")
        return self.y_axes[axis]

    def point(self, node: str) -> Tuple[float, float]:
        """``grid.point("B2")`` -> (x, y)."""
        for xa in sorted(self.x_axes, key=len, reverse=True):
            if node.startswith(xa) and node[len(xa) :] in self.y_axes:
                return self.x(xa), self.y(node[len(xa) :])
        raise GridError(f"no grid node {node!r} (nodes like {self.nodes()[:4]})")

    def nodes(self) -> List[str]:
        return [f"{a}{b}" for a in self.x_axes for b in self.y_axes]

    def spacing(self, a: str, b: str) -> float:
        """Distance between two nodes (``grid.spacing("A1", "B1")``)."""
        (x0, y0), (x1, y1) = self.point(a), self.point(b)
        return ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5

    @property
    def extent(self) -> Tuple[float, float]:
        xs, ys = list(self.x_axes.values()), list(self.y_axes.values())
        return xs[-1] - xs[0], ys[-1] - ys[0]


@dataclass
class Levels:
    """Named floor elevations (mm). ``Levels({"L0": 0, "Loft": "8'1\\""})``."""

    elevations: Dict[str, float] = field(default_factory=lambda: {"L0": 0.0})

    def __post_init__(self) -> None:
        self.elevations = {
            str(k): length(v, f"level {k}") for k, v in self.elevations.items()
        }
        if not self.elevations:
            raise GridError("Levels: at least one level")

    def __getitem__(self, name: str) -> float:
        if name not in self.elevations:
            raise GridError(f"no level {name!r} (levels: {list(self.elevations)})")
        return self.elevations[name]

    def names(self) -> List[str]:
        return list(self.elevations)

    def height(self, lower: str, upper: str) -> float:
        """Floor-to-floor height between two levels."""
        return self[upper] - self[lower]


_SPEC = re.compile(r"^\s*$")


@part(
    category="Architecture/Grid",
    name="Grid datum",
    configurations={
        "3 x 2 bays, 4 m": preset(x_spacings="4000,4000,4000", y_spacings="4000,4000"),
        "2 x 1 bays, 12 ft": preset(x_spacings="12',12'", y_spacings="20'"),
    },
)
class GridDatum(Part):
    """A building grid as anchors: one ``GridNode`` per intersection and level.

    Args:
        x_spacings: comma-separated spacings of the lettered axes (any units).
        y_spacings: comma-separated spacings of the numbered axes.
        levels: comma-separated ``name=elevation`` pairs.

    Programmatic options: ``grid=Grid(...)``, ``level_set=Levels(...)``.
    """

    def __init__(
        self,
        x_spacings: str = "4000,4000",
        y_spacings: str = "6000",
        levels: str = "L0=0",
        **options: Any,
    ):
        unknown = set(options) - {"grid", "level_set"}
        if unknown:
            raise TypeError(
                f"GridDatum: unexpected keyword(s) {sorted(unknown)} (options: grid, level_set)"
            )
        grid, level_set = options.get("grid"), options.get("level_set")
        if grid is None:
            grid = Grid.from_spacings(
                [s for s in str(x_spacings).split(",") if s.strip()],
                [s for s in str(y_spacings).split(",") if s.strip()],
            )
        if level_set is None:
            pairs = {}
            for item in str(levels).split(","):
                if not item.strip():
                    continue
                if "=" not in item:
                    raise GridError(f"levels: expected name=elevation, got {item!r}")
                k, v = item.split("=", 1)
                pairs[k.strip()] = v.strip()
            level_set = Levels(pairs)
        object.__setattr__(self, "grid", grid)
        object.__setattr__(self, "levels", level_set)
        first = level_set.names()[0]
        for lvl in level_set.names():
            z = level_set[lvl]
            for node in grid.nodes():
                x, y = grid.point(node)
                name = node if lvl == first else f"{node}@{lvl}"
                a = self.add_anchor(make_anchor(name, (x, y, z)))
                self.add_interface(GridNode(node=node, level=lvl), a)

"""Prism builder shared by every architecture part.

Every solid in this library is a stack of prisms (a closed 2D profile on a
plane, extruded between two offsets) added or cut. :class:`ArchPart`
records each one as it is built, so a part knows its own volume and box
exactly (shoelace area of the same profile the kernel receives, times the
extrusion depth, minus cuts that lie inside material by construction)
without a kernel. Tests compare these numbers with hand-computed or
published values, and foundation's :func:`estimate_part_extents` checks the
box independently.
"""

from __future__ import annotations

import itertools
import math
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

from cadbuildr.foundation import (
    BoolParameter,
    Circle,
    Extrusion,
    Frame,
    Part,
    Plane,
    Point,
    Rectangle,
    RectangleRounded,
    Sketch,
    StringParameter,
)
from cadbuildr.foundation.math_utils import rotation_matrix_to_quaternion

from .standards import DENSITY

__all__ = [
    "ArchPart",
    "Shape",
    "poly",
    "rect",
    "rounded_rect",
    "circle",
    "arc_points",
    "polygon_area",
    "polygon_centroid",
]

_COUNTER = itertools.count()
Pt = Tuple[float, float]


class Shape:
    """A closed 2D profile: ``kind`` poly / rect / rrect / circle, its exact
    area and its outline points (for the box)."""

    def __init__(self, kind: str, data: Dict[str, Any], area: float, outline: List[Pt]):
        self.kind, self.data, self.area, self.outline = kind, data, float(area), outline

    def draw(self, sketch: Sketch) -> Any:
        d = self.data
        if self.kind == "poly":
            pts = d["pts"]
            sketch.pencil.move_to(float(pts[0][0]), float(pts[0][1]))
            for x, y in pts[1:]:
                sketch.pencil.line_to(float(x), float(y))
            return sketch.pencil.close()
        if self.kind == "rect":
            return Rectangle.from_center_and_sides(
                Point(sketch, d["cx"], d["cy"]), d["w"], d["h"]
            )
        if self.kind == "rrect":
            return RectangleRounded(
                Point(sketch, d["cx"], d["cy"]), w=d["w"], h=d["h"], radius=d["r"]
            )
        if self.kind == "circle":
            return Circle(Point(sketch, d["cx"], d["cy"]), d["r"])
        raise ValueError(self.kind)


def polygon_area(pts: Sequence[Pt]) -> float:
    """Signed shoelace area (positive counter-clockwise)."""
    a = 0.0
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        a += x0 * y1 - x1 * y0
    return a / 2.0


def polygon_centroid(pts: Sequence[Pt]) -> Pt:
    a = polygon_area(pts)
    cx = cy = 0.0
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        c = x0 * y1 - x1 * y0
        cx += (x0 + x1) * c
        cy += (y0 + y1) * c
    return cx / (6 * a), cy / (6 * a)


def _dedupe(pts: Sequence[Pt]) -> List[Pt]:
    out: List[Pt] = []
    for p in pts:
        p = (float(p[0]), float(p[1]))
        if not out or abs(out[-1][0] - p[0]) > 1e-9 or abs(out[-1][1] - p[1]) > 1e-9:
            out.append(p)
    if (
        len(out) > 1
        and abs(out[0][0] - out[-1][0]) < 1e-9
        and abs(out[0][1] - out[-1][1]) < 1e-9
    ):
        out.pop()
    return out


def poly(pts: Sequence[Pt]) -> Shape:
    pts = _dedupe(pts)
    if len(pts) < 3:
        raise ValueError("poly: needs at least 3 distinct points")
    area = abs(polygon_area(pts))
    if area < 1e-9:
        raise ValueError("poly: zero-area profile")
    return Shape("poly", {"pts": pts}, area, list(pts))


def rect(x0: float, y0: float, x1: float, y1: float) -> Shape:
    """Axis-aligned rectangle between two corners."""
    lo_x, hi_x = sorted((float(x0), float(x1)))
    lo_y, hi_y = sorted((float(y0), float(y1)))
    w, h = hi_x - lo_x, hi_y - lo_y
    if w <= 0 or h <= 0:
        raise ValueError(f"rect: empty rectangle {w} x {h}")
    return Shape(
        "rect",
        {"cx": (lo_x + hi_x) / 2, "cy": (lo_y + hi_y) / 2, "w": w, "h": h},
        w * h,
        [(lo_x, lo_y), (hi_x, lo_y), (hi_x, hi_y), (lo_x, hi_y)],
    )


def rounded_rect(x0: float, y0: float, x1: float, y1: float, r: float) -> Shape:
    """Rectangle with all four corners rounded by ``r`` (true arcs)."""
    s = rect(x0, y0, x1, y1)
    r = min(float(r), 0.5 * min(s.data["w"], s.data["h"]) - 1e-3)
    if r <= 0.05:
        return s
    d = dict(s.data, r=r)
    return Shape("rrect", d, s.area - (4.0 - math.pi) * r * r, s.outline)


def circle(cx: float, cy: float, r: float) -> Shape:
    r = float(r)
    return Shape(
        "circle",
        {"cx": float(cx), "cy": float(cy), "r": r},
        math.pi * r * r,
        [(cx - r, cy - r), (cx + r, cy - r), (cx + r, cy + r), (cx - r, cy + r)],
    )


def arc_points(
    cx: float, cy: float, r: float, a0: float, a1: float, n: int = 6
) -> List[Pt]:
    """``n`` + 1 points on an arc from ``a0`` to ``a1`` (degrees)."""
    out = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        out.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return out


def _plane(part: Part, origin, normal, x_dir) -> Tuple[Plane, np.ndarray]:
    z = np.asarray(normal, dtype=float)
    z = z / np.linalg.norm(z)
    x = np.asarray(x_dir, dtype=float)
    x = x - z * float(np.dot(x, z))
    if np.linalg.norm(x) < 1e-9:
        raise ValueError("plane: x_dir is parallel to the normal")
    x = x / np.linalg.norm(x)
    y = np.cross(z, x)
    rot = np.array([x, y, z]).T
    q = rotation_matrix_to_quaternion(rot)
    tag = f"arch_{next(_COUNTER)}"
    frame = Frame(
        top_frame=part.frame,
        name=StringParameter(value=f"frame_{tag}"),
        display=BoolParameter(value=False),
        position=[float(v) for v in origin],
        quaternion=[float(v) for v in q],
    )
    pl = Plane(
        frame=frame, name=StringParameter(value=tag), display=BoolParameter(value=False)
    )
    return pl, rot


class ArchPart(Part):
    """A part built from recorded prisms: knows ``volume`` (mm³), ``box``
    (lo, hi in its own frame), ``material`` and ``mass`` (kg)."""

    def _arch_init(self, material: str = "spf", label: str = "") -> None:
        object.__setattr__(self, "_arch_vol", 0.0)
        object.__setattr__(self, "_arch_pts", [])
        object.__setattr__(self, "_arch_material", material)
        object.__setattr__(self, "_arch_label", label)
        object.__setattr__(self, "_arch_report", {})

    # -- building ------------------------------------------------------- #
    def prism(
        self,
        shape: Shape,
        z0: float,
        z1: float,
        origin: Sequence[float] = (0.0, 0.0, 0.0),
        normal: Sequence[float] = (0.0, 0.0, 1.0),
        x_dir: Sequence[float] = (1.0, 0.0, 0.0),
        cut: bool = False,
    ) -> Extrusion:
        """Extrude ``shape`` (on the plane at ``origin``, +Z = ``normal``,
        sketch X = ``x_dir``) from ``z0`` to ``z1`` and add it (or cut)."""
        z0, z1 = float(z0), float(z1)
        if z1 <= z0:
            raise ValueError(f"prism: empty extrusion {z0} .. {z1}")
        pl, rot = _plane(self, origin, normal, x_dir)
        op = Extrusion(shape.draw(Sketch(pl)), z0, z1, cut=cut)
        self.add_operation(op)
        vol = shape.area * (z1 - z0)
        object.__setattr__(self, "_arch_vol", self._arch_vol + (-vol if cut else vol))
        if not cut:
            o = np.asarray(origin, dtype=float)
            for u, v in shape.outline:
                for w in (z0, z1):
                    self._arch_pts.append(o + rot @ np.array([u, v, w]))
        return op

    def box_prism(
        self, lo: Sequence[float], hi: Sequence[float], cut: bool = False
    ) -> Extrusion:
        """Axis-aligned box between corners ``lo`` and ``hi`` (part frame)."""
        return self.prism(rect(lo[0], lo[1], hi[0], hi[1]), lo[2], hi[2], cut=cut)

    # -- facts ---------------------------------------------------------- #
    @property
    def volume(self) -> float:
        """Solid volume, mm³ (from the recorded prisms)."""
        return float(self.__dict__.get("_arch_vol", 0.0))

    @property
    def box(self) -> Tuple[Tuple[float, float, float], Tuple[float, float, float]]:
        pts = np.asarray(self.__dict__.get("_arch_pts") or [[0.0, 0.0, 0.0]])
        lo, hi = pts.min(axis=0), pts.max(axis=0)
        return tuple(float(v) for v in lo), tuple(float(v) for v in hi)  # type: ignore[return-value]

    @property
    def size(self) -> Tuple[float, float, float]:
        lo, hi = self.box
        return tuple(h - l for l, h in zip(lo, hi))  # type: ignore[return-value]

    @property
    def material(self) -> str:
        return self.__dict__.get("_arch_material", "spf")

    @property
    def mass(self) -> float:
        """kg, from :data:`DENSITY`."""
        return self.volume * 1e-9 * DENSITY.get(self.material, 0.0)

    @property
    def report(self) -> Dict[str, Any]:
        """Facts the part computed while building (lengths, counts, code values)."""
        return self.__dict__.get("_arch_report", {})

    def _note(self, **facts: Any) -> None:
        self.__dict__.setdefault("_arch_report", {}).update(facts)

    def __bom__(self) -> Dict[str, Any]:
        """Common BOM-contract fields."""
        return {
            "procurement": (
                "buy"
                if self.material in ("steel", "glass", "aluminium", "pvc")
                else "make"
            ),
            "material": self.material,
            "volume_mm3": round(self.volume, 1),
            "mass_kg": round(self.mass, 3),
            "mass_source": "estimate",
            "extra": {
                k: v for k, v in self.report.items() if isinstance(v, (int, float, str))
            },
        }


def bbox_points(points: Iterable[Sequence[float]]) -> Tuple[np.ndarray, np.ndarray]:
    arr = np.asarray(list(points), dtype=float)
    return arr.min(axis=0), arr.max(axis=0)

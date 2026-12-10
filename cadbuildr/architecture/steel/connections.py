"""Bolt groups and fillet welds: layout + EN 1993-1-8 design checks (screening).

- :class:`BoltGroup`: a rectangular bolt pattern (rows x columns, pitch,
  gauge, edge distances) with the elastic method for eccentric shear: each
  bolt takes ``V/n`` plus the torsion share ``M·r/Σr²``.
- :func:`bolt_group_check`: worst bolt force vs EN 1993-1-8 Table 3.4 shear
  (``Fv,Rd = αv·fub·As/γM2``, shear plane through the thread) and bearing
  (``Fb,Rd = k1·αb·fu·d·t/γM2``, Table 3.4 ``αd`` / ``k1`` from the edge
  distances and spacings) with ``γM2 = 1.25``. Under an in-plane moment the
  bolt force is inclined, so bearing is taken as the smaller of the two
  orientations (force along the rows, or across them) — conservative.
- :func:`fillet_weld_check`: simplified method §4.5.3.3,
  ``Fw,Rd = a·fu/(√3·βw·γM2)`` per unit length, on a weld group of straight
  lines under shear + in-plane moment (elastic polar method).

Not checked: block tearing, prying, slip-resistant joints, tension in
bolts, combined shear + tension, net sections. Every report says so.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional, Sequence

from .standards import BOLT_SIZES, steel_grade

GAMMA_M2 = 1.25

# EN ISO 898-1 bolt classes: fub, fyb (MPa) and αv for shear through the thread.
BOLT_CLASSES = {
    "4.6": {"fub": 400.0, "fyb": 240.0, "alpha_v": 0.6},
    "5.6": {"fub": 500.0, "fyb": 300.0, "alpha_v": 0.6},
    "8.8": {"fub": 800.0, "fyb": 640.0, "alpha_v": 0.6},
    "10.9": {"fub": 1000.0, "fyb": 900.0, "alpha_v": 0.5},
}
# Tensile stress areas As (mm²), ISO 898-1.
STRESS_AREA = {"M12": 84.3, "M16": 157.0, "M20": 245.0, "M24": 353.0, "M30": 561.0}
# EN 1993-1-8 Table 4.1 correlation factor βw.
BETA_W = {"S235": 0.8, "S275": 0.85, "S355": 0.9, "A36": 0.8, "A992": 0.9, "A500C": 0.9}

SCOPE_NOTE = (
    "Screening only (EN 1993-1-8, gamma_M2 = 1.25): bolt shear through the thread and bearing, "
    "fillet welds by the simplified method; no block tearing, prying, slip, bolt tension or net-section checks."
)


@dataclass(frozen=True)
class BoltGroup:
    """``rows`` x ``cols`` bolts; ``pitch`` between rows (along the force),
    ``gauge`` between columns, ``e1`` / ``e2`` end / edge distances (mm)."""

    bolt: str = "M20"
    bolt_class: str = "8.8"
    rows: int = 3
    cols: int = 2
    pitch: float = 70.0
    gauge: float = 70.0
    e1: float = 40.0
    e2: float = 40.0

    def __post_init__(self) -> None:
        if self.bolt not in BOLT_SIZES:
            raise KeyError(
                f"BoltGroup: unknown bolt size '{self.bolt}' (known: {', '.join(BOLT_SIZES)})"
            )
        if self.bolt_class not in BOLT_CLASSES:
            raise KeyError(
                f"BoltGroup: unknown class '{self.bolt_class}' (known: {', '.join(BOLT_CLASSES)})"
            )
        if self.rows < 1 or self.cols < 1:
            raise ValueError("BoltGroup: rows and cols must be >= 1")
        d0 = BOLT_SIZES[self.bolt]["hole"]
        # EN 1993-1-8 Table 3.3 minimum spacings / distances
        if self.e1 < 1.2 * d0 or self.e2 < 1.2 * d0:
            raise ValueError(f"BoltGroup: e1/e2 below 1.2 d0 = {1.2 * d0:.1f} mm")
        if (self.rows > 1 and self.pitch < 2.2 * d0) or (
            self.cols > 1 and self.gauge < 2.4 * d0
        ):
            raise ValueError(
                f"BoltGroup: pitch >= 2.2 d0 ({2.2 * d0:.1f}) and gauge >= 2.4 d0 ({2.4 * d0:.1f}) mm"
            )

    @property
    def n(self) -> int:
        return self.rows * self.cols

    def positions(self) -> list[tuple[float, float]]:
        """Bolt centres about the group centroid: (u across, v along the force)."""
        u0 = (self.cols - 1) * self.gauge / 2
        v0 = (self.rows - 1) * self.pitch / 2
        return [
            (c * self.gauge - u0, r * self.pitch - v0)
            for r in range(self.rows)
            for c in range(self.cols)
        ]

    @property
    def width(self) -> float:
        return (self.cols - 1) * self.gauge + 2 * self.e2

    @property
    def height(self) -> float:
        return (self.rows - 1) * self.pitch + 2 * self.e1

    def bolt_forces(self, v: float, moment: float = 0.0, h: float = 0.0) -> list[float]:
        """Resultant force (N) on each bolt for a shear ``v`` along the rows
        (N), a horizontal shear ``h`` (N) and an in-plane moment about the
        centroid (N·mm) — elastic method."""
        pts = self.positions()
        r2 = sum(u * u + w * w for u, w in pts)
        out = []
        for u, w in pts:
            fu = h / self.n - (moment * w / r2 if r2 else 0.0)
            fv = v / self.n + (moment * u / r2 if r2 else 0.0)
            out.append(math.hypot(fu, fv))
        return out


@dataclass
class ConnectionCheck:
    title: str
    lines: list[str] = field(default_factory=list)
    utilization: float = 0.0

    @property
    def ok(self) -> bool:
        return self.utilization <= 1.0

    def to_text(self) -> str:
        return "\n".join(
            [
                self.title,
                *self.lines,
                f"Utilization {self.utilization:.2f}" + ("" if self.ok else "  FAIL"),
                SCOPE_NOTE,
            ]
        )


def bolt_group_check(
    group: BoltGroup,
    v: float,
    *,
    moment: float = 0.0,
    plate_t: float = 10.0,
    plate_grade: str = "S355",
    shear_planes: int = 1,
) -> ConnectionCheck:
    """Worst bolt (elastic method) vs shear and bearing resistance."""
    b = BOLT_CLASSES[group.bolt_class]
    d = BOLT_SIZES[group.bolt]["d"]
    d0 = BOLT_SIZES[group.bolt]["hole"]
    fu = steel_grade(plate_grade)["fu"]
    fv_rd = shear_planes * b["alpha_v"] * b["fub"] * STRESS_AREA[group.bolt] / GAMMA_M2

    def bearing(e1, e2, p1, p2, n1, n2):
        # n1: bolts in line with the force (rows), n2: across it
        alpha_d = min(e1 / (3 * d0), p1 / (3 * d0) - 0.25 if n1 > 1 else math.inf)
        alpha_b = min(alpha_d, b["fub"] / fu, 1.0)
        k1 = min(2.8 * e2 / d0 - 1.7, 1.4 * p2 / d0 - 1.7 if n2 > 1 else math.inf, 2.5)
        return k1 * alpha_b * fu * d * plate_t / GAMMA_M2, k1, alpha_b

    along = bearing(
        group.e1, group.e2, group.pitch, group.gauge, group.rows, group.cols
    )
    across = bearing(
        group.e2, group.e1, group.gauge, group.pitch, group.cols, group.rows
    )
    fb_rd, k1, alpha_b = along if moment == 0 else min(along, across)
    f_max = max(group.bolt_forces(v, moment))
    resist = min(fv_rd, fb_rd)
    return ConnectionCheck(
        title=f"Bolt group {group.rows}x{group.cols} {group.bolt} {group.bolt_class}, t = {plate_t:g} mm {plate_grade}",
        lines=[
            f"V = {v / 1e3:.1f} kN, M = {moment / 1e6:.2f} kNm -> worst bolt {f_max / 1e3:.1f} kN",
            f"Fv,Rd = {fv_rd / 1e3:.1f} kN ({shear_planes} plane(s)), Fb,Rd = {fb_rd / 1e3:.1f} kN "
            f"(k1 {k1:.2f}, alpha_b {alpha_b:.2f})",
        ],
        utilization=f_max / resist,
    )


@dataclass(frozen=True)
class WeldLine:
    """A straight fillet weld from ``start`` to ``end`` (mm, connection plane)."""

    start: tuple[float, float]
    end: tuple[float, float]

    @property
    def length(self) -> float:
        return math.dist(self.start, self.end)


def fillet_weld_check(
    lines: Sequence[WeldLine],
    throat: float,
    *,
    v: float = 0.0,
    h: float = 0.0,
    moment: float = 0.0,
    grade: str = "S355",
    about: Optional[tuple[float, float]] = None,
) -> ConnectionCheck:
    """Fillet weld group (throat ``a`` mm) under shears ``v`` (N, along +y),
    ``h`` (N, along +x) and an in-plane moment (N·mm) about ``about``
    (default: the group centroid) — simplified method, elastic polar
    distribution, sampled at the line ends."""
    if throat <= 0:
        raise ValueError("fillet_weld_check: throat must be > 0")
    if not lines:
        raise ValueError("fillet_weld_check: no weld lines")
    total = sum(w.length for w in lines)
    if about is None:
        cx = sum((w.start[0] + w.end[0]) / 2 * w.length for w in lines) / total
        cy = sum((w.start[1] + w.end[1]) / 2 * w.length for w in lines) / total
    else:
        cx, cy = about
    # polar moment of the lines (unit throat) about (cx, cy)
    ip = 0.0
    for w in lines:
        (x0, y0), (x1, y1) = w.start, w.end
        L = w.length
        mx, my = (x0 + x1) / 2 - cx, (y0 + y1) / 2 - cy
        ip += L**3 / 12 + L * (mx * mx + my * my)
    worst = 0.0
    for w in lines:
        for x, y in (w.start, w.end):
            rx, ry = x - cx, y - cy
            qx = h / total - (moment * ry / ip if ip else 0.0)
            qy = v / total + (moment * rx / ip if ip else 0.0)
            worst = max(worst, math.hypot(qx, qy))  # N/mm
    g = steel_grade(grade)
    beta = BETA_W.get(grade, 0.9)
    fw_rd = throat * g["fu"] / (math.sqrt(3) * beta * GAMMA_M2)  # N/mm
    return ConnectionCheck(
        title=f"Fillet weld a = {throat:g} mm, {len(lines)} line(s), {total:.0f} mm, {grade}",
        lines=[
            f"V = {v / 1e3:.1f} kN, H = {h / 1e3:.1f} kN, M = {moment / 1e6:.2f} kNm "
            f"-> worst {worst:.0f} N/mm",
            f"Fw,Rd = {fw_rd:.0f} N/mm (beta_w {beta})",
        ],
        utilization=worst / fw_rd,
    )

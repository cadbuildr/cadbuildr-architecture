"""Stairs to a code profile: ``Stair`` (straight or dog-leg, from
``codes.stair_steps``), ``Handrail`` and ``Guard``.

Frames (mm, Z up):

* ``Stair``: X along the climb of the first flight from its first riser,
  Y across (flight 1 centred on y = 0; a dog-leg's second flight beside it
  on +Y, climbing back along -X), z = 0 the floor. ``foot`` (``PlaneFace``,
  -Z) at the bottom of the first riser; ``handrail_<i>`` (``PlaneFace``,
  +Z, X along that flight's climb) at the start of each rail's flight.
* ``Handrail``: X along the climb, z = 0 the flight's floor at its first
  riser; the rail top runs ``height`` above the pitch line (nosings).
* ``Guard``: X along the edge it guards, Y across (centred), z = 0 the floor.
"""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

from cadbuildr.foundation import Part
from cadbuildr.foundation.library import Num, OneOf, part

from . import standards as std
from .codes import CODES, USES, FlightPlan, stair_steps
from .elements import box, face, prism_y


def flight_profile(
    n: int, r: float, g: float, dz: float, x0: float, z0: float, sign: float
) -> List[Tuple[float, float]]:
    """(x, z) outline of a flight of ``n`` risers from (x0, z0) climbing
    along ``sign`` X: nosings, then the soffit ``dz`` (vertical) under the
    pitch line. Counter-clockwise in the xz plane for either direction."""
    pts = [(0.0, 0.0)]
    for i in range(n - 1):
        pts += [(i * g, (i + 1) * r), ((i + 1) * g, (i + 1) * r)]
    run = (n - 1) * g
    pts += [(run, n * r), (run, n * r - dz), (dz * g / r, 0.0)]
    out = [(x0 + sign * x, z0 + z) for x, z in pts]
    return out if sign > 0 else out[::-1]


@part(
    category="Architecture",
    name="Stair",
    standard="Straight / dog-leg concrete stair to a code profile (IRC, IBC, ADK, DIN 18065)",
    configurations={
        "US house, 2.7 m": dict(rise=2700, code="IRC", use="house"),
        "US flats, 2.7 m (IBC)": dict(rise=2700, code="IBC", use="flats"),
        "UK flats, 2.7 m (dog-leg)": dict(rise=2700, code="UK", use="flats"),
        "DE flats, 2.7 m": dict(rise=2700, code="DE", use="flats"),
    },
)
class Stair(Part):
    """A concrete stair from z = 0 to ``rise`` laid out by
    ``codes.stair_steps(rise, code, use)``: the fewest risers within the
    code's maximum, the shortest compliant going, and a half landing
    (dog-leg: two flights side by side, the second climbing back) when the
    risers-per-flight or flight-rise cap is hit.

    Args:
        rise: floor-to-floor height.
        code: jurisdiction (``IBC``, ``IRC``, ``UK``, ``DE``).
        use: ``house`` (inside a dwelling), ``flats`` (common stair), ``public``.
        width: least flight width (raised to the code minimum).
        waist: slab thickness under the nosing line (and landing thickness).
    """

    def __init__(
        self,
        rise: Num(min=500, max=7000, step=10) = std.STOREY_HEIGHT,
        code: OneOf[CODES] = "IBC",
        use: OneOf[USES] = "house",
        width: Num(min=600, max=3000, step=10) = std.STAIR_WIDTH,
        waist: Num(min=100, max=300, step=10) = std.STAIR_WAIST,
        plan: Optional[FlightPlan] = None,
    ):
        fp = plan or stair_steps(float(rise), code, use, width=float(width))
        self.plan = fp
        n, r, g, w = fp.risers, fp.riser, fp.going, fp.width
        self.risers, self.riser, self.going, self.width = n, r, g, w
        dz = float(waist) / math.cos(math.atan2(r, g))
        self.soffit_drop = dz  # pitch line to soffit, vertical
        self.waist = float(waist)
        runs = fp.runs
        n1 = fp.flights[0]
        prism_y(self, flight_profile(n1, r, g, dz, 0.0, 0.0, 1.0), -w / 2, w / 2)
        i_ = std.HANDRAIL_INSET
        both = fp.handrails_per_flight == 2
        # rail seats: (x, rail-centre y, climb sign, z, run, risers)
        rails = [(0.0, -w / 2 + i_, 1.0, 0.0, runs[0], n1)]
        if both:
            rails.append((0.0, w / 2 - i_, 1.0, 0.0, runs[0], n1))
        if len(fp.flights) == 1:
            self.run = runs[0]
        else:
            n2 = fp.flights[1]
            z1 = n1 * r
            x1 = runs[0]  # half landing starts where flight 1 lands
            box(self, (x1, -w / 2, z1 - self.waist), (x1 + fp.mid_landing, 1.5 * w, z1))
            prism_y(self, flight_profile(n2, r, g, dz, x1, z1, -1.0), w / 2, 1.5 * w)
            self.run = x1 + fp.mid_landing  # plan length of the core
            rails.append((x1, 1.5 * w - i_, -1.0, z1, runs[1], n2))
            if both:
                rails.append((x1, w / 2 + i_, -1.0, z1, runs[1], n2))
        self.paint(std.CONCRETE)
        face(self, "foot", (0.0, 0.0, 0.0), z_axis=(0.0, 0.0, -1.0))
        self.rails: List[Tuple[str, float, int]] = []
        if fp.handrail_height is not None:
            for i, (x, y, sgn, z, run, k) in enumerate(rails, start=1):
                face(self, f"handrail_{i}", (x, y, z), x_axis=(sgn, 0.0, 0.0))
                self.rails.append((f"handrail_{i}", run, k))

    def headroom(self, storey_height: float, slab: float) -> float:
        """Least vertical clearance over the pitch line in a stack of these
        stairs ``storey_height`` apart: under the flight above (its soffit
        ``soffit_drop`` below its pitch line), under the half landing above,
        and under the upper slab edge at the first riser (derived)."""
        H = float(storey_height)
        return min(H - self.soffit_drop, H - self.waist, H - float(slab))


@part(
    category="Architecture",
    name="Handrail",
    standard="Stair handrail on the pitch line",
)
class Handrail(Part):
    """A rail ``height`` above the pitch line of a flight of ``risers``
    risers of ``riser`` x ``going``, from above the first nosing to above
    the landing nosing.

    Args:
        run: horizontal run of the flight.
        risers: risers in the flight.
        riser: riser height.
        height: rail top above the pitch line.
    """

    def __init__(
        self,
        run: Num(min=100, max=10000, step=10) = 3000.0,
        risers: Num(min=2, max=40, step=1, unit=None, integer=True) = 14,
        riser: Num(min=100, max=250, step=1) = 190.0,
        height: Num(min=700, max=1200, step=5) = 900.0,
    ):
        r, run, h, s = float(riser), float(run), float(height), std.HANDRAIL_SECTION
        n = int(risers)
        top0, top1 = r + h, n * r + h
        pts = [(0.0, top0 - s), (run, top1 - s), (run, top1), (0.0, top0)]
        prism_y(self, pts, -s / 2, s / 2)
        self.paint(std.FRAME)
        self.height = h
        face(self, "seat", (0.0, 0.0, 0.0), z_axis=(0.0, 0.0, -1.0))


@part(
    category="Architecture", name="Guard", standard="Guard / balustrade at a floor edge"
)
class Guard(Part):
    """A solid guard panel ``length`` long and ``height`` high (glass infill:
    no 100 mm / 4 in sphere passes [S2][S6]).

    Args:
        length: edge length.
        height: guard height above the floor (from the code profile).
    """

    def __init__(
        self,
        length: Num(min=100, max=20000, step=10) = 2000.0,
        height: Num(min=700, max=1500, step=5) = 1100.0,
    ):
        L, h, t = float(length), float(height), std.GUARD_PANEL
        box(self, (0.0, -t / 2, 0.0), (L, t / 2, h))
        self.paint(std.GLAZING)
        self.length, self.height = L, h
        face(self, "seat", (0.0, 0.0, 0.0), z_axis=(0.0, 0.0, -1.0))


__all__ = ["Guard", "Handrail", "Stair", "flight_profile"]

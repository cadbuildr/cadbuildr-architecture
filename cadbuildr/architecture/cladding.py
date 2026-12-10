"""Sheet-metal envelope parts: trapezoidal profiled sheet, ridge capping,
half-round eaves gutter and round downpipe (sources
[S138]-[S142]).

Every part is drawn in its own frame and placed with ``Assembly.ground(part,
at=..., z_axis=..., x_axis=...)``:

* ``TrapezoidalSheet``: X across the ribs (cover width, centred), Y along
  the ribs (the sheet length, from y = 0), Z out of the sheet (the ribs
  stand up to ``profile.height``; z = 0 the underside of the pans). ``bed``
  (``PlaneFace``, -Z) at the centre of the lower edge.
* ``RidgeCap``: X along the ridge from x = 0, the cap's apex on z = 0.
* ``HalfRoundGutter``: X along the gutter from x = 0, the gutter's back
  edge (against the fascia) on y = 0, the bead top on z = 0, open to +Z.
* ``Downpipe``: vertical, its top centre at the origin, running down -Z.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Optional, Sequence, Tuple

from cadbuildr.foundation import Circle, Extrusion, Part, Point, Sketch
from cadbuildr.foundation.library import Num, OneOf, part

from . import standards as std
from .elements import ArchitectureError, face, polygon, prism_y


@dataclass(frozen=True)
class SheetProfile:
    """A trapezoidal (box-rib) roof / wall sheet profile, mm.

    ``pitch`` rib centres; ``crest`` top flat of a rib; ``trough`` flat pan
    between ribs; ``height`` rib height; ``cover`` effective width of one
    sheet; ``gauge`` nominal steel thickness. Values marked in ``estimated``
    are not printed by the maker and are a named estimate."""

    name: str
    cover: float
    height: float
    pitch: float
    crest: float
    trough: float
    gauge: float
    source: str
    estimated: Tuple[str, ...] = ()

    def __post_init__(self):
        if self.crest + self.trough >= self.pitch:
            raise ArchitectureError(
                f"{self.name}: crest + trough ({self.crest + self.trough:g}) must "
                f"leave room for the rib webs inside the {self.pitch:g} pitch"
            )

    @property
    def web(self) -> float:
        """Horizontal run of one rib web (derived)."""
        return (self.pitch - self.crest - self.trough) / 2


# Falk 1000/32 TR roof: cover 1000, height 32, 6 ribs at 166.7, 0.55 / 0.63
# gauge [S138]. Crest / trough are not printed: 30 / 90 estimated from the
# drawing's proportions.
FALK_1000_32 = SheetProfile(
    "Falk 1000/32 TR", 1000.0, 32.0, 1000.0 / 6, 30.0, 90.0, 0.63,
    "Falk 1000/32 TR data [S138]", ("crest", "trough"),
)  # fmt: skip
# Lysaght Spandek: cover 700, rib 24, 0.42 / 0.48 BMT; 4 ribs per sheet
# give the 175 pitch (derived) [S139]. Crest / pan widths not printed.
LYSAGHT_SPANDEK = SheetProfile(
    "Lysaght Spandek", 700.0, 24.0, 175.0, 40.0, 95.0, 0.48,
    "Lysaght Spandek guide [S139]", ("crest", "trough"),
)  # fmt: skip
# Lindab LTP45: cover 900, 0.5 / 0.6 / 0.7 gauge; drawing callouts 180
# (pitch) / 47 / 77 / 43 read as crest / trough / height (labels not
# printed, so read as an estimate) [S140]
LINDAB_LTP45 = SheetProfile(
    "Lindab LTP45", 900.0, 43.0, 180.0, 47.0, 77.0, 0.6,
    "Lindab LTP45 data sheet [S140]", ("crest", "trough", "height"),
)  # fmt: skip
SHEET_PROFILES: Dict[str, SheetProfile] = {
    p.name: p for p in (FALK_1000_32, LYSAGHT_SPANDEK, LINDAB_LTP45)
}
PROFILE_NAMES = tuple(SHEET_PROFILES)
DEFAULT_PROFILE = FALK_1000_32.name

# Ridge flashing 200 x 200 legs, 130 deg internal angle (Cladco) [S141]
RIDGE_LEG = 200.0
RIDGE_ANGLE = 130.0
# Lindab Rainline half-round gutters: outer width 123 (R125) / 155 (R150),
# 17 bead; round downpipes 75 / 87 / 100 [S142]
GUTTERS = {"R125": 123.0, "R150": 155.0}
GUTTER_BEAD = 17.0
DOWNPIPES = (75.0, 87.0, 100.0)
FLASHING = 0.7  # flashing / gutter sheet thickness drawn (not a product value)
CLADDING_COLOR = "#7d8a87"  # goosewing-grey-like coated steel (viewer only)
FLASHING_COLOR = "#4f5558"
GUTTER_COLOR = "#3b3f42"


def sheet_profile(name) -> SheetProfile:
    if isinstance(name, SheetProfile):
        return name
    if name not in SHEET_PROFILES:
        raise ArchitectureError(
            f"sheet profile must be one of {PROFILE_NAMES}, got {name!r}"
        )
    return SHEET_PROFILES[name]


def profile_points(p: SheetProfile, width: float, x0: float = 0.0):
    """(x, z) outline of the profiled sheet ``width`` wide from ``x0``: the
    outer (top) skin left to right, then the inner skin back, ``gauge``
    thick (drawn at least 1 mm so it meshes). Ribs are laid out from the
    left edge, pan first, half a trough at each end of a whole period."""
    t = max(p.gauge, 1.0)
    w, h = p.web, p.height
    top = [(0.0, 0.0)]
    x = p.trough / 2
    top.append((x, 0.0))
    while x + 2 * w + p.crest <= width + 1e-6:
        for dx, z in ((w, h), (p.crest, h), (w, 0.0)):
            x += dx
            top.append((x, z))
        if x + p.trough <= width + 1e-6:
            x += p.trough
            top.append((x, 0.0))
        else:
            break
    if width - top[-1][0] > 1e-6:
        top.append((width, top[-1][1]))
    bottom = [(u, z - t) for u, z in reversed(top)]
    return [(x0 + u, z) for u, z in top + bottom]


@part(
    category="Architecture",
    name="Trapezoidal sheet",
    standard="Profiled steel roof / wall sheet (Falk 1000/32, Lysaght Spandek, Lindab LTP45)",
    configurations={
        "Falk 1000/32 x 6 m": dict(profile="Falk 1000/32 TR", width=1000, length=6000),
        "Spandek 700 x 3 m": dict(profile="Lysaght Spandek", width=700, length=3000),
    },
)
class TrapezoidalSheet(Part):
    """A run of trapezoidal profiled sheet ``width`` across the ribs and
    ``length`` along them. ``width`` may span several sheets (one solid,
    side laps not drawn). Rectangular ``openings`` (x0, y0, x1, y1) and a
    raking ``top`` edge (a polyline of (x, y) points from the left edge to
    the right edge) are cut out, e.g. a gable end.

    Args:
        profile: a ``SHEET_PROFILES`` name.
        width: across the ribs (multiple of nothing in particular: the last
            rib is trimmed where the run ends).
        length: along the ribs.
        color: coating colour (viewer only).
    """

    def __init__(
        self,
        profile: OneOf[PROFILE_NAMES] = DEFAULT_PROFILE,
        width: Num(min=100, max=60000, step=10) = 1000.0,
        length: Num(min=100, max=30000, step=10) = 3000.0,
        openings: Optional[Sequence[Tuple[float, float, float, float]]] = None,
        top: Optional[Sequence[Tuple[float, float]]] = None,
        color: str = CLADDING_COLOR,
    ):
        p = sheet_profile(profile)
        W, L = float(width), float(length)
        self.profile, self.width, self.length = p, W, L
        # the profile is drawn in the xz plane and extruded along +Y
        prism_y(self, profile_points(p, W, -W / 2), 0.0, L)
        zlo, zhi = -5.0, p.height + 5.0
        for x0, y0, x1, y1 in openings or ():
            sk = Sketch(self.xy())
            pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
            self.add_operation(Extrusion(polygon(sk, pts), zhi, zlo, cut=True))
        if top:
            pts = [(float(x), float(y)) for x, y in top]
            pts[0] = (min(pts[0][0], -W / 2) - 1.0, pts[0][1])
            pts[-1] = (max(pts[-1][0], W / 2) + 1.0, pts[-1][1])
            big = max(y for _, y in pts) + 1000.0
            cut = pts + [(pts[-1][0], big), (pts[0][0], big)]
            sk = Sketch(self.xy())
            self.add_operation(Extrusion(polygon(sk, cut), zhi, zlo, cut=True))
        self.paint(color)
        face(self, "bed", (0.0, 0.0, -max(p.gauge, 1.0)), z_axis=(0.0, 0.0, -1.0))

    @property
    def ribs(self) -> int:
        return int(self.width // self.profile.pitch)


@part(
    category="Architecture",
    name="Ridge cap",
    standard="Ridge flashing 200 x 200, 130 deg (Cladco)",
)
class RidgeCap(Part):
    """A two-legged ridge flashing ``length`` long, legs ``leg`` wide down
    each roof slope at ``angle`` between them (internal).

    Args:
        length: along the ridge.
        leg: girth of each leg.
        angle: internal angle between the legs (180 - 2 x roof pitch fits
            the roof exactly).
    """

    def __init__(
        self,
        length: Num(min=100, max=60000, step=10) = 3000.0,
        leg: Num(min=50, max=400, step=5) = RIDGE_LEG,
        angle: Num(min=90, max=179, step=1, unit="deg") = RIDGE_ANGLE,
        color: str = FLASHING_COLOR,
    ):
        a = math.radians((180.0 - float(angle)) / 2)  # leg slope
        dy, dz = float(leg) * math.cos(a), float(leg) * math.sin(a)
        t = 2.0
        pts = [(-dy, -dz), (0.0, 0.0), (dy, -dz), (dy, -dz - t), (0.0, -t),
               (-dy, -dz - t)]  # fmt: skip
        # (y, z) profile on the yz plane, extruded along +X
        sk = Sketch(self.yz())
        self.add_operation(Extrusion(polygon(sk, pts), float(length)))
        self.paint(color)
        self.length = float(length)
        face(self, "apex", (0.0, 0.0, -t), z_axis=(0.0, 0.0, -1.0))


def _arc(cx, cz, r, a0, a1, n):
    return [
        (cx + r * math.cos(a0 + (a1 - a0) * i / n), cz + r * math.sin(a0 + (a1 - a0) * i / n))
        for i in range(n + 1)
    ]  # fmt: skip


@part(
    category="Architecture",
    name="Half-round gutter",
    standard="Lindab Rainline R125 / R150 half-round gutter",
)
class HalfRoundGutter(Part):
    """Half-round eaves gutter with its front bead (Lindab Rainline
    ``R125`` / ``R150``) ``length`` long.

    Args:
        size: ``R125`` (123 wide) or ``R150`` (155 wide).
        length: along the eaves.
    """

    def __init__(
        self,
        size: OneOf[tuple(GUTTERS)] = "R125",
        length: Num(min=100, max=60000, step=10) = 6000.0,
        color: str = GUTTER_COLOR,
    ):
        w = GUTTERS[size]
        r = (w - GUTTER_BEAD) / 2
        t = 1.5
        cy = r  # back edge on y = 0, opening up
        outer = _arc(cy, 0.0, r, math.pi, 2 * math.pi, 10)
        inner = _arc(cy, 0.0, r - t, 2 * math.pi, math.pi, 10)
        # the front bead drawn as a flat lip GUTTER_BEAD wide (rolled in reality)
        lip = [(2 * r + GUTTER_BEAD, 0.0), (2 * r + GUTTER_BEAD, 6.0), (2 * r - t, 6.0)]
        pts = outer + lip + inner
        sk = Sketch(self.yz())
        self.add_operation(Extrusion(polygon(sk, pts), float(length)))
        self.paint(color)
        self.size, self.width, self.length = size, w, float(length)
        self.outlet = (r, -r)  # (y, z) of the sole centre
        face(self, "back", (0.0, 0.0, 0.0), z_axis=(0.0, -1.0, 0.0))


@part(
    category="Architecture",
    name="Downpipe",
    standard="Lindab Rainline round downpipe 75 / 87 / 100",
)
class Downpipe(Part):
    """Round downpipe ``diameter`` from its top (z = 0) down ``length``,
    with a shoe kick-out at the foot.

    Args:
        diameter: 75, 87 or 100 (Lindab Rainline).
        length: top to foot.
    """

    def __init__(
        self,
        diameter: OneOf[DOWNPIPES] = 87.0,
        length: Num(min=200, max=30000, step=10) = 3000.0,
        color: str = GUTTER_COLOR,
    ):
        d, L = float(diameter), float(length)
        s = Sketch(self.xy())
        self.add_operation(Extrusion(Circle(Point(s, 0.0, 0.0), d / 2), 0.0, -L))
        s2 = Sketch(self.xy())
        self.add_operation(
            Extrusion(Circle(Point(s2, 0.0, 0.0), d / 2 - 1.5), 1.0, -L - 1.0, cut=True)
        )
        # brackets every ~2 m (rings 10 mm proud)
        n = max(1, int(L // 2000))
        for k in range(1, n + 1):
            z = -k * L / (n + 1)
            sb = Sketch(self.xy())
            self.add_operation(
                Extrusion(Circle(Point(sb, 0.0, 0.0), d / 2 + 6.0), z + 15.0, z - 15.0)
            )
        self.paint(color)
        self.diameter, self.length = d, L
        face(self, "top", (0.0, 0.0, 0.0))


__all__ = [
    "CLADDING_COLOR",
    "DEFAULT_PROFILE",
    "DOWNPIPES",
    "Downpipe",
    "FALK_1000_32",
    "GUTTERS",
    "HalfRoundGutter",
    "LINDAB_LTP45",
    "LYSAGHT_SPANDEK",
    "PROFILE_NAMES",
    "RIDGE_ANGLE",
    "RIDGE_LEG",
    "RidgeCap",
    "SHEET_PROFILES",
    "SheetProfile",
    "TrapezoidalSheet",
    "profile_points",
    "sheet_profile",
]

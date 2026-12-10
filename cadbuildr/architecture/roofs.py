"""Roof coverings and their minimum pitch, and the hip, mansard, butterfly
and flat roofs (gable and skillion are in ``elements.py``).

Same frame as the other roofs: the building frame centred on the
footprint, z = 0 the wall plate (top of the walls), ``bearing``
(``PlaneFace``, -Z) at the south wall's start. Every pitched roof passes
``heel`` above the plate at the outer face of its eaves walls.

A hipped slope is a slab prism cut square to the plan at the hip line:
with equal pitches and overhangs the top and underside of two neighbouring
slopes meet at the same height on the plan diagonal, so two prisms (the
long slopes, the hip ends) cut vertically on the diagonals join exactly.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from cadbuildr.foundation import Extrusion, Part, Sketch

from . import standards as std
from .codes import CodeError, Finding, resolve_code
from .elements import ArchitectureError, box, face, polygon, prism_x, prism_y

# --------------------------------------------------------------------------- #
# Coverings
# --------------------------------------------------------------------------- #


def slope_deg(rise: float, run: float = 12.0) -> float:
    """A US slope ``rise:run`` in degrees (derived)."""
    return math.degrees(math.atan(rise / run))


@dataclass(frozen=True)
class CoveringRule:
    """Minimum pitch of a covering in one region (degrees) and its source."""

    min_pitch: float
    source: str


# region -> rule; "US" for IBC / IRC, "UK", "DE". A covering with no row
# for the building's region falls back to the US row (IRC R905, the only
# code-text table in the sources) and says so in the finding.
COVERINGS: Dict[str, Dict[str, CoveringRule]] = {
    # IRC R905 [S110]: 4:12 (2:12 only with double underlayment)
    "asphalt_shingles": {"US": CoveringRule(slope_deg(4), "IRC R905 4:12 [S110]")},
    "plain_tile": {
        "US": CoveringRule(slope_deg(2.5), "IRC R905 tile 2.5:12 [S110]"),
        "UK": CoveringRule(35.0, "NHBC 7.2.19 plain tile 35 deg [S112][S113]"),
    },
    "interlocking_tile": {
        "US": CoveringRule(slope_deg(2.5), "IRC R905 tile 2.5:12 [S110]"),
        # the lowest product in the BMI range; most need more [S114]
        "UK": CoveringRule(12.5, "BMI low-pitch interlocking tile 12.5 deg [S114]"),
    },
    "slate": {
        "US": CoveringRule(slope_deg(4), "IRC R905 slate 4:12 [S110]"),
        "UK": CoveringRule(20.0, "BS 5534 20 deg (forum quote, unverified) [S115]"),
        "DE": CoveringRule(12.0, "rectangular double cover, min 12 deg [S119]"),
    },
    "wood_shakes": {"US": CoveringRule(slope_deg(4), "IRC R905 4:12 [S110]")},
    "wood_shingles": {"US": CoveringRule(slope_deg(3), "IRC R905 3:12 [S110]")},
    "metal_shingles": {"US": CoveringRule(slope_deg(3), "IRC R905 3:12 [S110]")},
    "lapped_metal": {"US": CoveringRule(slope_deg(3), "IRC R905 3:12 [S110]")},
    "standing_seam": {
        "US": CoveringRule(slope_deg(0.25), "IRC R905 1/4:12 [S110][S111]"),
        "UK": CoveringRule(1.0, "standing seam down to 1 deg [S122]"),
        "DE": CoveringRule(1.0, "standing seam down to 1 deg [S122]"),
    },
    "trapezoidal_sheeting": {
        "UK": CoveringRule(4.0, "exposed-fastener sheeting ~4 deg [S122]"),
        "DE": CoveringRule(4.0, "exposed-fastener sheeting ~4 deg [S122]"),
    },
    "membrane": {
        "US": CoveringRule(slope_deg(0.25), "IRC R905 membranes 1/4:12 [S110]"),
        # BS 6229: finished fall >= 1:80 [S116][S117][S118]
        "UK": CoveringRule(math.degrees(math.atan(1 / 80)), "BS 6229 fall 1:80 [S116]"),
    },
}
COVERING_NAMES = tuple(COVERINGS)
# Viewer colour per covering family.
COVERING_COLORS = {
    "asphalt_shingles": "#4a4a4e",
    "plain_tile": std.ROOF_TILE,
    "interlocking_tile": std.ROOF_TILE,
    "slate": "#3f4650",
    "wood_shakes": std.TIMBER,
    "wood_shingles": std.TIMBER,
    "metal_shingles": std.METAL_ROOF,
    "lapped_metal": std.METAL_ROOF,
    "standing_seam": std.METAL_ROOF,
    "trapezoidal_sheeting": std.METAL_ROOF,
    "membrane": "#33373b",
}
# Default covering per roof shape: tile for the steep shapes (the 35 deg
# gable default is the UK plain-tile minimum), standing seam for the low
# monopitch / butterfly, slate on a mansard, a membrane on a flat roof.
DEFAULT_COVERING = {
    "gable": "plain_tile",
    "hip": "plain_tile",
    "mansard": "slate",
    "skillion": "standing_seam",
    "butterfly": "standing_seam",
    "flat": "membrane",
}


def _region(code: Optional[str]) -> str:
    c = resolve_code(code)
    return {"IBC": "US", "IRC": "US"}.get(c, c)


def covering_rule(covering: str, code: Optional[str] = None) -> CoveringRule:
    """The minimum-pitch rule of ``covering`` for the code's region (US
    rows for IBC / IRC). No row for the region: the US (IRC R905) row,
    labelled as such; no row at all: ``CodeError``."""
    if covering not in COVERINGS:
        raise ArchitectureError(
            f"covering must be one of {COVERING_NAMES}, got {covering!r}"
        )
    rows, reg = COVERINGS[covering], _region(code)
    if reg in rows:
        return rows[reg]
    if "US" in rows:
        r = rows["US"]
        return CoveringRule(r.min_pitch, f"{r.source}; no {reg} row, US rule used")
    raise CodeError(
        f"no sourced minimum pitch for {covering} in {reg} or the US: "
        "pick another covering"
    )


def check_covering(
    covering: str, pitch: float, code: Optional[str] = None, what: str = "roof"
) -> Finding:
    r = covering_rule(covering, code)
    return Finding(
        f"{what} pitch vs {covering}",
        float(pitch),
        f">= {r.min_pitch:.2f} deg",
        float(pitch) >= r.min_pitch - 1e-6,
        r.source,
    )


# --------------------------------------------------------------------------- #
# Flat roof falls and parapets
# --------------------------------------------------------------------------- #

# BS 6229: design fall 1:40 so the finished fall stays >= 1:80 [S116][S117]
DESIGN_FALL = 1.0 / 40.0
MIN_FINISHED_FALL = 1.0 / 80.0
# Guard heights at roof edges people reach (ADK Table 3.1 1100 [S2],
# IBC 1015.3 42 in [S5]); a parapet lower than this is not a guard.
ROOF_EDGE_GUARD = {"UK": 1100.0, "IBC": 42 * 25.4, "IRC": None, "DE": None}


def _plan_cut(part: Part, pts: Sequence[Tuple[float, float]], z0: float, z1: float):
    """Cut a vertical prism (plan polygon ``pts``) from ``z0`` to ``z1``."""
    sk = Sketch(part.xy())
    part.add_operation(Extrusion(polygon(sk, pts), float(z1), float(z0), cut=True))


def _slope_profile(half: float, o: float, k: float, h0: float, tv: float, top=None):
    """(u, z) gable profile across a span ``2 half``: eaves at u = ±(half +
    o), rising at slope ``k`` from ``h0`` over the outer wall face."""
    ue = half + o
    ze = h0 - o * k
    ridge = h0 + half * k
    pts = [
        (-ue, ze),
        (0.0, ridge),
        (ue, ze),
        (ue, ze + tv),
        (0.0, ridge + tv),
        (-ue, ze + tv),
    ]
    return pts, ridge


class _HipPart(Part):
    """One half of a hipped shell: the two long slopes (``ends=False``,
    a gable prism along X cut on the hip diagonals) or the two hip ends
    (``ends=True``, a gable prism along Y keeping only the end triangles).
    ``top``: cut the shell flat at this height (a mansard's lower slopes)."""

    def __init__(self, W, D, pitch, o, t, h0, color, ends, top=None, bearing=None):
        k = math.tan(math.radians(pitch))
        tv = t / math.cos(math.radians(pitch))
        hx, hy = W / 2.0, D / 2.0
        m = 2.0 * (o + t + 1000.0)  # margin past the eaves for the cuts
        r = hx - hy  # ridge half-length (hip ends meet the ridge here)
        zlo, zhi = h0 - (o + m) * k - 10 * tv, h0 + (max(hx, hy) + m) * k + 10 * tv
        if not ends:
            pts, _ = _slope_profile(hy, o, k, h0, tv)
            prism_x(self, pts, -hx - o, hx + o)
            for s in (-1.0, 1.0):  # remove the hip-end triangles
                tri = [
                    (s * r, 0.0),
                    (s * (hx + o + m), -(hy + o + m)),
                    (s * (hx + o + m), hy + o + m),
                ]
                _plan_cut(self, tri, zlo, zhi)
        else:
            pts, _ = _slope_profile(hx, o, k, h0, tv)
            prism_y(self, pts, -hy - o, hy + o)
            mid = [
                (-(hx + o + m), -(hy + o + m)),
                (hx + o + m, -(hy + o + m)),
                (r, 0.0),
                (hx + o + m, hy + o + m),
                (-(hx + o + m), hy + o + m),
                (-r, 0.0),
            ]
            _plan_cut(self, mid, zlo, zhi)
        if top is not None:
            big = hx + hy + 2 * (o + m)
            box(self, (-big, -big, top), (big, big, zhi + 1.0), cut=True)
        self.paint(color)
        bx, by = bearing if bearing is not None else (-hx, -hy)
        face(self, "bearing", (bx, by, 0.0), z_axis=(0.0, 0.0, -1.0))


class HipRoof(_HipPart):
    """A hipped roof: the two long slopes rising from the south and north
    walls to a ridge along X, cut on the hip diagonals (the two hip ends
    are ``HipEnds``, the heel bands ``EavesBands``). Needs ``width >=
    depth`` (ridge along X); ``width == depth`` is a pyramid.

    Args: as ``GableRoof`` (pitch 10..60 deg)."""

    def __init__(
        self,
        width: float,
        depth: float,
        wall: float = std.EXTERIOR_WALL,
        pitch: float = std.GABLE_PITCH,
        overhang: float = std.EAVES_OVERHANG,
        thickness: float = std.ROOF_THICKNESS,
        color: str = std.ROOF_TILE,
        heel: float = std.ROOF_HEEL,
    ):
        W, D = float(width), float(depth)
        _pitch_in(pitch, 10.0, 60.0, "hip")
        if W < D - 1e-6:
            raise ArchitectureError(
                f"a hip roof runs its ridge along X: width {W:g} < depth {D:g}, "
                "swap them (or use a pyramid, width == depth)"
            )
        k = math.tan(math.radians(pitch))
        tv = float(thickness) / math.cos(math.radians(pitch))
        _HipPart.__init__(
            self, W, D, float(pitch), float(overhang), float(thickness), float(heel),
            color, ends=False, bearing=(-W / 2, -D / 2 + float(wall) / 2),
        )  # fmt: skip
        self.ridge_height = float(heel) + D / 2 * k + tv
        self.eave_soffit = float(heel) - float(overhang) * k
        self.ridge_length = W - D
        self.width, self.depth, self.pitch = W, D, float(pitch)


class HipEnds(_HipPart):
    """The two hip-end slopes of a ``HipRoof`` (same arguments)."""

    def __init__(self, width, depth, wall, pitch, overhang, thickness, color, heel):
        W, D = float(width), float(depth)
        _HipPart.__init__(
            self, W, D, float(pitch), float(overhang), float(thickness), float(heel),
            color, ends=True, bearing=(-W / 2, -D / 2 + float(wall) / 2),
        )  # fmt: skip


class EavesBands(Part):
    """Heel bands over the walls under a roof's eaves: ``heel`` high plus
    the slope over the wall thickness, on the ``sides`` given (``south``,
    ``north``: along X; ``west``, ``east``: along Y)."""

    def __init__(self, width, depth, wall, pitch, heel, sides, color=std.PLASTER):
        k = math.tan(math.radians(float(pitch)))
        W, D, t, h0 = float(width), float(depth), float(wall), float(heel)
        for side in sides:
            s = -1.0 if side in ("south", "west") else 1.0
            half = D / 2 if side in ("south", "north") else W / 2
            band = [
                (s * half, 0.0),
                (s * (half - t), 0.0),
                (s * (half - t), h0 + t * k),
                (s * half, h0),
            ]
            if side in ("south", "north"):
                prism_x(self, band, -W / 2 + t, W / 2 - t)
            else:
                prism_y(self, band, -D / 2, D / 2)
        self.paint(color)
        face(self, "bearing", (-W / 2, -D / 2 + t / 2, 0.0), z_axis=(0.0, 0.0, -1.0))


def _pitch_in(pitch, lo, hi, what):
    if not lo <= float(pitch) <= hi:
        raise ArchitectureError(f"{what} pitch {pitch} deg outside {lo}..{hi} deg")


# --------------------------------------------------------------------------- #
# Mansard
# --------------------------------------------------------------------------- #

# Camden mansard guidance: the lower slope is usually 60..70 deg [S120];
# the upper slope is not sourced (pass upper_pitch).
MANSARD_LOWER_PITCH = 70.0
MANSARD_LOWER_RANGE = (60.0, 70.0)


class MansardRoof(_HipPart):
    """The steep lower slopes of a mansard: a hipped shell at ``pitch``
    (60..70 deg [S120]) cut flat at ``rise`` above the plate (the curb).
    The upper slopes are ``MansardUpper`` parts (a low hip on the curb
    rectangle, at ``upper_pitch``, which no published source gives).

    Args:
        width, depth, wall, overhang, thickness, heel: as ``HipRoof``.
        pitch: lower slope, degrees.
        rise: curb height above the wall plate (lower-slope rise).
    """

    def __init__(
        self,
        width: float,
        depth: float,
        wall: float = std.EXTERIOR_WALL,
        pitch: float = MANSARD_LOWER_PITCH,
        rise: float = std.STOREY_HEIGHT - std.FLOOR_SLAB,
        overhang: float = 0.0,
        thickness: float = std.ROOF_THICKNESS,
        color: str = "#3f4650",
        heel: float = std.ROOF_HEEL,
    ):
        lo, hi = MANSARD_LOWER_RANGE
        _pitch_in(pitch, lo, hi, "mansard lower")
        W, D, p = float(width), float(depth), float(pitch)
        k = math.tan(math.radians(p))
        tv = float(thickness) / math.cos(math.radians(p))
        run = (float(rise) - float(heel)) / k  # plan run of the lower slope
        if 2 * run >= D - 1e-6:
            raise ArchitectureError(
                f"a {rise:g} mm mansard rise at {p:g} deg runs {run:.0f} mm in from "
                f"each wall: more than half the {D:g} mm depth"
            )
        _HipPart.__init__(
            self, W, D, p, float(overhang), float(thickness), float(heel),
            color, ends=False, top=float(rise) + tv,
            bearing=(-W / 2, -D / 2 + float(wall) / 2),
        )  # fmt: skip
        self.run, self.rise, self.pitch = run, float(rise), p
        self.curb = (W - 2 * run, D - 2 * run)  # outer-face rectangle at the curb
        self.eave_soffit = float(heel) - float(overhang) * k
        self.width, self.depth = W, D


class MansardLowerEnds(_HipPart):
    """The lower hip-end slopes of a ``MansardRoof`` (same arguments)."""

    def __init__(
        self, width, depth, wall, pitch, rise, overhang, thickness, color, heel
    ):
        W, D, p = float(width), float(depth), float(pitch)
        tv = float(thickness) / math.cos(math.radians(p))
        _HipPart.__init__(
            self, W, D, p, float(overhang), float(thickness), float(heel), color,
            ends=True, top=float(rise) + tv, bearing=(-W / 2, -D / 2 + float(wall) / 2),
        )  # fmt: skip


class MansardUpper(_HipPart):
    """The upper slopes of a mansard (``ends`` = the hip ends): a hip roof
    on the curb rectangle, eaves at the curb height, no overhang."""

    def __init__(
        self,
        width,
        depth,
        wall,
        lower: MansardRoof,
        upper_pitch,
        thickness,
        color,
        ends=False,
    ):
        cw, cd = lower.curb
        W, D = float(width), float(depth)
        tv_l = float(thickness) / math.cos(math.radians(lower.pitch))
        _HipPart.__init__(
            self, cw, cd, float(upper_pitch), 0.0, float(thickness),
            lower.rise + tv_l, color, ends=ends,
            bearing=(-W / 2, -D / 2 + float(wall) / 2),
        )  # fmt: skip
        k = math.tan(math.radians(float(upper_pitch)))
        tv = float(thickness) / math.cos(math.radians(float(upper_pitch)))
        self.ridge_height = lower.rise + tv_l + cd / 2 * k + tv


# --------------------------------------------------------------------------- #
# Butterfly
# --------------------------------------------------------------------------- #


class ButterflyRoof(Part):
    """Two slopes falling from the south and north eaves to a valley along
    the X axis (the valley underside ``heel`` above the plate). The V
    infill over the end walls and the eaves bands are ``ButterflyInfill``.

    Args: as ``SkillionRoof`` (pitch 3..30 deg)."""

    def __init__(
        self,
        width: float,
        depth: float,
        wall: float = std.EXTERIOR_WALL,
        pitch: float = 10.0,
        overhang: float = std.EAVES_OVERHANG,
        thickness: float = std.ROOF_THICKNESS,
        color: str = std.METAL_ROOF,
        heel: float = std.ROOF_HEEL,
    ):
        _pitch_in(pitch, 3.0, 30.0, "butterfly")
        W, D, o, h0 = float(width), float(depth), float(overhang), float(heel)
        k = math.tan(math.radians(float(pitch)))
        tv = float(thickness) / math.cos(math.radians(float(pitch)))
        ye = D / 2 + o
        pts = [(-ye, h0 + ye * k), (0.0, h0), (ye, h0 + ye * k), (ye, h0 + ye * k + tv),
               (0.0, h0 + tv), (-ye, h0 + ye * k + tv)]  # fmt: skip
        prism_x(self, pts, -W / 2 - o, W / 2 + o)
        self.paint(color)
        face(
            self,
            "bearing",
            (-W / 2, -D / 2 + float(wall) / 2, 0.0),
            z_axis=(0.0, 0.0, -1.0),
        )
        self.eave_soffit = h0 + ye * k  # outer eave tips, above the plate
        self.high_side = h0 + ye * k + tv
        self.width, self.depth, self.pitch = W, D, float(pitch)


class ButterflyInfill(Part):
    """V walls over the ±X end walls and the bands over the south and north
    walls up to the rafter underside (same frame as the roof)."""

    def __init__(
        self, width, depth, wall, pitch, color=std.PLASTER, heel=std.ROOF_HEEL
    ):
        k = math.tan(math.radians(float(pitch)))
        W, D, t, h0 = float(width), float(depth), float(wall), float(heel)
        half = D / 2.0
        vee = [
            (-half, 0.0),
            (-half, h0 + half * k),
            (0.0, h0),
            (half, h0 + half * k),
            (half, 0.0),
        ]
        prism_x(self, vee, -W / 2, -W / 2 + t)
        prism_x(self, vee, W / 2 - t, W / 2)
        for s in (-1.0, 1.0):
            band = [(s * half, 0.0), (s * (half - t), 0.0),
                    (s * (half - t), h0 + (half - t) * k), (s * half, h0 + half * k)]  # fmt: skip
            prism_x(self, band, -W / 2 + t, W / 2 - t)
        self.paint(color)
        face(self, "bearing", (-W / 2, -D / 2 + t / 2, 0.0), z_axis=(0.0, 0.0, -1.0))


# --------------------------------------------------------------------------- #
# Flat roof
# --------------------------------------------------------------------------- #


class FlatRoof(Part):
    """A flat roof deck with a fall: underside on the wall plate, top
    falling from the south edge to the north edge at ``fall`` (rise / run;
    default ``DESIGN_FALL`` 1:40 so the finished fall stays >= 1:80, BS
    6229 [S116][S117]). ``thickness`` is the deck at its low (north) edge.
    With a ``parapet`` the deck stops at the parapet's inner face (no
    overhang) and ``Parapet`` walls rise ``parapet`` above its high edge.

    Args:
        width, depth, wall: footprint and wall thickness.
        fall: top-surface fall, rise / run (> 0).
        overhang: deck past the walls (0 with a parapet).
        thickness: deck thickness at the low edge.
        parapet: parapet height above the deck's high edge (0 = none).
    """

    def __init__(
        self,
        width: float,
        depth: float,
        wall: float = std.EXTERIOR_WALL,
        fall: float = DESIGN_FALL,
        overhang: float = std.EAVES_OVERHANG,
        thickness: float = std.FLOOR_SLAB,
        parapet: float = 0.0,
        color: str = COVERING_COLORS["membrane"],
    ):
        W, D, f, t = float(width), float(depth), float(fall), float(thickness)
        if f <= 0:
            raise ArchitectureError(
                f"a flat roof is never at 0: fall {f:g} (BS 6229 >= 1:80 finished [S116])"
            )
        # with a parapet the deck stops at its inner face (the parapet
        # walls stand on the outer walls), else it overhangs
        o = -float(wall) if float(parapet) > 0 else float(overhang)
        ye = D / 2 + o
        rise = 2 * ye * f
        prism_x(
            self,
            [(-ye, 0.0), (ye, 0.0), (ye, t), (-ye, t + rise)],
            -W / 2 - o,
            W / 2 + o,
        )
        self.paint(color)
        face(
            self,
            "bearing",
            (-W / 2, -D / 2 + float(wall) / 2, 0.0),
            z_axis=(0.0, 0.0, -1.0),
        )
        self.fall, self.thickness, self.rise = f, t, rise
        self.pitch = math.degrees(math.atan(f))
        self.high_side = t + rise
        self.parapet = float(parapet)
        self.eave_soffit = 0.0
        self.width, self.depth = W, D


class Parapet(Part):
    """Parapet walls on the outer wall line, from the wall plate to
    ``height`` above the flat roof's high edge (same frame as the roof)."""

    def __init__(self, width, depth, wall, top, color=std.PLASTER):
        W, D, t, z = float(width), float(depth), float(wall), float(top)
        box(self, (-W / 2, -D / 2, 0.0), (W / 2, -D / 2 + t, z))
        box(self, (-W / 2, D / 2 - t, 0.0), (W / 2, D / 2, z))
        box(self, (-W / 2, -D / 2 + t, 0.0), (-W / 2 + t, D / 2 - t, z))
        box(self, (W / 2 - t, -D / 2 + t, 0.0), (W / 2, D / 2 - t, z))
        self.paint(color)
        face(self, "bearing", (-W / 2, -D / 2 + t / 2, 0.0), z_axis=(0.0, 0.0, -1.0))
        self.top = z


def flat_roof_findings(roof: FlatRoof, code: str, covering: str) -> List[Finding]:
    out = [check_covering(covering, roof.pitch, code, "flat-roof fall")]
    if roof.parapet > 0:
        need = ROOF_EDGE_GUARD.get(code)
        out.append(
            Finding(
                "parapet as roof-edge guard",
                roof.parapet,
                "unknown (not sourced)"
                if need is None
                else f">= {need:.0f} if the roof is accessible",
                None if need is None else roof.parapet >= need - 1e-6,
                "ADK Table 3.1 [S2] / IBC 1015.3 [S5]",
            )
        )
    return out


__all__ = [
    "COVERINGS",
    "COVERING_NAMES",
    "ButterflyInfill",
    "ButterflyRoof",
    "CoveringRule",
    "DEFAULT_COVERING",
    "DESIGN_FALL",
    "EavesBands",
    "FlatRoof",
    "HipEnds",
    "HipRoof",
    "MansardLowerEnds",
    "MansardRoof",
    "MansardUpper",
    "Parapet",
    "check_covering",
    "covering_rule",
    "slope_deg",
]

"""Stairs: straight, L and U runs sized by the 2R + G rule, checked against a code.

:func:`stair_layout` picks the riser count for a floor-to-floor rise (the
fewest risers within the code's maximum), then the going from the step rule
``2R + G = 630 mm`` (Blondel; DIN 18065's Schrittmaßregel band 590..650)
clamped to the code's tread limits.

A :class:`StairFlight` is real framing: cut stringers (2x12 sawn to the
rise / going, throat checked), treads with a rounded nosing projection,
closed risers, and a round handrail (Ø38 mm, IRC R311.7.8.5 Type I) at the
code height above the nosing line. :class:`Stair` joins flights with
:class:`Landing` platforms (2x joist frame, plywood deck, 4x4 posts) into
an L or U, every piece placed with connect.

Flight frame (mm): X along the run (up), Y across the width (0 .. width),
Z up from the floor at the foot. ``foot`` (``StairFoot``) is the bottom of
the first riser (+Z down, X along the run): connect it to a slab / floor /
landing ``FloorSeat``. ``head`` (``StairHead``) is the top of the last
riser at the upper floor (+Z into the floor, X up): connect it to the upper
floor's ``FloorEdge`` (that connect usually closes a loop, so a stair that
does not reach its floor fails).

``__checks__`` per IRC R311.7 (riser <= 196 mm, tread >= 254 mm, headroom
>= 2032 mm, width >= 914 mm, nosing 19..32 mm when the tread is under 11",
flight rise <= 3835 mm, landing depth >= 914 mm, handrail 864..965 mm when
there are 4 risers or more), or DIN 18065 / UK Approved Document K with
``code=``. Estimated: stringer throat >= 89 mm (3-1/2", common practice),
stringers at <= 457 mm (18") centres for 38 mm treads, nosing radius 6 mm.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Literal, Optional, Tuple

from cadbuildr.foundation import Assembly, make_anchor
from cadbuildr.foundation.library import Num, OneOf
from cadbuildr.architecture._library import (
    assembly,
    part,
)  # ids architecture.<sub>:<Class>

from ._geom import ArchPart, arc_points, circle, poly, rect
from ._place import Placer
from .errors import InvalidDimension, StairGeometryError
from .framing import FramingMember, _take
from .interfaces import FloorEdge, FloorSeat, StairFoot, StairHead
from .standards import INCH, STAIR_CODE_NAMES, StairCode, lumber, stair_code
from .units import length, preset

__all__ = [
    "StairLayout",
    "stair_layout",
    "Stringer",
    "Tread",
    "Handrail",
    "StairFlight",
    "Landing",
    "Stair",
]

TARGET_2RG = 630.0
THROAT_MIN = 89.0  # Estimated: 3-1/2" effective depth of a cut stringer
STRINGER_MAX_SPACING = 457.2  # Estimated: 18" for 38 mm treads
NOSING_R = 6.0
OAK = "#b8935a"
RAIL = "#8a6a43"


@dataclass(frozen=True)
class StairLayout:
    risers: int
    riser: float
    going: float
    total_rise: float

    @property
    def treads(self) -> int:
        return self.risers - 1

    @property
    def total_run(self) -> float:
        return self.treads * self.going

    @property
    def step_rule(self) -> float:
        return 2 * self.riser + self.going

    @property
    def pitch_deg(self) -> float:
        return math.degrees(math.atan2(self.riser, self.going))


def stair_layout(
    total_rise: Any,
    code: str = "IRC R311.7",
    going: Any = None,
    risers: Optional[int] = None,
    target: float = TARGET_2RG,
) -> StairLayout:
    """Riser count and going for ``total_rise`` (floor to floor).

    Fewest risers with ``riser <= code.max_riser`` (or ``risers=``); going =
    ``target - 2R`` clamped to the code's tread range and step-rule band
    (or ``going=``).
    """
    c = stair_code(code)
    H = length(total_rise, "total_rise")
    if H <= 0:
        raise StairGeometryError(f"stair_layout: total rise {H:g} must be > 0")
    n = int(risers) if risers else max(2, math.ceil(H / c.max_riser - 1e-9))
    if n < 2:
        raise StairGeometryError("a stair needs at least 2 risers")
    R = H / n
    if going is not None:
        G = length(going, "going")
    else:
        G = target - 2 * R
        G = max(G, c.min_tread)
        if c.max_tread:
            G = min(G, c.max_tread)
        if c.step_rule:
            lo, hi = c.step_rule
            G = min(max(G, lo - 2 * R), hi - 2 * R)
            G = max(G, c.min_tread)
        G = math.ceil(G - 1e-9)  # whole millimetres
    return StairLayout(n, R, float(G), H)


def _stringer_points(
    L: StairLayout, depth: float, tread_t: float, riser_t: float
) -> List[Tuple[float, float]]:
    """Profile (x along the run, z up) of a cut stringer: sawtooth seats and
    plumb cuts, a level cut on the floor, a plumb cut against the header."""
    R, G, n = L.riser, L.going, L.risers
    th = math.atan2(R, G)
    off = depth / math.cos(th)

    def bottom(x: float) -> float:  # bottom edge
        return (R / G) * (x - riser_t) + R - tread_t - off

    x_top = (n - 1) * G
    pts = [(riser_t, 0.0)]
    for k in range(1, n):
        z = k * R - tread_t
        pts.append(((k - 1) * G + riser_t, z))
        pts.append((min(k * G + riser_t, x_top), z))
    pts.append((x_top, bottom(x_top)))
    xb = riser_t + (G / R) * (off - R + tread_t)
    pts.append((xb, 0.0))
    return pts


@part(category="Architecture/Stairs", name="Cut stringer", bom={"procurement": "make"})
class Stringer(ArchPart):
    """A cut stringer sawn from 2x stock (the sawtooth from the layout).

    Args:
        risers: number of risers.
        riser: riser height.
        going: going (tread run, nosing to nosing).
        stock: lumber the stringer is cut from.
        tread_thickness: tread thickness (the seat drop).
        riser_thickness: riser board thickness.
        y0: stringer's Y position (left face).
    """

    def __init__(
        self,
        risers: Num(min=2, max=30, integer=True) = 14,
        riser: Num(min=100, max=250, unit="mm") = 190,
        going: Num(min=150, max=400, unit="mm") = 254,
        stock: OneOf[["2x10", "2x12"]] = "2x12",
        tread_thickness: Num(min=15, max=60, unit="mm") = 38,
        riser_thickness: Num(min=0, max=30, unit="mm") = 19,
        y0: float = 0.0,
    ):
        lum = lumber(stock)
        L = StairLayout(
            int(risers), float(riser), float(going), int(risers) * float(riser)
        )
        pts = _stringer_points(
            L, lum.depth, float(tread_thickness), float(riser_thickness)
        )
        self._arch_init("spf", "stringer")
        # profile in the XZ plane, extruded along +Y by the stock thickness
        self.prism(
            poly(pts),
            -(float(y0) + lum.thickness),
            -float(y0),
            normal=(0, -1, 0),
            x_dir=(1, 0, 0),
        )
        th = math.atan2(L.riser, L.going)
        throat = lum.depth - L.riser * math.cos(th)
        board = math.hypot(
            L.total_run + lum.depth, L.total_rise
        )  # Estimated stock length
        object.__setattr__(self, "throat", throat)
        object.__setattr__(self, "stock", lum.nominal)
        object.__setattr__(self, "profile", pts)
        self._note(
            throat=round(throat, 1), stock=lum.nominal, stock_length=round(board, 0)
        )
        self.paint("#d8b480")


@part(category="Architecture/Stairs", name="Tread", bom={"procurement": "buy"})
class Tread(ArchPart):
    """A tread board with a rounded nosing (profile in XZ, across the width in Y).

    Args:
        depth: tread depth front to back.
        width: tread length across the stair.
        thickness: tread thickness.
        nosing: nosing projection (front edge past the riser below).
        x0: front edge x.
        z_top: top surface z.
    """

    def __init__(
        self,
        depth: Num(min=100, max=600, unit="mm") = 292,
        width: Num(min=300, max=3000, unit="mm") = 914,
        thickness: Num(min=15, max=60, unit="mm") = 38,
        nosing: Num(min=0, max=60, unit="mm") = 25,
        x0: float = 0.0,
        z_top: float = 0.0,
    ):
        d, w, t = float(depth), float(width), float(thickness)
        r = min(NOSING_R, t / 2 - 0.5)
        x1 = x0 + d
        pts = [(x0, z_top - t), (x1, z_top - t), (x1, z_top)]
        pts += arc_points(x0 + r, z_top - r, r, 90, 180, 4)  # rounded top front edge
        self._arch_init("spf", "tread")
        self.prism(poly(pts), -w, 0.0, normal=(0, -1, 0), x_dir=(1, 0, 0))
        object.__setattr__(self, "nosing", float(nosing))
        self._note(depth=round(d, 1), nosing=nosing)
        self.paint(OAK)


@part(
    category="Architecture/Stairs",
    name="Handrail",
    standard="IRC R311.7.8",
    bom={"procurement": "buy"},
)
class Handrail(ArchPart):
    """A round handrail along the pitch line, from above the first riser to above the last.

    Args:
        run: horizontal length.
        rise: vertical rise over the run.
        diameter: rail diameter (IRC R311.7.8.5 Type I: 32..51 mm).
        x0: start x.
        y: rail centre y.
        z0: rail centre z at the start.
    """

    def __init__(
        self,
        run: Num(min=200, max=10000, unit="mm") = 3302,
        rise: Num(min=0, max=6000, unit="mm") = 2526,
        diameter: Num(min=25, max=70, unit="mm") = 38,
        x0: float = 0.0,
        y: float = 0.0,
        z0: float = 900.0,
    ):
        L = math.hypot(float(run), float(rise))
        th = math.atan2(float(rise), float(run))
        self._arch_init("spf", "handrail")
        n = (math.cos(th), 0.0, math.sin(th))
        # sketch X = world +Y, sketch Y = n x Y ... circle centred on the axis
        self.prism(
            circle(0, 0, float(diameter) / 2),
            0.0,
            L,
            origin=(x0, y, z0),
            normal=n,
            x_dir=(0, 1, 0),
        )
        object.__setattr__(self, "diameter", float(diameter))
        self._note(length=round(L, 1), diameter=diameter)
        self.paint(RAIL)


@assembly(
    category="Architecture/Stairs",
    name="Stair flight",
    standard="IRC R311.7",
    configurations={
        'IRC 8\'-11" rise, 36" wide': preset(total_rise=2720, width='36"'),
        "DIN 18065 2750, 900 wide": preset(
            total_rise=2750, width=900, code="DIN 18065"
        ),
        "UK ADK 2600": preset(total_rise=2600, width=860, code="UK ADK"),
    },
)
class StairFlight(Assembly):
    """One straight flight: stringers, treads, risers and a handrail.

    Args:
        total_rise: rise of this flight (foot to the floor / landing at the top).
        width: stair width (outside of stringers).
        code: building code for sizing and checks.
        going: override the going.
        risers: override the riser count.
        nosing: nosing projection (IRC: 19..32 mm when the going is under 11").
        tread_thickness: tread thickness.
        open_risers: leave the risers open.
        handrail: side of the handrail (left = y 0, right, both, none).
        handrail_height: rail top above the nosing line.
        floor_thickness: upper floor depth at the stairwell (for headroom).
        opening_length: stairwell opening length back from the top riser (default: what headroom needs).
    """

    def __init__(
        self,
        total_rise: Num(min=200, max=6000, unit="mm") = 2720,
        width: Num(min=500, max=3000, unit="mm") = 914.4,
        code: OneOf[STAIR_CODE_NAMES] = "IRC R311.7",
        going: Optional[float] = None,
        risers: Optional[int] = None,
        nosing: Num(min=0, max=50, unit="mm") = 25,
        tread_thickness: Num(min=20, max=60, unit="mm") = 38,
        open_risers: bool = False,
        handrail: Literal["left", "right", "both", "none"] = "right",
        handrail_height: Num(min=700, max=1100, unit="mm") = 900,
        floor_thickness: Num(min=0, max=800, unit="mm") = 254,
        opening_length: Optional[float] = None,
        **options: Any,
    ):
        (layout,) = _take(options, "StairFlight", "layout")
        c = stair_code(code)
        L = layout or stair_layout(total_rise, code, going=going, risers=risers)
        W = length(width, "width")
        tt = float(tread_thickness)
        rt = 0.0 if open_risers else 19.0
        nos = float(nosing)
        R, G, n = L.riser, L.going, L.risers
        if G <= nos + rt:
            raise StairGeometryError(f"going {G:g} too short for a {nos:g} mm nosing")
        x_top = (n - 1) * G
        P = Placer(self)
        # stringers: one each side, more so none is > 457 mm apart
        sb = 38.0
        count = max(2, math.ceil((W - sb) / STRINGER_MAX_SPACING) + 1)
        ys = [(W - sb) * k / (count - 1) for k in range(count)]
        stringers: List[Stringer] = []
        for k, y in enumerate(ys):
            stringers.append(Stringer(n, R, G, "2x12", tt, rt, y))
        P.ground(stringers[0])
        treads: List[Tread] = []
        for k in range(1, n):
            x0 = (k - 1) * G - nos
            x1 = min(k * G + rt, x_top)
            tr = Tread(x1 - x0, W, tt, nos, x0, k * R)
            P.rest(
                tr,
                (0.0, 0.0, 0.0),
                stringers[0],
                ((k - 1) * G + rt + 1.0, sb / 2, k * R - tt),
                "tread",
            )
            treads.append(tr)
        for st in stringers[1:]:
            # the other stringers hang under the first tread (loop-free)
            P.rest(
                st,
                (0.0, 0.0, 0.0),
                treads[0],
                (rt + 1.0, P_y(st), R - tt),
                "stringer",
                normal=(0, 0, -1),
            )
        risers_: List[Any] = []
        if not open_risers:
            for k in range(1, n):
                z0 = (k - 1) * R if k > 1 else 0.0
                z1 = k * R - tt
                rb = _RiserBoard((k - 1) * G, W, rt, z0, z1)
                on = stringers[0] if k == 1 else treads[k - 2]
                contact = ((k - 1) * G + rt / 2, sb / 2 if k == 1 else W / 2, z0)
                if k == 1:
                    # first riser stands on the floor, held against the stringer
                    P.rest(
                        rb,
                        (0.0, 0.0, 0.0),
                        stringers[0],
                        ((k - 1) * G + rt, sb / 2, (z0 + z1) / 2),
                        "riser",
                        normal=(-1, 0, 0),
                    )
                else:
                    P.rest(rb, (0.0, 0.0, 0.0), on, contact, "riser")
                risers_.append(rb)
        rails: List[Handrail] = []
        sides = {"left": [0.0], "right": [W], "both": [0.0, W], "none": []}[handrail]
        hh = float(handrail_height)
        for y in sides:
            yr = y + (
                -60.0 if y > 0 else 60.0
            )  # rail centre 60 mm in from the stair edge (bracket)
            x0, z0 = -nos, R + hh - 19.0
            rail = Handrail(x_top + nos, (n - 1) * R, 38.0, x0, yr, z0)
            # held by a bracket point above the stringer on that side
            P.rest(
                rail,
                (0.0, 0.0, 0.0),
                stringers[0] if y == 0 else stringers[-1],
                (x0 + 1.0, yr, z0 - 19.0),
                "handrail bracket",
            )
            rails.append(rail)
        # interfaces
        g = stringers[0]
        foot = g.add_anchor(
            make_anchor("foot", (0.0, 0.0, 0.0), z_axis=(0, 0, -1), x_axis=(1, 0, 0))
        )
        g.add_interface(StairFoot(width=round(W, 3)), foot)
        head = g.add_anchor(
            make_anchor("head", (x_top, 0.0, n * R), z_axis=(1, 0, 0), x_axis=(0, 0, 1))
        )
        g.add_interface(StairHead(rise=round(n * R, 3)), head)
        self.expose(g.interface("foot"), "foot")
        self.expose(g.interface("head"), "head")
        object.__setattr__(self, "layout", L)
        object.__setattr__(self, "code", c)
        object.__setattr__(self, "width", W)
        object.__setattr__(self, "nosing", nos)
        object.__setattr__(self, "stringers", stringers)
        object.__setattr__(self, "treads", treads)
        object.__setattr__(self, "riser_boards", risers_)
        object.__setattr__(self, "rails", rails)
        object.__setattr__(self, "handrail_height", hh)
        object.__setattr__(self, "floor_thickness", float(floor_thickness))
        req = self.required_opening_length()
        object.__setattr__(
            self,
            "opening_length",
            float(opening_length) if opening_length is not None else req,
        )

    # -- geometry facts ------------------------------------------------------ #
    def nosing_line(self, x: float) -> float:
        """Height of the sloped plane through the tread nosings at x."""
        L = self.layout
        return L.riser + (x + self.nosing) * L.riser / L.going

    def required_opening_length(self) -> float:
        """Stairwell opening length (back from the top riser) for code headroom
        under an upper floor ``floor_thickness`` deep."""
        L, c = self.layout, self.code
        ceiling = L.total_rise - self.floor_thickness
        x_top = (L.risers - 1) * L.going
        # nosing_line(x_e) <= ceiling - headroom  ->  x_e
        x_e = (ceiling - c.min_headroom - L.riser) * L.going / L.riser - self.nosing
        return max(0.0, math.ceil(x_top - x_e))

    def headroom(self) -> float:
        """Minimum vertical clearance from the nosing line to the floor above
        (under the floor, i.e. before the opening)."""
        L = self.layout
        x_top = (L.risers - 1) * L.going
        x_e = x_top - self.opening_length
        if x_e <= -self.nosing:
            return float("inf")
        return (L.total_rise - self.floor_thickness) - self.nosing_line(x_e)

    @property
    def clear_width(self) -> float:
        """Clear width at and below the handrail: width minus the stringer-side
        rail projections (rail centre 60 mm in + 19 mm radius)."""
        n_rails = len(self.rails)
        return self.width - n_rails * (60.0 + 19.0) + (0 if n_rails else 0)

    def __checks__(self):
        from cadbuildr.foundation import issue

        L, c = self.layout, self.code
        out = []
        tag = c.name
        if L.riser > c.max_riser + 1e-6:
            out.append(
                issue(
                    "error",
                    "architecture.stair_riser",
                    f"riser {L.riser:.1f} mm > {c.max_riser:.0f} mm ({tag})",
                    delta={"mm": L.riser - c.max_riser},
                    fix="add a riser",
                )
            )
        if c.min_riser and L.riser < c.min_riser - 1e-6:
            out.append(
                issue(
                    "error",
                    "architecture.stair_riser_min",
                    f"riser {L.riser:.1f} mm < {c.min_riser:.0f} mm ({tag})",
                )
            )
        if L.going < c.min_tread - 1e-6:
            out.append(
                issue(
                    "error",
                    "architecture.stair_tread",
                    f"tread {L.going:.0f} mm < {c.min_tread:.0f} mm ({tag})",
                    delta={"mm": c.min_tread - L.going},
                )
            )
        if c.max_tread and L.going > c.max_tread + 1e-6:
            out.append(
                issue(
                    "error",
                    "architecture.stair_tread_max",
                    f"tread {L.going:.0f} mm > {c.max_tread:.0f} mm ({tag})",
                )
            )
        if c.step_rule:
            lo, hi = c.step_rule
            if not (lo - 1e-6 <= L.step_rule <= hi + 1e-6):
                out.append(
                    issue(
                        "error",
                        "architecture.stair_step_rule",
                        f"2R + G = {L.step_rule:.0f} mm outside {lo:.0f}..{hi:.0f} ({tag})",
                    )
                )
        if c.max_pitch_deg and L.pitch_deg > c.max_pitch_deg + 1e-6:
            out.append(
                issue(
                    "error",
                    "architecture.stair_pitch",
                    f"pitch {L.pitch_deg:.1f}° > {c.max_pitch_deg:.0f}° ({tag})",
                )
            )
        hr = self.headroom()
        if hr < c.min_headroom - 1e-6:
            out.append(
                issue(
                    "error",
                    "architecture.stair_headroom",
                    f"headroom {hr:.0f} mm < {c.min_headroom:.0f} mm ({tag})",
                    delta={"mm": c.min_headroom - hr},
                    fix=f"lengthen the stairwell opening to {self.required_opening_length():.0f} mm",
                )
            )
        if c.min_width and self.width < c.min_width - 1e-6:
            out.append(
                issue(
                    "error",
                    "architecture.stair_width",
                    f"width {self.width:.0f} mm < {c.min_width:.0f} mm ({tag})",
                )
            )
        if c.name == "IRC R311.7" and self.rails:
            need = 31.5 * INCH if len(self.rails) == 1 else 27 * INCH
            if self.clear_width < need - 1e-6:
                out.append(
                    issue(
                        "error",
                        "architecture.stair_clear_width",
                        f"clear width at the handrail {self.clear_width:.0f} mm < {need:.0f} mm (IRC R311.7.1)",
                    )
                )
        if c.nosing and L.going < 11 * INCH:
            lo, hi = c.nosing
            if not (lo - 1e-6 <= self.nosing <= hi + 1e-6):
                out.append(
                    issue(
                        "error",
                        "architecture.stair_nosing",
                        f'nosing {self.nosing:.0f} mm outside {lo:.0f}..{hi:.0f} mm for a tread under 11" ({tag})',
                    )
                )
        if c.max_flight_rise and L.total_rise > c.max_flight_rise + 1e-6:
            out.append(
                issue(
                    "error",
                    "architecture.stair_flight_rise",
                    f"flight rise {L.total_rise:.0f} mm > {c.max_flight_rise:.0f} mm without a landing ({tag})",
                    fix="split the stair with a landing (L or U)",
                )
            )
        if L.risers >= c.handrail_min_risers and c.handrail_min_risers:
            if not self.rails:
                out.append(
                    issue(
                        "error",
                        "architecture.stair_handrail",
                        f"{L.risers} risers need a handrail ({tag})",
                    )
                )
            else:
                lo, hi = c.handrail_height
                if not (lo - 1e-6 <= self.handrail_height <= hi + 1e-6):
                    out.append(
                        issue(
                            "error",
                            "architecture.handrail_height",
                            f"handrail {self.handrail_height:.0f} mm outside {lo:.0f}..{hi:.0f} ({tag})",
                        )
                    )
        for st in self.stringers[:1]:
            if st.throat < THROAT_MIN - 1e-6:
                out.append(
                    issue(
                        "warning",
                        "architecture.stringer_throat",
                        f"stringer throat {st.throat:.0f} mm < 89 mm",
                        fix="use 2x12 stock or a lower riser",
                    )
                )
        return out


def P_y(st: Any) -> float:
    """Mid-thickness y of a stringer."""
    lo, hi = st.box
    return (lo[1] + hi[1]) / 2


class _RiserBoard(ArchPart):
    """A closed riser board (19 mm) across the stair."""

    def __init__(
        self,
        x0: float = 0.0,
        width: float = 914.0,
        t: float = 19.0,
        z0: float = 0.0,
        z1: float = 150.0,
    ):
        self._arch_init("plywood", "riser")
        self.box_prism((x0, 0.0, z0), (x0 + t, width, z1))
        object.__setattr__(self, "role", "riser")
        self.paint("#efe9de")


@part(category="Architecture/Stairs", name="Landing")
class Landing(ArchPart):
    """A stair landing platform top (plywood deck on a 2x rim), top at z = 0,
    plan from (0, 0) to (depth, width). Posts are added by :class:`Stair`.

    Args:
        depth: landing size along the incoming run.
        width: landing size across.
        joist: rim / joist size.
        deck: deck thickness.
    """

    def __init__(
        self,
        depth: Num(min=300, max=4000, unit="mm") = 914.4,
        width: Num(min=300, max=4000, unit="mm") = 914.4,
        joist: OneOf[["2x6", "2x8", "2x10"]] = "2x8",
        deck: Num(min=10, max=40, unit="mm") = 18.3,
    ):
        D, W, t = float(depth), float(width), float(deck)
        lum = lumber(joist)
        self._arch_init("spf", "landing")
        self.box_prism((0.0, 0.0, -t), (D, W, 0.0))  # deck
        b, d = lum.thickness, lum.depth
        # rim joists on edge under the deck (a closed ring) + one middle joist
        self.prism(rect(0, 0, D, W), -t - d, -t)
        self.prism(rect(b, b, D - b, W - b), -t - d, -t, cut=True)
        self.box_prism((b, W / 2 - b / 2, -t - d), (D - b, W / 2 + b / 2, -t))
        object.__setattr__(self, "plan", (D, W))
        object.__setattr__(self, "structure_depth", t + d)
        self._note(plan=f"{D:.0f}x{W:.0f}", joist=lum.nominal)
        self.paint(OAK)


@assembly(
    category="Architecture/Stairs",
    name="Stair",
    standard="IRC R311.7",
    configurations={
        "Straight, 8'-11\" rise": preset(total_rise=2720, kind="straight"),
        "L, left turn, 3 m rise": preset(total_rise=3000, kind="L", turn="left"),
        "U, right turn, 4 m rise": preset(total_rise=4000, kind="U", turn="right"),
        "DIN 18065 L, 2750": preset(
            total_rise=2750, kind="L", code="DIN 18065", width=900
        ),
    },
)
class Stair(Assembly):
    """A stair from one floor to the next: straight, or two flights and a landing (L / U).

    Args:
        total_rise: floor-to-floor rise.
        kind: straight, L or U.
        turn: landing turn direction (left = counter-clockwise going up).
        width: flight width.
        code: building code (sizing and checks).
        split: risers in the first flight (default: half).
        handrail: handrail side of each flight.
        floor_thickness: upper floor depth at the stairwell (headroom).
    """

    def __init__(
        self,
        total_rise: Num(min=300, max=8000, unit="mm") = 2720,
        kind: Literal["straight", "L", "U"] = "straight",
        turn: Literal["left", "right"] = "left",
        width: Num(min=500, max=3000, unit="mm") = 914.4,
        code: OneOf[STAIR_CODE_NAMES] = "IRC R311.7",
        split: Optional[int] = None,
        handrail: Literal["left", "right", "both", "none"] = "right",
        floor_thickness: Num(min=0, max=800, unit="mm") = 254,
        opening_length: Optional[float] = None,
    ):
        H = length(total_rise, "total_rise")
        W = length(width, "width")
        L = stair_layout(H, code)
        if kind == "straight":
            fl = StairFlight(
                H,
                W,
                code,
                handrail=handrail,
                floor_thickness=floor_thickness,
                opening_length=opening_length,
                layout=L,
            )
            self.ground(fl)
            flights, landings = [fl], []
        else:
            if L.risers < 4:
                raise StairGeometryError(
                    f"an {kind} stair needs >= 4 risers (got {L.risers})"
                )
            n1 = int(split) if split else L.risers // 2
            if not (2 <= n1 <= L.risers - 2):
                raise StairGeometryError(
                    f"split {n1} must leave >= 2 risers in each flight"
                )
            n2 = L.risers - n1
            L1 = StairLayout(n1, L.riser, L.going, n1 * L.riser)
            L2 = StairLayout(n2, L.riser, L.going, n2 * L.riser)
            gap = 100.0 if kind == "U" else 0.0
            lw = W if kind == "L" else 2 * W + gap
            land = Landing(W, lw)
            f1 = StairFlight(
                L1.total_rise, W, code, handrail=handrail, floor_thickness=0, layout=L1
            )
            f2 = StairFlight(
                L2.total_rise,
                W,
                code,
                handrail=handrail,
                floor_thickness=floor_thickness,
                opening_length=opening_length,
                layout=L2,
            )
            self.ground(f1)
            # landing edge where flight 1 arrives (landing local y of flight 1's left edge)
            y_edge = 0.0 if (kind == "L" or turn == "left") else W + gap
            e = land.add_anchor(
                make_anchor(
                    "edge", (0.0, y_edge, 0.0), z_axis=(-1, 0, 0), x_axis=(0, 0, 1)
                )
            )
            land.add_interface(FloorEdge(elevation=round(L1.total_rise, 3)), e)
            self.connect(f1.interface("head"), land.interface("edge"))
            # flight 2 foot on the landing
            if kind == "L":
                pos, run = (
                    ((W, W, 0.0), (0.0, 1.0, 0.0))
                    if turn == "left"
                    else ((0.0, 0.0, 0.0), (0.0, -1.0, 0.0))
                )
            else:
                pos, run = (
                    ((0.0, 2 * W + gap, 0.0), (-1.0, 0.0, 0.0))
                    if turn == "left"
                    else ((0.0, W, 0.0), (-1.0, 0.0, 0.0))
                )
            s = land.add_anchor(make_anchor("seat", pos, z_axis=(0, 0, 1), x_axis=run))
            land.add_interface(FloorSeat(surface="landing"), s)
            self.connect(f2.interface("foot"), land.interface("seat"))
            # posts under the landing corners, standing on the lower floor
            P = Placer(self)
            P.origin[id(land)] = _origin_of(land, self)
            o = P.origin[id(land)]
            post_h = L1.total_rise - land.structure_depth
            D_, W_ = land.plan
            for px, py in ((0, 0), (D_ - 89, 0), (0, W_ - 89), (D_ - 89, W_ - 89)):
                post = FramingMember("4x4", post_h, "vertical", "post")
                ox, oy = o[0] + px, o[1] + py
                P.rest(
                    post,
                    (ox, oy, 0.0),
                    land,
                    (ox + 44.5, oy + 44.5, post_h),
                    "post",
                    normal=(0, 0, -1),
                )
            flights, landings = [f1, f2], [land]
        self.expose(flights[0].interface("foot"), "foot")
        self.expose(flights[-1].interface("head"), "head")
        object.__setattr__(self, "layout", L)
        object.__setattr__(self, "flights", flights)
        object.__setattr__(self, "landings", landings)
        object.__setattr__(self, "kind", kind)
        object.__setattr__(self, "code", stair_code(code))

    def __checks__(self):
        from cadbuildr.foundation import issue

        out = []
        c = self.code
        for land in self.landings:
            D, W = land.plan
            if c.min_landing_depth is None:
                continue
            # IRC R311.7.6: landing depth >= the stair width, need not exceed 36"
            need = min(c.min_landing_depth, self.flights[0].width)
            if D < need - 1e-6:
                out.append(
                    issue(
                        "error",
                        "architecture.landing_depth",
                        f"landing {D:.0f} mm deep < {need:.0f} mm ({c.name})",
                    )
                )
        return out


def _origin_of(part_: Any, asm: Any) -> Tuple[float, float, float]:
    """Translation of ``part_``'s frame in ``asm`` (parts here are unrotated)."""
    from cadbuildr.foundation.compute_functions import tf_in_component

    t, _ = tf_in_component(part_.frame, asm)
    return tuple(float(v) for v in t)  # type: ignore[return-value]

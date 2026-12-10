"""Steel portal-frame building blocks: ``cadbuildr.architecture.steel``
pitched portal frames on a grid line, purlins, side and gable rails,
cross-bracing, flybraces, haunches and bolted end plates, base plates with
holding-down bolts, slab and pad footings, trapezoidal cladding, rooflights,
ridge cap, gutters and downpipes, a roller shutter and a personnel door,
plus the SteelConstruction.info rules of thumb and a 1:100 grid plan.

Nothing here is a whole building. A project composes its own: the bay
layout, which bays are braced or left unclad, where the doors go. Every
``place_*`` function adds named parts to the assembly you pass and returns
what it placed.

Frame convention: a grid line is a plane y = const, columns stand at x = 0
(side a) and x = ``span`` (side b) on their centre lines, z = 0 is the top
of the base plates.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from cadbuildr.foundation import Part, StringParameter

from .codes import Finding

# SteelConstruction.info rules of thumb [S126][S122][S127][S128]
PORTAL_SPAN = (15000.0, 50000.0)
PORTAL_PITCH = (5.0, 10.0)
PORTAL_PITCH_TYPICAL = 6.0
PORTAL_BAY = (6000.0, 8000.0)
PURLIN_MAX_SPACING = 1800.0
SPAN_TO_EAVES = (2.0, 5.0)
SHED_SOURCE = "SteelConstruction.info [S126][S122]"
# Z purlins are not tabulated in cadbuildr.architecture.steel (Metsec 142..342 deep
# [S128]): purlins and rails are drawn as the nearest EN 10219 RHS.
PURLIN_SECTION = "RHS 150x100x6"
RAIL_SECTION = "RHS 120x60x5"

# SCI P397 §2.2: haunch length ~10 % of the span, its depth below the
# rafter ~ the rafter depth [S152]
HAUNCH_LENGTH_FRACTION = 0.10
HAUNCH_DEPTH_FRACTION = 1.0
# SCI P397 §10: moment connections in M24 (larger frames) / M20 class 8.8,
# end plate at least the bolt diameter thick; holding-down bolts not less
# than M20 [S152]
CONNECTION_BOLT = "M24"
END_PLATE = 25.0  # >= the M24 diameter
END_PLATE_WIDTH = 200.0  # rafter flange 180 + 10 a side (derived)
BOLT_GAUGE = 120.0  # cross-centres (estimate: P397 gives no figure)
BOLT_PITCH = 90.0  # row spacing (estimate)
APEX_HAUNCH_EST = 150.0  # apex plate depth below the rafter (estimate)
# ISO 4014 / 4032 hexagon head and nut: across flats s, head k, nut m
HEX = {"M20": (30.0, 12.5, 18.0), "M24": (36.0, 15.0, 21.5)}
GROUT = 40.0  # under base plates (estimate, 25-50 usual)
SLAB = 200.0  # ground-bearing slab: 150 minimum, 200 in design examples [S153]
# pad footing: sized from the reactions, no rule of thumb (estimate)
PAD_EST = (1500.0, 1500.0, 600.0)
# Bracing: P397 §2.3 / §8.3 puts roof bracing in both end bays and wall
# bracing in the end bays, as CHS, angles or flats with no size given [S152];
# drawn in the nearest tabulated hollow section (estimate)
BRACING_SECTION = "SHS 60x60x4"
# Flybraces (rafter stays): angles, minimum 40 x 40 [S152]; 50 x 50 x 5 drawn
FLYBRACE = (50.0, 5.0)
FLYBRACE_REACH = 600.0  # along the purlin from the rafter (estimate)
# Roller shutter after the Integrity Doors 75 mm steel shutter [S154]:
# slats 75 high, guides 75 x 37, drum assembly 590 / 520 (callouts read as
# hood depth / height, labels not printed: estimate), side room >= 230
SHUTTER_SLAT = 75.0
SHUTTER_GUIDE = (75.0, 37.0)
SHUTTER_HOOD_EST = (590.0, 520.0)
SHUTTER_SIDE_ROOM = 230.0
ROLLER_DOOR = (4000.0, 4500.0)  # opening W x H (Integrity max 6000 x 6000)
# Personnel door set after Latham's: overall frame 990 x 2095 for a
# 1000 x 2100 opening, 45 leaf, 90 frame [S155]
PERSONNEL_DOOR = (990.0, 2095.0)
DOOR_FRAMING = "RHS 200x100x8"
RAIL_OPENING_CLEARANCE = 200.0  # gable rails stop short of a door frame (estimate)
SKYLIGHT_LENGTH = 2400.0  # translucent sheet length per bay (estimate)
EAVES_OVERSAIL = 100.0  # roof sheet past the wall sheet into the gutter (estimate)
VERGE_OVERSAIL = 100.0


def _named(part, name):
    part.name = StringParameter(value=name)
    return part


def _ground_member(asm, part, a, b, depth=(0.0, 0.0, 1.0)):
    from cadbuildr.analysis import ground_member

    return ground_member(asm, part, a, b, depth=depth)


# --------------------------------------------------------------------------- #
# geometry
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class PortalGeometry:
    """Centre-line geometry of a symmetric pitched portal frame.

    Args:
        span: column centre line to column centre line (15..50 m is the
            portal range [S126]).
        eaves: base-plate top to the rafter centre line at the columns.
        pitch: roof pitch in degrees (5..10, 6 typical [S126]).
        column / rafter: I sections from ``steel.standards.I_SECTIONS``.
    """

    span: float
    eaves: float
    pitch: float
    column: str = "HEA 300"
    rafter: str = "IPE 400"

    @property
    def theta(self) -> float:
        """Roof pitch in radians."""
        return math.radians(self.pitch)

    @property
    def rise(self) -> float:
        """Eaves to apex on the rafter centre line."""
        return self.span / 2 * math.tan(self.theta)

    @property
    def slope(self) -> float:
        """Rafter centre-line length, eaves to apex."""
        return math.hypot(self.span / 2, self.rise)

    @property
    def column_section(self) -> dict:
        """``I_SECTIONS`` row of the column (h, b, tw, tf, ...)."""
        from .steel.standards import I_SECTIONS

        return I_SECTIONS[self.column]

    @property
    def rafter_section(self) -> dict:
        """``I_SECTIONS`` row of the rafter."""
        from .steel.standards import I_SECTIONS

        return I_SECTIONS[self.rafter]

    def rafter_underside(self, x: float) -> float:
        """Rafter bottom flange height above plan position ``x``."""
        c = math.cos(self.theta)
        xx = min(x, self.span - x)
        return self.eaves + xx * math.tan(self.theta) - self.rafter_section["h"] / 2 / c

    def sheet_bed(self, x: float, purlin_depth: float) -> float:
        """Underside of the roof sheet (top of the purlins) above plan ``x``."""
        c = math.cos(self.theta)
        xx = min(x, self.span - x)
        hb = self.rafter_section["h"]
        return self.eaves + xx * math.tan(self.theta) + (hb / 2 + purlin_depth) / c

    def frame(self):
        """One ``steel.PitchedPortalFrame`` of this geometry, for the metal
        ULS / SLS screening ``report()`` (needs the ``[analysis]`` extra)."""
        from .steel import PitchedPortalFrame

        return PitchedPortalFrame(
            span=self.span,
            height=self.eaves,
            pitch=self.pitch,
            column=self.column,
            rafter=self.rafter,
        )


def _hollow(section) -> dict:
    from .steel.standards import HOLLOW_SECTIONS

    return HOLLOW_SECTIONS[section]


# --------------------------------------------------------------------------- #
# primary and secondary steel
# --------------------------------------------------------------------------- #


def place_portal_frame(asm, g: PortalGeometry, y: float, label="0"):
    """Two columns on base plates and two rafters meeting at the apex, on
    grid line ``y`` (the ``steel.PitchedPortalFrame`` placement). Parts are
    named ``col_<label>a|b``, ``base_<label>a|b``, ``rafter_<label>a|b``.

    Returns the last ``steel.BasePlate`` (its ``hole_positions``, ``bolt``
    and ``thickness`` size the holding-down bolts and the grout)."""
    from cadbuildr.analysis import ground_member

    from .steel import BasePlate, RolledBeam

    S, E, t = g.span, g.eaves, g.theta
    hc, hb = g.column_section["h"], g.rafter_section["h"]
    ext = hc / 2 / math.cos(t)
    cut = g.slope - ext
    plate = None
    for side, x in (("a", 0.0), ("b", S)):
        col = _named(
            RolledBeam(section=g.column, length=E + hb / 2), f"col_{label}{side}"
        )
        col.with_system_line(0.0, -hb / 2)
        ground_member(asm, col, (x, y, 0.0), (x, y, E), depth=(1.0, 0.0, 0.0))
        plate = _named(
            BasePlate(size=max(250, round(hc / 10) * 10 + 100)), f"base_{label}{side}"
        )
        asm.connect(plate.interface("column"), col.interface("end_a"))
    apex = (S / 2, y, E + g.rise)
    for side, sign, x0 in (("a", 1.0, 0.0), ("b", -1.0, S)):
        start = (x0 + sign * hc / 2, y, E + hc / 2 * math.tan(t))
        raf = _named(RolledBeam(section=g.rafter, length=cut), f"rafter_{label}{side}")
        raf.with_system_line(ext, 0.0)
        ground_member(asm, raf, start, apex)
    return plate


@dataclass(frozen=True)
class PurlinLayout:
    """What ``place_purlins`` placed: purlins per slope (eaves to apex),
    their actual spacing along the slope, the part count and section depth."""

    per_slope: int
    spacing: float
    count: int
    depth: float


def place_purlins(
    asm,
    g: PortalGeometry,
    y0: float,
    y1: float,
    max_spacing: float = PURLIN_MAX_SPACING,
    section: str = PURLIN_SECTION,
) -> PurlinLayout:
    """Purlins on top of the rafters from grid line ``y0`` to ``y1``,
    eaves to apex on both slopes at <= ``max_spacing`` along the slope, one
    shared ridge purlin. Named ``purlin_a<j>`` / ``purlin_b<j>``."""
    S, E, t = g.span, g.eaves, g.theta
    hb = g.rafter_section["h"]
    k = max(1, math.ceil(g.slope / float(max_spacing) - 1e-9))
    ph = _hollow(section)["h"]
    top = hb / 2 + ph / 2  # rafter centre line to purlin centre
    nz = (-math.sin(t), math.cos(t))
    count = 0
    for side, sx in (("a", 1.0), ("b", -1.0)):
        x0 = 0.0 if sx > 0 else S
        for j in range(k + 1):
            s = j * g.slope / k
            if side == "b" and j == k:
                continue  # one ridge purlin
            px = x0 + sx * s * math.cos(t) + sx * nz[0] * top
            pz = E + s * math.sin(t) + nz[1] * top
            p = _named(_hollow_member(section, y1 - y0), f"purlin_{side}{j}")
            _ground_member(asm, p, (px, y0, pz), (px, y1, pz),
                           depth=(sx * nz[0], 0.0, nz[1]))  # fmt: skip
            count += 1
    return PurlinLayout(k, g.slope / k, count, ph)


def _hollow_member(section, length):
    from .steel import HollowSection

    return HollowSection(section=section, length=length)


@dataclass(frozen=True)
class RailLayout:
    """What ``place_side_rails`` placed: rail rows per wall, their actual
    spacing up the column, the part count and section depth."""

    rows: int
    spacing: float
    count: int
    depth: float

    def levels(self, eaves: float) -> List[float]:
        """Rail centre heights; the top row sits just under the eaves."""
        m, rh = self.rows, self.depth
        return [j * eaves / m - (rh / 2 if j == m else 0.0) for j in range(1, m + 1)]


def place_side_rails(
    asm,
    g: PortalGeometry,
    y0: float,
    y1: float,
    max_spacing: float = PURLIN_MAX_SPACING,
    section: str = RAIL_SECTION,
) -> RailLayout:
    """Side rails on the outer column flanges of both long walls, grid line
    ``y0`` to ``y1``, at <= ``max_spacing`` up to the eaves. Named
    ``rail_a<j>`` / ``rail_b<j>``."""
    S, E = g.span, g.eaves
    hc = g.column_section["h"]
    rh = _hollow(section)["h"]
    m = max(1, math.ceil(E / float(max_spacing) - 1e-9))
    lay = RailLayout(m, E / m, 0, rh)
    count = 0
    for side, x, d in (("a", -hc / 2 - rh / 2, -1.0), ("b", S + hc / 2 + rh / 2, 1.0)):
        for j, z in enumerate(lay.levels(E), start=1):
            r = _named(_hollow_member(section, y1 - y0), f"rail_{side}{j}")
            _ground_member(asm, r, (x, y0, z), (x, y1, z), depth=(d, 0.0, 0.0))
            count += 1
    return RailLayout(m, E / m, count, rh)


def place_gable_rails(
    asm,
    g: PortalGeometry,
    rails: RailLayout,
    y_face: float,
    outward: float,
    label="0",
    opening: Optional["ShutterOpening"] = None,
    section: str = RAIL_SECTION,
) -> int:
    """Gable rails between the columns at the side-rail levels, their outer
    face on ``y_face`` (``outward`` = -1 for a gable facing -Y, +1 for +Y).
    Rails below an ``opening``'s head stop ``RAIL_OPENING_CLEARANCE`` short
    of it. Named ``gable_rail_<label>_<row>_<piece>``; returns the count."""
    S = g.span
    rh = _hollow(section)["h"]
    n = 0
    for j, z in enumerate(rails.levels(g.eaves), start=1):
        spans = [(0.0, S)]
        if opening is not None and z < opening.head:
            c = RAIL_OPENING_CLEARANCE
            spans = [(0.0, opening.x0 - c), (opening.x1 + c, S)]
        for k, (xa, xb) in enumerate(spans):
            y = y_face - outward * rh / 2
            m = _named(_hollow_member(section, xb - xa), f"gable_rail_{label}_{j}_{k}")
            _ground_member(asm, m, (xa, y, z), (xb, y, z), depth=(0.0, outward, 0.0))
            n += 1
    return n


# --------------------------------------------------------------------------- #
# foundation
# --------------------------------------------------------------------------- #


def _hex_x(p: Part, x0, x1, y, z, s):
    from .elements import prism_x

    r = s / math.sqrt(3.0)
    pts = [
        (y + r * math.cos(math.pi / 3 * i), z + r * math.sin(math.pi / 3 * i))
        for i in range(6)
    ]
    prism_x(p, pts, x0, x1)


def _hex_z(p: Part, x, y, z0, z1, s):
    from cadbuildr.foundation import Extrusion, Sketch

    from .elements import polygon

    r = s / math.sqrt(3.0)
    sk = Sketch(p.xy())
    pts = [
        (x + r * math.cos(math.pi / 3 * i), y + r * math.sin(math.pi / 3 * i))
        for i in range(6)
    ]
    p.add_operation(Extrusion(polygon(sk, pts), float(z1), float(z0)))


def _bolt_x(p, x_head, x_nut, y, z, size):
    """A bolt along X: head outside x_head, nut outside x_nut."""
    from .elements import prism_x

    s, k, m = HEX[size]
    d = float(size[1:])
    sgn = 1.0 if x_head > x_nut else -1.0
    _hex_x(p, *sorted((x_head, x_head + sgn * k)), y, z, s)
    _hex_x(p, *sorted((x_nut, x_nut - sgn * m)), y, z, s)
    tail = x_nut - sgn * (m + 0.6 * d)
    a, b = sorted((x_head, tail))
    prism_x(p, [(y - d / 2, z - d / 2), (y + d / 2, z - d / 2), (y + d / 2, z + d / 2),
                (y - d / 2, z + d / 2)], a, b)  # fmt: skip


class AnchorBolts(Part):
    """Holding-down bolt tops, washers and nuts on one base plate centred
    on (``x``, ``y``): ``holes`` and ``bolt`` from the ``steel.BasePlate``."""

    def __init__(self, x, y, holes, bolt):
        from .fitout import _cyl, _slab

        s, k, m = HEX.get(bolt, HEX["M20"])
        d = float(bolt[1:])
        for hx, hy in holes:
            _cyl(self, x + hx, y + hy, d / 2, -5.0, 6.0 + m + 0.8 * d)
            _slab(self, x + hx - 30, x + hx + 30, y + hy - 30, y + hy + 30, 0.0, 6.0)
            _hex_z(self, x + hx, y + hy, 6.0, 6.0 + m, s)
        self.paint("#2b2b2b")


class SlabAndPads(Part):
    """Ground-bearing slab (``SLAB`` thick) over [x0, x1] x [y0, y1], a pad
    footing (``PAD_EST``) under every column at ``xs`` x ``ys`` and a grout
    pad (``GROUT``) under each base plate of thickness ``plate_t``.
    ``top`` is the slab top (the finished floor)."""

    def __init__(self, xs, ys, x0, x1, y0, y1, plate_t):
        from .fitout import _slab

        zt = -plate_t - GROUT
        _slab(self, x0, x1, y0, y1, zt - SLAB, zt)
        px, py, pd = PAD_EST
        for x in xs:
            for y in ys:
                _slab(self, x - px / 2, x + px / 2, y - py / 2, y + py / 2,
                      zt - SLAB - pd, zt - SLAB)  # fmt: skip
                # grout pad under the plate
                _slab(self, x - 220, x + 220, y - 220, y + 220, zt, -plate_t)
        self.paint("#b9b6ae")
        self.top = zt


# --------------------------------------------------------------------------- #
# connections, flybraces, bracing
# --------------------------------------------------------------------------- #


class FrameConnections(Part):
    """Eaves haunches (cut from the rafter section) and the eaves and apex
    end plates of one portal frame on grid line ``y``.

    ``haunch_length`` / ``haunch_depth`` default to SCI P397 (10 % of the
    span, rafter-deep [S152]). ``bolts`` lists (x_head, x_nut, y, z) of
    every end-plate bolt, for ``Bolts``."""

    def __init__(self, g: PortalGeometry, y, haunch_length=None, haunch_depth=None):
        from .elements import prism_y

        S, E, t = g.span, g.eaves, g.theta
        hc = g.column_section["h"]
        d = g.rafter_section
        hb, bf, tw, tf = d["h"], d["b"], d["tw"], d["tf"]
        hl = HAUNCH_LENGTH_FRACTION * S if haunch_length is None else haunch_length
        hd = HAUNCH_DEPTH_FRACTION * hb if haunch_depth is None else haunch_depth
        self.haunch_length, self.haunch_depth = hl, hd
        c = math.cos(t)
        self.bolts = []  # (x_head, x_nut, y, z)

        def bottom(x):  # rafter underside at x (side a)
            return E + x * math.tan(t) - hb / 2 / c

        def top(x):
            return E + x * math.tan(t) + hb / 2 / c

        for side in ("a", "b"):
            m = (lambda x: x) if side == "a" else (lambda x: S - x)
            xf = hc / 2  # column inner flange face (side a frame)
            xa, xb = xf, xf + hl
            za, zb = bottom(xa), bottom(xb)
            zc = za - hd
            web = [(m(xa), za), (m(xb), zb), (m(xa), zc)]
            if side == "b":
                web = web[::-1]
            prism_y(self, web, y - tw / 2, y + tw / 2)
            # haunch flange along the sloping edge
            L = math.hypot(xb - xa, zb - zc)
            nx, nz = -(zb - zc) / L * tf, (xb - xa) / L * tf
            fl = [(xa, zc), (xb, zb), (xb + nx, zb + nz), (xa + nx, zc + nz)]
            fl = [(m(x), z) for x, z in fl]
            if side == "b":
                fl = fl[::-1]
            prism_y(self, fl, y - bf / 2, y + bf / 2)
            # eaves end plate on the column flange
            z0, z1 = zc - 30.0, top(xf) + 30.0
            x0, x1 = sorted((m(xf), m(xf + END_PLATE)))
            prism_y(self, [(x0, z0), (x1, z0), (x1, z1), (x0, z1)],
                    y - END_PLATE_WIDTH / 2, y + END_PLATE_WIDTH / 2)  # fmt: skip
            # bolt rows: two above the rafter top flange line's underside,
            # the rest spread down the haunch
            rows = [z1 - 70.0, z1 - 70.0 - BOLT_PITCH]
            n_low = max(2, int((rows[-1] - z0 - 60.0) // (2 * BOLT_PITCH)))
            rows += [z0 + 60.0 + j * (rows[-1] - BOLT_PITCH - z0 - 60.0) / max(1, n_low - 1)
                     for j in range(n_low)]  # fmt: skip
            for z in rows:
                for dy in (-BOLT_GAUGE / 2, BOLT_GAUGE / 2):
                    self.bolts.append((m(xf + END_PLATE), m(xf - 14.0), y + dy, z))
        # apex: two end plates meeting on x = S / 2
        xm = S / 2
        zt = top(xm) + 30.0
        zb_ = bottom(xm) - APEX_HAUNCH_EST
        for x0, x1 in ((xm - 20.0, xm), (xm, xm + 20.0)):
            prism_y(self, [(x0, zb_), (x1, zb_), (x1, zt), (x0, zt)],
                    y - END_PLATE_WIDTH / 2, y + END_PLATE_WIDTH / 2)  # fmt: skip
        for z in (
            zt - 70.0,
            zt - 70.0 - BOLT_PITCH,
            zb_ + 60.0,
            zb_ + 60.0 + BOLT_PITCH,
        ):
            for dy in (-BOLT_GAUGE / 2, BOLT_GAUGE / 2):
                self.bolts.append((xm - 20.0, xm + 20.0, y + dy, z))
        self.paint("#5b6066")


class Bolts(Part):
    """Hexagon bolts with nuts along X (ISO 4014 / 4032 ``HEX`` sizes), one
    per (x_head, x_nut, y, z) in ``bolts``."""

    def __init__(self, bolts, size=CONNECTION_BOLT):
        for xh, xn, y, z in bolts:
            _bolt_x(self, xh, xn, y, z, size)
        self.paint("#2b2b2b")


def place_frame_connections(asm, g: PortalGeometry, y: float, label="0"):
    """Haunches, end plates (``haunches_plates_<label>``) and their M24
    bolts (``bolts_<label>``) on grid line ``y``. Returns the
    ``FrameConnections`` (its ``bolts``, ``haunch_length``, ``haunch_depth``)."""
    fc = _named(FrameConnections(g, y), f"haunches_plates_{label}")
    asm.ground(fc)
    asm.ground(_named(Bolts(fc.bolts, CONNECTION_BOLT), f"bolts_{label}"))
    return fc


class Angle(Part):
    """Equal angle ``a`` x ``a`` x ``t`` along +Z (``length``)."""

    def __init__(self, a, t, length):
        from cadbuildr.foundation import Extrusion, Sketch

        from .elements import polygon

        sk = Sketch(self.xy())
        pts = [(0, 0), (a, 0), (a, t), (t, t), (t, a), (0, a)]
        self.add_operation(Extrusion(polygon(sk, pts), float(length)))
        self.paint("#5b6066")


def place_flybraces(
    asm,
    g: PortalGeometry,
    y: float,
    purlins: PurlinLayout,
    haunch_length: float,
    label="0",
) -> int:
    """Flybraces (``FLYBRACE`` angles) from the rafter bottom flange up to
    the purlin just past the haunch end, both sides of the rafter on both
    slopes of the frame on grid line ``y``. Named
    ``flybrace_<label>_a|b-|+``; returns the count (4)."""
    S, E, t = g.span, g.eaves, g.theta
    c, s_ = math.cos(t), math.sin(t)
    dr = g.rafter_section
    hb, ph = dr["h"], purlins.depth
    a, tt = FLYBRACE
    k = purlins.per_slope
    j = max(1, round(haunch_length * 1.1 / (g.slope / k)))
    u = j * g.slope / k
    n = 0
    for sx, x0 in ((1.0, 0.0), (-1.0, S)):
        xp = x0 + sx * u * c
        zr = E + u * s_
        zb = zr - hb / 2 / c
        zp = zr + (hb / 2 + ph / 2) / c
        for dy in (-1.0, 1.0):
            a0 = (xp, y + dy * dr["tw"], zb + 20.0)
            b0 = (xp, y + dy * FLYBRACE_REACH, zp - ph / 2)
            ln = math.dist(a0, b0)
            fb = _named(Angle(a, tt, ln),
                        f"flybrace_{label}_{'a' if sx > 0 else 'b'}{'-' if dy < 0 else '+'}")  # fmt: skip
            d = [(b0[q] - a0[q]) / ln for q in range(3)]
            asm.ground(fb, at=a0, z_axis=d, x_axis=(1.0, 0.0, 0.0))
            n += 1
    return n


def place_roof_bracing(
    asm, g: PortalGeometry, y0: float, y1: float, start: int = 0,
    section: str = BRACING_SECTION,
) -> int:  # fmt: skip
    """Roof X-bracing between grid lines ``y0`` and ``y1``: two panels per
    slope in the rafter-top plane. Named ``roof_brace_<start + k>``; returns
    the count (8)."""
    S, E, t = g.span, g.eaves, g.theta
    hb = g.rafter_section["h"]
    c = math.cos(t)
    n = 0
    for sx, x0 in ((1.0, 0.0), (-1.0, S)):
        pts = [(x0 + sx * f * S / 2, E + f * g.rise) for f in (0.08, 0.5, 0.95)]
        for (xa, za), (xb, zb) in zip(pts, pts[1:]):
            za += hb / 2 / c
            zb += hb / 2 / c
            for ya, yb in ((y0, y1), (y1, y0)):
                a0, b0 = (xa, ya, za), (xb, yb, zb)
                m = _named(_hollow_member(section, math.dist(a0, b0)),
                           f"roof_brace_{start + n}")  # fmt: skip
                _ground_member(asm, m, a0, b0)
                n += 1
    return n


def place_wall_bracing(
    asm, g: PortalGeometry, y0: float, y1: float, start: int = 0,
    section: str = BRACING_SECTION,
) -> int:  # fmt: skip
    """Wall X-bracing between grid lines ``y0`` and ``y1`` on both long
    walls, base to just under the eaves. Named ``wall_brace_<start + k>``;
    returns the count (4)."""
    n = 0
    for x in (0.0, g.span):
        for ya, yb in ((y0, y1), (y1, y0)):
            a0, b0 = (x, ya, 150.0), (x, yb, g.eaves - 300.0)
            m = _named(
                _hollow_member(section, math.dist(a0, b0)), f"wall_brace_{start + n}"
            )
            _ground_member(asm, m, a0, b0, depth=(1.0, 0.0, 0.0))
            n += 1
    return n


# --------------------------------------------------------------------------- #
# doors
# --------------------------------------------------------------------------- #


class RollerShutterCurtain(Part):
    """Closed curtain of 75 mm slats (grooves): X along the wall (centred
    on x = 0), z = 0 the floor, the curtain face on y = 0 running into +Y."""

    def __init__(self, W, H):
        from .elements import prism_y

        g = SHUTTER_SLAT
        n = int(H // g)
        # outline with a notch per slat joint at the edge
        right = [(W / 2 + 20, 0.0)]
        for i in range(1, n + 1):
            z = i * g
            right += [(W / 2 + 20, z - 4), (W / 2 + 14, z - 2), (W / 2 + 20, z)]
        pts = [(-W / 2 - 20, 0.0)] + right + [(-W / 2 - 20, n * g)]
        prism_y(self, pts, 0.0, 12.0)
        # slat ribs (proud) so the curtain reads as slats
        for i in range(1, n):
            z = i * g
            prism_y(self, [(-W / 2 - 20, z - 6), (W / 2 + 20, z - 6), (W / 2 + 20, z + 6),
                           (-W / 2 - 20, z + 6)], -6.0, 0.0)  # fmt: skip
        self.paint("#c9ccce")


class RollerShutterFrame(Part):
    """Guides, hood (coil box) and bottom rail of a ``W`` x ``H`` shutter,
    in the same frame as ``RollerShutterCurtain``."""

    def __init__(self, W, H):
        from .elements import prism_x
        from .fitout import _slab

        gd, gw = SHUTTER_GUIDE
        hd, hh = SHUTTER_HOOD_EST
        for s in (-1, 1):
            x0 = s * (W / 2) + (0 if s > 0 else -gw)
            _slab(self, x0, x0 + gw, -20.0, gd - 20.0, 0.0, H + 50.0)
        # hood (coil box) over the opening, outside the guides, chamfered
        # at its outer bottom edge: (y, z) profile across the wall
        z0 = H + 50.0
        pts = [(gd - 20.0, z0), (gd - 20.0, z0 + hh), (gd - 20.0 - hd, z0 + hh),
               (gd - 20.0 - hd, z0 + 0.45 * hh), (gd - 20.0 - hd + 0.4 * hh, z0)]  # fmt: skip
        prism_x(self, pts, -W / 2 - SHUTTER_SIDE_ROOM, W / 2 + SHUTTER_SIDE_ROOM)
        _slab(self, -W / 2, W / 2, -25.0, 25.0, 0.0, 60.0)  # bottom rail
        _slab(
            self, W / 2 - 400, W / 2 - 250, -45.0, -25.0, 900.0, 960.0
        )  # lock / handle
        self.paint("#6d7378")


@dataclass(frozen=True)
class ShutterOpening:
    """The framed opening ``place_roller_shutter`` made: plan x of its
    two sides (side room included) and the header height."""

    x0: float
    x1: float
    head: float


def place_roller_shutter(
    asm, g: PortalGeometry, y: float, x_centre: float, size=ROLLER_DOOR
) -> ShutterOpening:
    """A framed roller shutter in the gable on grid line ``y``, facing -Y:
    ``DOOR_FRAMING`` posts up to the rafter and a header over the hood,
    the slatted curtain and its guides / hood. ``size`` is the clear
    opening W x H. Parts: ``door_post_0|1``, ``door_header``,
    ``roller_shutter_curtain``, ``roller_shutter_guides_hood``."""
    Wd, Hd = size
    bc = g.column_section["b"]
    post = _hollow(DOOR_FRAMING)
    yg = y - bc / 2 - post["b"] / 2
    xl, xr = (
        x_centre - Wd / 2 - SHUTTER_SIDE_ROOM,
        x_centre + Wd / 2 + SHUTTER_SIDE_ROOM,
    )
    for j, x in enumerate((xl, xr)):
        xf = x - post["h"] / 2 if j == 0 else x + post["h"] / 2
        top = g.rafter_underside(xf)
        m = _named(_hollow_member(DOOR_FRAMING, top), f"door_post_{j}")
        _ground_member(asm, m, (xf, yg, 0.0), (xf, yg, top), depth=(1.0, 0.0, 0.0))
    zh = Hd + SHUTTER_HOOD_EST[1] + 120.0
    m = _named(_hollow_member(DOOR_FRAMING, xr - xl), "door_header")
    _ground_member(asm, m, (xl, yg, zh), (xr, yg, zh))
    y_face = y - bc / 2 - post["b"] - SHUTTER_GUIDE[0]
    asm.ground(_named(RollerShutterCurtain(Wd, Hd), "roller_shutter_curtain"),
               at=(x_centre, y_face, 0.0))  # fmt: skip
    asm.ground(_named(RollerShutterFrame(Wd, Hd), "roller_shutter_guides_hood"),
               at=(x_centre, y_face, 0.0))  # fmt: skip
    return ShutterOpening(xl, xr, zh)


def place_personnel_door(
    asm, y: float, wall_x: float, rail_depth: float, sheet_depth: float,
    size=PERSONNEL_DOOR,
) -> Tuple[float, float]:  # fmt: skip
    """A personnel door set (``fitout.EntranceDoor``) centred on ``y`` in a
    long wall facing +X, whose sheet bed (outer rail face) is ``wall_x``:
    two ``RAIL_SECTION`` jambs inside, the door set outside the sheet.
    Parts: ``pdoor_jamb_0|1``, ``personnel_door``. Returns the frame W x H."""
    from .fitout import EntranceDoor

    pw, ph = size
    for j, yy in enumerate((y - pw / 2 - 50.0, y + pw / 2 + 50.0)):
        m = _named(_hollow_member(RAIL_SECTION, ph + 100.0), f"pdoor_jamb_{j}")
        _ground_member(asm, m, (wall_x - rail_depth / 2, yy, 0.0),
                       (wall_x - rail_depth / 2, yy, ph + 100.0), depth=(1.0, 0.0, 0.0))  # fmt: skip
    dset = _named(EntranceDoor(width=pw, height=ph), "personnel_door")
    asm.ground(dset, at=(wall_x + sheet_depth + 2.0, y, 0.0),
               z_axis=(0.0, 0.0, 1.0), x_axis=(0.0, 1.0, 0.0))  # fmt: skip
    return (pw, ph)


# --------------------------------------------------------------------------- #
# envelope: cladding, rooflights, ridge, rainwater
# --------------------------------------------------------------------------- #


def clad_wall(
    asm, name: str, profile: str, x_face: float, y_lo: float, y_hi: float,
    z0: float, height: float, outward: float, openings: Sequence = (),
):  # fmt: skip
    """A ``cladding.TrapezoidalSheet`` run on a long wall: sheet bed on
    plane x = ``x_face`` facing ``outward`` (-1 side a, +1 side b), from
    ``y_lo`` to ``y_hi``, ``height`` up from ``z0``. ``openings`` are
    (u0, v0, u1, v1) in the sheet's frame (u from the run centre)."""
    from .cladding import TrapezoidalSheet

    sh = _named(TrapezoidalSheet(profile=profile, width=y_hi - y_lo, length=height,
                                 openings=list(openings) or None), name)  # fmt: skip
    asm.ground(sh, at=(x_face, (y_lo + y_hi) / 2, z0), z_axis=(outward, 0.0, 0.0),
               x_axis=(0.0, outward, 0.0))  # fmt: skip
    return sh


def clad_gable(
    asm, g: PortalGeometry, name: str, profile: str, y_face: float, outward: float,
    z0: float, wall_offset: float, purlin_depth: float, openings: Sequence = (),
):  # fmt: skip
    """A raking ``TrapezoidalSheet`` gable on plane y = ``y_face`` facing
    ``outward``, between the long-wall sheet beds (``wall_offset`` outside
    the column lines), its top following the roof sheet bed."""
    from .cladding import TrapezoidalSheet

    S = g.span
    x_a = -wall_offset
    Wg = S + 2 * wall_offset
    h_eaves = g.sheet_bed(x_a, purlin_depth) - z0
    h_apex = g.sheet_bed(S / 2, purlin_depth) - z0
    top = [(-Wg / 2, h_eaves), (0.0, h_apex), (Wg / 2, h_eaves)]
    sh = _named(TrapezoidalSheet(profile=profile, width=Wg, length=h_apex + 10.0, top=top,
                                 openings=list(openings) or None), name)  # fmt: skip
    asm.ground(sh, at=(S / 2, y_face, z0), z_axis=(0.0, outward, 0.0),
               x_axis=(-outward, 0.0, 0.0))  # fmt: skip
    return sh


@dataclass(frozen=True)
class RoofEaves:
    """Where the roof sheets start: plan x of the side-a eaves edge
    (side b mirrors it), its height, the sheet length eaves to ridge and
    the wall-bed offset outside the column lines it was derived from."""

    x: float
    z: float
    slope_length: float
    wall_offset: float


def roof_eaves(
    g: PortalGeometry, wall_offset: float, purlin_depth: float, profile: str
) -> RoofEaves:
    """Roof sheet eaves oversailing the wall sheet by ``EAVES_OVERSAIL``."""
    from .cladding import sheet_profile

    prof = sheet_profile(profile)
    t = g.theta
    x_e = -wall_offset - prof.height - EAVES_OVERSAIL
    z_e = g.sheet_bed(0.0, purlin_depth) + x_e * math.tan(t)
    return RoofEaves(x_e, z_e, (g.span / 2 - x_e) / math.cos(t) - 5.0, wall_offset)


def _slope_frame(g, eaves, side):
    sx = 1.0 if side == "a" else -1.0
    xe = eaves.x if side == "a" else g.span - eaves.x
    s, c = math.sin(g.theta), math.cos(g.theta)
    return sx, xe, (-sx * s, 0.0, c), (0.0, -sx, 0.0)


def clad_roof_slope(
    asm, g: PortalGeometry, eaves: RoofEaves, side: str, y_lo: float, y_hi: float,
    profile: str,
):  # fmt: skip
    """One roof slope (``side`` "a" or "b") of ``TrapezoidalSheet``, ribs
    down the slope, from ``y_lo`` to ``y_hi``. Named ``roof_sheet_<side>``."""
    from .cladding import TrapezoidalSheet

    sx, xe, zax, xax = _slope_frame(g, eaves, side)
    rs = _named(TrapezoidalSheet(profile=profile, width=y_hi - y_lo,
                                 length=eaves.slope_length), f"roof_sheet_{side}")  # fmt: skip
    asm.ground(rs, at=(xe, (y_lo + y_hi) / 2, eaves.z), z_axis=zax, x_axis=xax)
    return rs


def place_rooflight(
    asm, g: PortalGeometry, eaves: RoofEaves, side: str, y: float, profile: str,
    name: str, length: float = SKYLIGHT_LENGTH,
):  # fmt: skip
    """A translucent sheet one cover wide, ``length`` down the slope,
    centred on ``y`` part-way up roof slope ``side``, lying on the sheets."""
    from .cladding import TrapezoidalSheet, sheet_profile

    prof = sheet_profile(profile)
    s, c = math.sin(g.theta), math.cos(g.theta)
    sx, xe, zax, xax = _slope_frame(g, eaves, side)
    sk = _named(TrapezoidalSheet(profile=prof.name, width=prof.cover, length=length,
                                 color="#d9eef7"), name)  # fmt: skip
    u0 = eaves.slope_length * 0.45
    p0 = (xe + sx * u0 * c - sx * s * 1.5, y, eaves.z + u0 * s + c * 1.5)
    asm.ground(sk, at=p0, z_axis=zax, x_axis=xax)
    return sk


def place_ridge_cap(
    asm, g: PortalGeometry, y_lo: float, y_hi: float, purlin_depth: float, profile: str
):
    """``cladding.RidgeCap`` over the apex from ``y_lo`` to ``y_hi``."""
    from .cladding import RidgeCap, sheet_profile

    prof = sheet_profile(profile)
    rc = _named(RidgeCap(length=y_hi - y_lo, angle=180.0 - 2 * g.pitch), "ridge_cap")
    asm.ground(rc, at=(g.span / 2, y_lo, g.sheet_bed(g.span / 2, purlin_depth) + prof.height + 4.0),
               z_axis=(0.0, 0.0, 1.0), x_axis=(0.0, 1.0, 0.0))  # fmt: skip
    return rc


def place_gutter(
    asm, g: PortalGeometry, eaves: RoofEaves, side: str, y_lo: float, y_hi: float,
    ground_z: float, profile: str, size: str = "R150", downpipe: float = 100.0,
) -> int:  # fmt: skip
    """``cladding.HalfRoundGutter`` along the ``side`` eaves from ``y_lo`` to
    ``y_hi`` with a ``Downpipe`` 400 in from each end down to ``ground_z``.
    Named ``gutter_<side>``, ``downpipe_<side>_s`` (y_lo end) /
    ``_n`` (y_hi end). Returns the downpipe count."""
    from .cladding import Downpipe, HalfRoundGutter, sheet_profile

    prof = sheet_profile(profile)
    if side == "a":
        xw, xax, y_start = -eaves.wall_offset - prof.height, (0.0, 1.0, 0.0), y_lo
    else:
        xw, xax, y_start = (
            g.span + eaves.wall_offset + prof.height,
            (0.0, -1.0, 0.0),
            y_hi,
        )
    gt = _named(HalfRoundGutter(size=size, length=y_hi - y_lo), f"gutter_{side}")
    zg = eaves.z - 40.0
    asm.ground(gt, at=(xw, y_start, zg), z_axis=(0.0, 0.0, 1.0), x_axis=xax)
    r = (gt.width - 17.0) / 2
    xo = xw - r if side == "a" else xw + r
    for end, yy in (("s", y_lo + 400.0), ("n", y_hi - 400.0)):
        dp = _named(Downpipe(diameter=downpipe, length=zg - r - ground_z),
                    f"downpipe_{side}_{end}")  # fmt: skip
        asm.ground(dp, at=(xo, yy, zg - r))
    return 2


# --------------------------------------------------------------------------- #
# checks and drawings
# --------------------------------------------------------------------------- #


def portal_rules_of_thumb(
    span: float, eaves: float, pitch: float, bay: float, purlin_spacing: float
) -> List[Finding]:
    """SteelConstruction.info rules of thumb for a pitched portal frame
    (screening, not code compliance): span, pitch, frame spacing, span /
    eaves height, purlin spacing along the slope and span vs 5 x the
    column height."""

    def band(item, v, lo, hi, unit=""):
        return Finding(item, v, f"{lo:g}..{hi:g}{unit}", lo - 1e-9 <= v <= hi + 1e-9,
                       SHED_SOURCE)  # fmt: skip

    S, E = float(span), float(eaves)
    return [
        band("portal span", S, *PORTAL_SPAN),
        band("roof pitch", float(pitch), *PORTAL_PITCH, " deg"),
        band("frame spacing", float(bay), *PORTAL_BAY),
        band("span / eaves height", round(S / E, 2), *SPAN_TO_EAVES),
        Finding("purlin spacing", round(purlin_spacing), f"<= {PURLIN_MAX_SPACING:.0f}",
                purlin_spacing <= PURLIN_MAX_SPACING + 1e-6, "Metsec / SCI [S128][S126]"),
        Finding("span vs 5 x column height (first-order plastic)", S, f"<= {5 * E:.0f}",
                S <= 5 * E + 1e-6, SHED_SOURCE),
    ]  # fmt: skip


def grid_plan_svg(
    span: float,
    bays: int,
    bay: float,
    pitch: float,
    purlin_spacing: float,
    column: str = "HEA 300",
    title: Optional[str] = None,
) -> str:
    """Grid plan of a portal-frame building on equal bays: frame lines
    1.., column lines A / B, columns as I sections, purlins dashed, bay and
    span dimensions (mm, 1:100)."""
    from .steel.standards import I_SECTIONS

    S, B = float(span), float(bay)
    L = bays * B
    c = I_SECTIONS[column]
    h, b = c["h"], c["b"]
    m = 2500.0
    x0, w, hgt = -m, S + 2 * m, L + 2 * m
    el = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w / 100:.1f}mm" height="{hgt / 100:.1f}mm" '
          f'viewBox="{x0} {-(L + m)} {w} {hgt}">', f'<rect x="{x0}" y="{-(L + m)}" width="{w}" height="{hgt}" fill="white"/>']  # fmt: skip

    def ln(xa, ya, xb, yb, sw, dash=""):
        el.append(f'<line x1="{xa:.1f}" y1="{-ya:.1f}" x2="{xb:.1f}" y2="{-yb:.1f}" stroke="black" '
                  f'stroke-width="{sw}"{dash}/>')  # fmt: skip

    def txt(x, y, s, size=300):
        el.append(f'<text x="{x:.1f}" y="{-y:.1f}" font-family="Helvetica, Arial, sans-serif" font-size="{size}" '
                  f'text-anchor="middle" dominant-baseline="middle">{s}</text>')  # fmt: skip

    dash = ' stroke-dasharray="400 150 60 150"'
    for i in range(bays + 1):
        y = i * B
        ln(-m / 2, y, S + m / 2, y, 13, dash)
        el.append(
            f'<circle cx="{-m * 0.7:.1f}" cy="{-y:.1f}" r="250" fill="white" stroke="black" stroke-width="25"/>'
        )
        txt(-m * 0.7, y, str(i + 1))
        for x in (0.0, S):
            # flanges along X (the frame plane), web along Y
            el.append(
                f'<rect x="{x - h / 2:.1f}" y="{-y - b / 2:.1f}" width="{h:.1f}" height="{b:.1f}" fill="black"/>'
            )
    for k, x in enumerate((0.0, S)):
        ln(x, -m / 2, x, L + m / 2, 13, dash)
        el.append(
            f'<circle cx="{x:.1f}" cy="{m * 0.7:.1f}" r="250" fill="white" stroke="black" stroke-width="25"/>'
        )
        txt(x, -m * 0.7, "AB"[k])
    # purlins (plan projection), dashed
    kp = max(1, round(S / 2 / (purlin_spacing * math.cos(math.radians(pitch)))))
    for j in range(1, 2 * kp):
        x = j * S / (2 * kp)
        ln(x, 0, x, L, 13, ' stroke-dasharray="120 120"')
    # dimensions: bays on the east, span on the south
    yd = -m * 0.35
    ln(0, yd, S, yd, 18)
    txt(S / 2, yd - 250, f"{S:.0f}", 260)
    xd = S + m * 0.35
    for i in range(bays):
        ln(xd, i * B, xd, (i + 1) * B, 18)
        txt(xd + 450, (i + 0.5) * B, f"{B:.0f}", 260)
    txt(S / 2, L + m * 0.55,
        title or f"Steel shed {S / 1000:g} x {L / 1000:g} m, {pitch:g} deg, 1:100", 330)  # fmt: skip
    el.append("</svg>")
    return "\n".join(el) + "\n"


__all__ = [
    "PORTAL_BAY",
    "PORTAL_PITCH",
    "PORTAL_SPAN",
    "AnchorBolts",
    "Angle",
    "Bolts",
    "FrameConnections",
    "PortalGeometry",
    "PurlinLayout",
    "RailLayout",
    "RoofEaves",
    "RollerShutterCurtain",
    "RollerShutterFrame",
    "ShutterOpening",
    "SlabAndPads",
    "clad_gable",
    "clad_roof_slope",
    "clad_wall",
    "grid_plan_svg",
    "place_flybraces",
    "place_frame_connections",
    "place_gable_rails",
    "place_gutter",
    "place_personnel_door",
    "place_portal_frame",
    "place_purlins",
    "place_ridge_cap",
    "place_roller_shutter",
    "place_rooflight",
    "place_roof_bracing",
    "place_side_rails",
    "place_wall_bracing",
    "portal_rules_of_thumb",
    "roof_eaves",
]

"""Fit-out parts that make a shell a home: glazed windows, an entrance door
set, a kitchen run, sanitaryware, furniture, an exterior steel stair and
pier foundations ([S143]-[S152]).

Each catalogue item mimics a named product and cites its published sizes;
the few sizes a maker does not print carry an ``_EST`` name and a reason.

Frames (mm, Z up, z = 0 the floor the item stands on):

* furniture / sanitaryware / kitchen: X along the wall the item backs onto
  (centred), Y from the back face (y = 0) into the room. ``back`` anchor
  (``PlaneFace``, -Y) at the back-bottom centre.
* ``GlazedWindow`` / ``EntranceDoor``: X along the wall (centred), Y into
  the building from the clear opening's outer plane (y = 0), z = 0 the
  bottom of the clear opening. ``seat`` (``PlaneFace``, -Z) there.
* ``ExteriorStair``: X along the climb from the first riser (x = 0), Y
  across (centred), z = 0 grade; the top landing runs from ``run`` to
  ``run + landing``. ``foot`` (``PlaneFace``, -Z) at x = y = z = 0.
* ``PierFooting``: centred, z = 0 the pier top (where the casting sits).

Place them with ``Assembly.ground(item, at=..., z_axis=(0, 0, 1),
x_axis=...)``: the item's +Y then points along ``z_axis x x_axis``.
"""

from __future__ import annotations

import math
from typing import List, Optional, Sequence, Tuple

from cadbuildr.foundation import Assembly, Circle, Extrusion, Part, Point, Sketch
from cadbuildr.foundation.library import Num, OneOf, assembly, part

from . import standards as std
from .codes import CODES, FlightPlan, stair_steps
from .elements import ArchitectureError, box, face, prism_x, prism_y

# --- colours (viewer only) ----------------------------------------------- #
WHITE_LAMINATE = "#f1efe9"
WORKTOP = "#2f2f31"
SANITARY = "#fbfbfb"
CHROME = "#b9bec4"
FABRIC = "#56606b"
OAK = "#c49a6c"
LINEN = "#e8e2d6"
DUVET = "#8fa7b8"
GALVANISED = "#a7adb0"
PAINTED_STEEL = "#33393d"
DOOR_LEAF_COLOR = "#2c3e50"

# --- kitchen: IKEA METOD + EKBACKEN [S143] --------------------------------- #
METOD_BASE = (600.0, 600.0, 800.0)  # W x D (with suspension rail) x H
METOD_LEG = 80.0  # METOD leg
METOD_WALL = (600.0, 376.0, 800.0)  # wall cabinet W x D (with rail) x H
WORKTOP_DEPTH, WORKTOP_THICK = 635.0, 28.0  # EKBACKEN
WORKTOP_HEIGHT = METOD_LEG + METOD_BASE[2] + WORKTOP_THICK  # 908 (derived)
# Worktop to wall-cabinet underside: not an IKEA figure; 500 is the usual
# splash-back gap (estimate, the METOD planner leaves it to the user)
WALL_CABINET_GAP_EST = 500.0
DOOR_GAP_KITCHEN = 3.0  # door reveal drawn between fronts (estimate)

# --- sanitaryware [S144][S145][S146] -------------------------------------- #
# Roca The Gap close-coupled WC 342477: projection 650, width 365, height
# 790; cistern 360 x 150 x 390; pan rim 400
WC_PROJECTION, WC_WIDTH, WC_HEIGHT, WC_RIM = 650.0, 365.0, 790.0, 400.0
WC_CISTERN = (360.0, 150.0, 390.0)
# Ideal Standard i.life A 55 cm pedestal basin: 550 x 440, rim 850
BASIN = (550.0, 440.0)
BASIN_RIM = 850.0
BASIN_BOWL_EST = 140.0  # bowl depth not printed (estimate)
# Monza MZQ90T quadrant enclosure: tray 900 x 900 x 40, enclosure 1900,
# 6 mm glass; the quadrant radius is not printed: 550 (estimate)
SHOWER_TRAY = (900.0, 900.0, 40.0)
SHOWER_HEIGHT = 1900.0
SHOWER_GLASS = 6.0
SHOWER_RADIUS_EST = 550.0

# --- furniture: IKEA [S147] ---------------------------------------------- #
# MALM high bed 140 x 200: 2090 long, 1560 wide, headboard 1000, footboard 380
MALM = dict(length=2090.0, width=1560.0, head=1000.0, foot=380.0)
MATTRESS_EST = 180.0  # mattress thickness (MALM takes any; estimate)
# KLIPPAN 2-seat: 1800 x 880 x 660, seat 430 high, 540 deep
KLIPPAN = dict(width=1800.0, depth=880.0, height=660.0, seat=430.0, seat_depth=540.0)
KLIPPAN_ARM_EST = 160.0  # arm width not printed (estimate)
# MELLTORP table 125 x 75, 74 high
MELLTORP = dict(length=1250.0, width=750.0, height=740.0)
TABLE_TOP_EST = 25.0  # top thickness not printed (estimate)
TABLE_LEG_EST = 45.0

# --- entrance door set ----------------------------------------------------- #
DOOR_HANDLE_HEIGHT_EST = 1000.0  # lever height above the threshold (estimate)

# --- exterior steel stair [S148] ------------------------------------- #
# Lionweld Kennedy 35BP tread: depth 274, bearing bars 30 x 5 at 38 c/c
TREAD_DEPTH, TREAD_BAR, TREAD_BAR_T, TREAD_BAR_PITCH = 274.0, 30.0, 5.0, 38.0
# No published standard stringer for a ~3 m external stair: a 250 x 12 flat
# plate stringer is a common fabricator choice (estimate)
STRINGER_DEPTH_EST, STRINGER_T_EST = 250.0, 12.0
STAIR_POST_EST = 80.0  # SHS landing posts (estimate)
RAIL_BAR = 40.0  # guard rails / handrail (same as std.HANDRAIL_SECTION)
GUARD_INFILL_SPACING = 100.0  # < 4 in (102) sphere: IRC R312.1.3 [S6]
STAIR_GUARD_TARGET = 900.0  # top rail aimed at, clipped into the handrail band

# --- pier foundations: Discover Containers worked example [S149] --------- #
PIER_DIAMETER = 305.0  # 12 in
FOOTING_WIDTH = 965.0  # 38 in square
# footing thickness >= max(width / 3, 6 in) [S149]
FOOTING_THICK = max(FOOTING_WIDTH / 3, 152.0)
FOOTING_DEPTH = 914.0  # underside below grade in that example (frost zone)
PIER_ABOVE_GRADE_EST = 300.0  # blogs say 150-300, no authority (estimate)
PIER_PLATE = (250.0, 250.0, 20.0)  # embed plate the casting is welded to (estimate)


def _slab(p: Part, x0, x1, y0, y1, z0, z1, cut=False):
    box(p, (x0, y0, z0), (x1, y1, z1), cut=cut)


def _cyl(p: Part, x, y, r, z0, z1, cut=False):
    s = Sketch(p.xy())
    p.add_operation(Extrusion(Circle(Point(s, x, y), r), float(z1), float(z0), cut=cut))


def _back(p: Part):
    face(p, "back", (0.0, 0.0, 0.0), z_axis=(0.0, -1.0, 0.0))


def _named(p, name: str):
    p.name.value = name  # type: ignore[attr-defined]
    return p


# --------------------------------------------------------------------------- #
# windows and doors
# --------------------------------------------------------------------------- #


class _WindowFrame(Part):
    def __init__(self, W, H, mullions, sill_out):
        f, d = std.FRAME_WIDTH, std.FRAME_DEPTH
        y0, y1 = 10.0, 10.0 + d  # set 10 in from the opening's outer plane
        _slab(self, -W / 2, W / 2, y0, y1, 0.0, f)  # bottom
        _slab(self, -W / 2, W / 2, y0, y1, H - f, H)  # head
        _slab(self, -W / 2, -W / 2 + f, y0, y1, f, H - f)
        _slab(self, W / 2 - f, W / 2, y0, y1, f, H - f)
        for k in range(1, mullions + 1):
            x = -W / 2 + k * W / (mullions + 1)
            _slab(self, x - f / 2, x + f / 2, y0, y1, f, H - f)
        # pressed-steel external sill, 30 thick, 40 past each jamb
        if sill_out > 0:
            _slab(self, -W / 2 - 40.0, W / 2 + 40.0, -sill_out, y0, -30.0, 0.0)
        self.paint(std.FRAME)


class _Pane(Part):
    def __init__(self, W, H, mullions):
        f = std.FRAME_WIDTH
        yc = 10.0 + std.FRAME_DEPTH / 2
        n = mullions + 1
        for k in range(n):
            xa = -W / 2 + f + k * (W - 2 * f) / n
            xb = xa + (W - 2 * f) / n
            pad = f / 2 if mullions else 0.0
            _slab(
                self,
                xa + (pad if k else 0.0),
                xb - (pad if k < n - 1 else 0.0),
                yc - std.GLASS / 2,
                yc + std.GLASS / 2,
                f,
                H - f,
            )
        self.paint(std.GLAZING)


@assembly(
    category="Architecture",
    name="Glazed window",
    standard="Aluminium window: 60 mm frame, 70 deep, 4-16-4 double glazing, pressed sill",
)
class GlazedWindow(Assembly):
    """A fixed / casement window filling a clear opening: frame
    (``std.FRAME_WIDTH`` face, ``std.FRAME_DEPTH`` deep), a mullion every
    ``max_pane`` of width, a 24 mm double-glazed unit (``std.GLASS``) and a
    pressed-steel external sill projecting ``sill_out``.

    Args:
        width, height: the clear opening it fills.
        max_pane: widest pane before a mullion is added.
        sill_out: sill projection outside the opening plane (0 = none).
    """

    def __init__(
        self,
        width: Num(min=300, max=4000, step=10) = std.WINDOW_WIDTH,
        height: Num(min=300, max=3000, step=10) = std.WINDOW_HEIGHT,
        max_pane: Num(min=400, max=3000, step=10) = 900.0,
        sill_out: Num(min=0, max=200, step=5) = 60.0,
    ):
        super().__init__()
        W, H = float(width), float(height)
        m = max(0, math.ceil(W / float(max_pane)) - 1)
        self.mullions = m
        fr = _named(_WindowFrame(W, H, m, float(sill_out)), "frame")
        face(fr, "seat", (0.0, 0.0, 0.0), z_axis=(0.0, 0.0, -1.0))
        self.ground(fr)
        self.ground(_named(_Pane(W, H, m), "glass"))
        self.width, self.height = W, H


class _DoorSet(Part):
    def __init__(self, W, H):
        f, d, g = std.FRAME_WIDTH, std.FRAME_DEPTH, std.DOOR_GAP
        y0 = 10.0
        _slab(self, -W / 2, -W / 2 + f, y0, y0 + d, 0.0, H)
        _slab(self, W / 2 - f, W / 2, y0, y0 + d, 0.0, H)
        _slab(self, -W / 2 + f, W / 2 - f, y0, y0 + d, H - f, H)
        # threshold
        _slab(self, -W / 2 + f, W / 2 - f, -20.0, y0 + d, 0.0, 15.0)
        self.paint(std.FRAME)


class _Leaf(Part):
    def __init__(self, W, H):
        f, g = std.FRAME_WIDTH, std.DOOR_GAP
        t = std.DOOR_LEAF
        y0 = 10.0 + (std.FRAME_DEPTH - t) / 2
        x0, x1 = -W / 2 + f + g, W / 2 - f - g
        z0, z1 = 15.0 + g, H - f - g
        _slab(self, x0, x1, y0, y0 + t, z0, z1)
        # recessed vision-panel slot (glass part fills it)
        vx = x0 + 0.62 * (x1 - x0)
        _slab(
            self, vx, vx + 120.0, y0 - 1, y0 + t + 1, z0 + 300.0, z1 - 300.0, cut=True
        )
        self.paint(DOOR_LEAF_COLOR)
        self.vision = (vx, vx + 120.0, y0, y0 + t, z0 + 300.0, z1 - 300.0)
        self.leaf = (x0, x1, y0, y0 + t)


class _Lever(Part):
    def __init__(self, leaf):
        x0, x1, y0, y1 = leaf
        z = DOOR_HANDLE_HEIGHT_EST
        xh = x0 + 70.0  # lever on the lock side, 70 in from the edge
        for ya, yb in ((y0 - 55.0, y0), (y1, y1 + 55.0)):
            yr = (ya, ya + 15.0) if ya < y0 else (yb - 15.0, yb)
            _slab(self, xh - 10, xh + 10, ya, yb, z - 10, z + 10)  # spindle rose
            _slab(self, xh - 10, xh + 130, yr[0], yr[1], z - 9, z + 9)  # lever
        _slab(self, xh - 15, xh + 15, y0 - 3, y0, z - 260, z - 180)  # cylinder rose
        self.paint(CHROME)


class _Vision(Part):
    def __init__(self, v):
        x0, x1, y0, y1, z0, z1 = v
        _slab(self, x0, x1, (y0 + y1) / 2 - 4, (y0 + y1) / 2 + 4, z0, z1)
        self.paint(std.GLAZING)


@assembly(
    category="Architecture",
    name="Entrance door set",
    standard="Steel-faced entrance door: frame, leaf with vision panel, lever handle",
)
class EntranceDoor(Assembly):
    """A door set filling a clear opening ``width`` x ``height``: frame
    (``std.FRAME_WIDTH``), threshold, a 40 mm leaf (``std.DOOR_LEAF``) with
    ``std.DOOR_GAP`` reveals, a slim vision panel and a lever handle at
    ``DOOR_HANDLE_HEIGHT_EST``.

    Args:
        width, height: the clear opening (US 36 x 80 in by default [S14]).
    """

    def __init__(
        self,
        width: Num(min=600, max=2000, step=10) = std.DOOR_LEAF_WIDTH,
        height: Num(min=1800, max=3000, step=10) = std.DOOR_LEAF_HEIGHT,
    ):
        super().__init__()
        W, H = float(width), float(height)
        fr = _named(_DoorSet(W, H), "frame")
        face(fr, "seat", (0.0, 0.0, 0.0), z_axis=(0.0, 0.0, -1.0))
        self.ground(fr)
        leaf = _named(_Leaf(W, H), "leaf")
        self.ground(leaf)
        self.ground(_named(_Vision(leaf.vision), "vision_panel"))
        self.ground(_named(_Lever(leaf.leaf), "lever"))
        self.width, self.height = W, H
        self.clear_width = leaf.leaf[1] - leaf.leaf[0]


# --------------------------------------------------------------------------- #
# kitchen
# --------------------------------------------------------------------------- #


class _Carcasses(Part):
    def __init__(self, n, wall_units):
        w, d, h = METOD_BASE
        L = n * w
        z0 = METOD_LEG
        # plinth recessed 60 from the fronts, carcasses, then the fronts
        _slab(self, -L / 2, L / 2, 0.0, d - 60.0, 0.0, z0)
        _slab(self, -L / 2, L / 2, 0.0, d - 20.0, z0, z0 + h)
        g = DOOR_GAP_KITCHEN
        for k in range(n):
            x = -L / 2 + k * w
            # a drawer front over a door on every unit
            _slab(self, x + g, x + w - g, d - 20.0, d - 1.0, z0 + g, z0 + 600.0 - g)
            _slab(self, x + g, x + w - g, d - 20.0, d - 1.0, z0 + 600.0 + g, z0 + h - g)
        if wall_units:
            wd = METOD_WALL[1]
            zw = WORKTOP_HEIGHT + WALL_CABINET_GAP_EST
            _slab(self, -L / 2, L / 2, 0.0, wd - 20.0, zw, zw + METOD_WALL[2])
            for k in range(n):
                x = -L / 2 + k * w
                _slab(
                    self,
                    x + g,
                    x + w - g,
                    wd - 20.0,
                    wd - 1.0,
                    zw + g,
                    zw + METOD_WALL[2] - g,
                )
        self.paint(WHITE_LAMINATE)


class _Worktop(Part):
    def __init__(self, n):
        L = n * METOD_BASE[0]
        z1 = WORKTOP_HEIGHT
        _slab(self, -L / 2, L / 2, 0.0, WORKTOP_DEPTH, z1 - WORKTOP_THICK, z1)
        # hob (black glass) on the second unit
        x = -L / 2 + 1.5 * METOD_BASE[0]
        _slab(self, x - 290, x + 290, 60.0, 580.0, z1, z1 + 6.0)
        self.paint(WORKTOP)


class _SinkAndHandles(Part):
    def __init__(self, n):
        w, d, h = METOD_BASE
        L = n * w
        z1 = WORKTOP_HEIGHT
        x = -L / 2 + (n - 0.5) * w  # sink over the last unit
        _slab(self, x - 250, x + 250, 90.0, 520.0, z1 - 8.0, z1 + 2.0)
        _slab(self, x - 225, x + 225, 115.0, 495.0, z1 - 160.0, z1 + 3.0, cut=True)
        _cyl(self, x, 50.0, 14.0, z1, z1 + 300.0)  # tap column
        _slab(self, x - 10, x + 10, 50.0, 230.0, z1 + 280.0, z1 + 300.0)  # spout
        for k in range(n):
            xc = -L / 2 + (k + 0.5) * w
            for zc in (METOD_LEG + 560.0, METOD_LEG + h - 40.0):
                _slab(self, xc - 160, xc + 160, d - 1.0, d + 25.0, zc - 6.0, zc + 6.0)
        self.paint(CHROME)


@assembly(
    category="Architecture",
    name="Kitchen run",
    standard="IKEA METOD 60 cm units, EKBACKEN worktop (908 worktop height)",
)
class KitchenRun(Assembly):
    """A straight kitchen run of ``units`` IKEA METOD base cabinets
    (600 x 600 x 800 on 80 legs [S143]) under an EKBACKEN worktop (635 deep,
    28 thick) at 908, a hob, an inset sink with tap, bar handles and
    METOD wall cabinets (600 x 376 x 800) ``WALL_CABINET_GAP_EST`` above.

    Args:
        units: 60 cm base units in the run.
        wall_units: add the wall cabinets.
    """

    def __init__(
        self,
        units: Num(min=2, max=8, step=1, unit=None, integer=True) = 4,
        wall_units: bool = True,
    ):
        super().__init__()
        n = int(units)
        c = _named(_Carcasses(n, wall_units), "carcasses")
        _back(c)
        self.ground(c)
        self.ground(_named(_Worktop(n), "worktop"))
        self.ground(_named(_SinkAndHandles(n), "sink_tap_handles"))
        self.length, self.depth, self.worktop_height = (
            n * METOD_BASE[0],
            WORKTOP_DEPTH,
            WORKTOP_HEIGHT,
        )


# --------------------------------------------------------------------------- #
# sanitaryware
# --------------------------------------------------------------------------- #


@part(
    category="Architecture", name="WC (close-coupled)", standard="Roca The Gap 342477"
)
class WC(Part):
    """Close-coupled WC after Roca The Gap 342477 [S144]: 650 projection,
    365 wide, 790 high, cistern 360 x 150 x 390, rim 400. Pedestal, bowl,
    seat and cistern."""

    def __init__(self):
        P, W, H, R = WC_PROJECTION, WC_WIDTH, WC_HEIGHT, WC_RIM
        cw, cd, ch = WC_CISTERN
        # pedestal: side profile (y, z), narrower than the bowl
        prism_x(self, [(cd, 0.0), (P - 230.0, 0.0), (P - 120.0, R - 120.0),
                       (cd, R - 120.0)], -110.0, 110.0)  # fmt: skip
        # bowl: rounded front drawn as a chamfered box
        prism_x(self, [(cd - 10, R - 140.0), (P - 60.0, R - 140.0), (P, R - 60.0),
                       (P, R), (cd - 10, R)], -W / 2, W / 2)  # fmt: skip
        _slab(
            self, -W / 2 + 20, W / 2 - 20, cd + 30, P - 40, R + 5, R + 35
        )  # seat + lid
        _slab(self, -cw / 2, cw / 2, 0.0, cd, H - ch, H)  # cistern
        _cyl(self, 0.0, cd / 2, 22.0, H, H + 8.0)  # flush button
        self.paint(SANITARY)
        _back(self)
        self.projection, self.width, self.height = P, W, H


@part(
    category="Architecture",
    name="Pedestal basin",
    standard="Ideal Standard i.life A 55 cm",
)
class Basin(Part):
    """Pedestal basin after Ideal Standard i.life A 55 cm [S145]: 550 x 440,
    rim at 850, with its bowl, pedestal and a monobloc tap."""

    def __init__(self):
        w, d = BASIN
        z1 = BASIN_RIM
        _slab(self, -w / 2, w / 2, 0.0, d, z1 - 160.0, z1)
        _slab(
            self,
            -w / 2 + 50,
            w / 2 - 50,
            110.0,
            d - 45.0,
            z1 - BASIN_BOWL_EST,
            z1 + 1,
            cut=True,
        )
        prism_x(self, [(20.0, 0.0), (220.0, 0.0), (200.0, z1 - 160.0),
                       (20.0, z1 - 160.0)], -90.0, 90.0)  # fmt: skip
        self.paint(SANITARY)
        _back(self)


class _BasinTap(Part):
    def __init__(self):
        z1 = BASIN_RIM
        _cyl(self, 0.0, 70.0, 16.0, z1, z1 + 160.0)
        _slab(self, -9, 9, 70.0, 175.0, z1 + 140.0, z1 + 160.0)
        _slab(self, -6, 6, 50.0, 70.0, z1 + 150.0, z1 + 210.0)
        self.paint(CHROME)


class _Tray(Part):
    def __init__(self):
        a, b, t = SHOWER_TRAY
        r = SHOWER_RADIUS_EST
        self._quadrant(self, a, b, r, 0.0, t)
        self.paint(SANITARY)

    @staticmethod
    def _quadrant(p, a, b, r, z0, z1, inset=0.0):
        """Quadrant outline in the tray frame (corner at x = -a/2, y = 0)."""
        from .elements import polygon

        x0 = -a / 2
        pts = [(x0 + inset, inset), (x0 + a - inset, inset), (x0 + a - inset, b - r)]
        cx, cy = x0 + a - r, b - r
        for i in range(1, 8):
            t = math.pi / 2 * i / 8
            pts.append((cx + (r - inset) * math.cos(t), cy + (r - inset) * math.sin(t)))
        pts += [(x0 + a - r, b - inset), (x0 + inset, b - inset)]
        sk = Sketch(p.xy())
        p.add_operation(Extrusion(polygon(sk, pts), float(z1), float(z0)))


class _Enclosure(Part):
    def __init__(self):
        a, b, t = SHOWER_TRAY
        r, g = SHOWER_RADIUS_EST, SHOWER_GLASS
        x0 = -a / 2
        # glass on the two open sides, rounded corner as facets
        pts_o, pts_i = [(x0 + a, 0.0), (x0 + a, b - r)], [
            (x0 + a - g, 0.0),
            (x0 + a - g, b - r),
        ]
        cx, cy = x0 + a - r, b - r
        for i in range(1, 8):
            u = math.pi / 2 * i / 8
            pts_o.append((cx + r * math.cos(u), cy + r * math.sin(u)))
            pts_i.append((cx + (r - g) * math.cos(u), cy + (r - g) * math.sin(u)))
        pts_o.append((x0, b))
        pts_i.append((x0, b - g))
        from .elements import polygon

        sk = Sketch(self.xy())
        self.add_operation(
            Extrusion(polygon(sk, pts_o + pts_i[::-1]), t + SHOWER_HEIGHT, t)
        )
        self.paint(std.GLAZING)


class _ShowerKit(Part):
    def __init__(self):
        a, b, t = SHOWER_TRAY
        x = -a / 2 + 200.0
        _slab(self, x - 12, x + 12, 0.0, 30.0, t + 900.0, t + 2000.0)  # riser rail
        _cyl(self, x, 130.0, 110.0, t + 1990.0, t + 2005.0)  # rain head
        _slab(self, x - 8, x + 8, 20.0, 130.0, t + 1995.0, t + 2005.0)
        _slab(self, x - 40, x + 40, 0.0, 70.0, t + 1000.0, t + 1060.0)  # valve
        self.paint(CHROME)


@assembly(
    category="Architecture",
    name="Shower",
    standard="Monza MZQ90T 900 quadrant enclosure + tray",
)
class Shower(Assembly):
    """Quadrant shower after the Monza MZQ90T [S146]: 900 x 900 x 40 tray,
    1900 high 6 mm glass enclosure (radius ``SHOWER_RADIUS_EST``), riser
    rail, rain head and valve. Frame: X along the back wall (centred), Y
    out from it; the tray's other back edge is on x = -450."""

    def __init__(self):
        super().__init__()
        tr = _named(_Tray(), "tray")
        _back(tr)
        self.ground(tr)
        self.ground(_named(_Enclosure(), "enclosure"))
        self.ground(_named(_ShowerKit(), "riser_kit"))


@assembly(
    category="Architecture",
    name="Basin with tap",
    standard="Ideal Standard i.life A 55 cm",
)
class BasinSet(Assembly):
    """``Basin`` plus its monobloc tap."""

    def __init__(self):
        super().__init__()
        b = _named(Basin(), "basin")
        self.ground(b)
        self.ground(_named(_BasinTap(), "tap"))


# --------------------------------------------------------------------------- #
# furniture
# --------------------------------------------------------------------------- #


class _BedFrame(Part):
    def __init__(self):
        L, W, hh, fh = MALM["length"], MALM["width"], MALM["head"], MALM["foot"]
        t = 40.0
        _slab(self, -W / 2, W / 2, 0.0, t, 0.0, hh)  # headboard
        _slab(self, -W / 2, W / 2, L - t, L, 0.0, fh)  # footboard
        _slab(self, -W / 2, -W / 2 + t, t, L - t, 60.0, fh)  # side rails
        _slab(self, W / 2 - t, W / 2, t, L - t, 60.0, fh)
        self.paint(OAK)


class _Mattress(Part):
    def __init__(self):
        L, W = MALM["length"], MALM["width"]
        z0 = MALM["foot"] - 120.0  # slats 120 under the rail top (estimate)
        _slab(self, -W / 2 + 45, W / 2 - 45, 45.0, L - 45.0, z0, z0 + MATTRESS_EST)
        zt = z0 + MATTRESS_EST
        for s in (-1, 1):  # two pillows
            _slab(self, s * 360 - 300, s * 360 + 300, 80.0, 480.0, zt, zt + 120.0)
        self.paint(LINEN)


class _Duvet(Part):
    def __init__(self):
        L, W = MALM["length"], MALM["width"]
        zt = MALM["foot"] - 120.0 + MATTRESS_EST
        _slab(self, -W / 2 + 30, W / 2 - 30, 620.0, L - 50.0, zt, zt + 60.0)
        self.paint(DUVET)


@assembly(
    category="Architecture",
    name="Bed (MALM 140 x 200)",
    standard="IKEA MALM high bed frame 140 x 200",
)
class Bed(Assembly):
    """Double bed after IKEA MALM 140 x 200 [S147]: 2090 x 1560, headboard
    1000, footboard 380; mattress, pillows and duvet. Headboard on y = 0."""

    def __init__(self):
        super().__init__()
        f = _named(_BedFrame(), "frame")
        _back(f)
        self.ground(f)
        self.ground(_named(_Mattress(), "mattress"))
        self.ground(_named(_Duvet(), "duvet"))
        self.length, self.width = MALM["length"], MALM["width"]


@part(
    category="Architecture",
    name="Sofa (KLIPPAN 2-seat)",
    standard="IKEA KLIPPAN 2-seat sofa",
)
class Sofa(Part):
    """Two-seat sofa after IKEA KLIPPAN [S147]: 1800 x 880 x 660, seat 430
    high and 540 deep; arms ``KLIPPAN_ARM_EST``. Back on y = 0."""

    def __init__(self):
        W, D, H = KLIPPAN["width"], KLIPPAN["depth"], KLIPPAN["height"]
        s, sd, a = KLIPPAN["seat"], KLIPPAN["seat_depth"], KLIPPAN_ARM_EST
        _slab(self, -W / 2, W / 2, 0.0, D, 110.0, s - 120.0)  # base on feet
        _slab(self, -W / 2, W / 2, 0.0, D - sd, s - 120.0, H)  # back
        _slab(self, -W / 2, -W / 2 + a, D - sd, D, s - 120.0, H - 60.0)  # arms
        _slab(self, W / 2 - a, W / 2, D - sd, D, s - 120.0, H - 60.0)
        ci = (W - 2 * a) / 2
        for k in range(2):  # two seat cushions with a 10 mm split
            x0 = -W / 2 + a + k * ci
            _slab(self, x0 + 5, x0 + ci - 5, D - sd, D - 10.0, s - 120.0, s)
        for x in (-W / 2 + 40, W / 2 - 40):
            for y in (40.0, D - 40.0):
                _slab(self, x - 20, x + 20, y - 20, y + 20, 0.0, 110.0)  # feet
        self.paint(FABRIC)
        _back(self)
        self.width, self.depth = W, D


@part(
    category="Architecture",
    name="Table (MELLTORP 125 x 75)",
    standard="IKEA MELLTORP table",
)
class DiningTable(Part):
    """Four-seat table after IKEA MELLTORP [S147]: 1250 x 750, 740 high.
    Frame: centred on the origin (``back`` at its -Y edge)."""

    def __init__(self):
        L, W, H = MELLTORP["length"], MELLTORP["width"], MELLTORP["height"]
        t, g = TABLE_TOP_EST, TABLE_LEG_EST
        _slab(self, -L / 2, L / 2, 0.0, W, H - t, H)
        for x in (-L / 2 + 30, L / 2 - 30 - g):
            for y in (30.0, W - 30.0 - g):
                _slab(self, x, x + g, y, y + g, 0.0, H - t)
        self.paint(WHITE_LAMINATE)
        _back(self)
        self.length, self.width = L, W


# --------------------------------------------------------------------------- #
# exterior steel stair
# --------------------------------------------------------------------------- #


def _grating(p: Part, x0, x1, y0, y1, z_top):
    """Open grating panel: bearing bars TREAD_BAR deep at TREAD_BAR_PITCH
    running along X, drawn as one comb extrusion, plus two edge flats."""
    from .elements import polygon

    n = max(2, int((y1 - y0) // TREAD_BAR_PITCH))
    pitch = (y1 - y0 - TREAD_BAR_T) / (n - 1)
    zb = z_top - TREAD_BAR
    pts = [(y0, zb)]
    for k in range(n):
        ya = y0 + k * pitch
        pts += [(ya, z_top), (ya + TREAD_BAR_T, z_top)]
        if k < n - 1:
            pts += [(ya + TREAD_BAR_T, zb + 6.0), (ya + pitch, zb + 6.0)]
    pts.append((y1, zb))
    sk = Sketch(p.yz())
    p.add_operation(Extrusion(polygon(sk, pts), float(x1), float(x0)))
    _slab(p, x0, x0 + 6.0, y0, y1, zb, z_top)  # nosing / end flats
    _slab(p, x1 - 6.0, x1, y0, y1, zb, z_top)


class _Treads(Part):
    def __init__(self, fp: FlightPlan, w, run, landing, reach):
        n, r, g = fp.risers, fp.riser, fp.going
        t = STRINGER_T_EST
        for i in range(1, n):
            # each tread TREAD_DEPTH deep: overlaps the one below by the
            # difference with the going
            xa = i * g - TREAD_DEPTH
            _grating(self, xa, i * g, -w / 2 + t, w / 2 - t, i * r)
        _grating(self, run, run + landing, -w / 2 - reach, w / 2, n * r)
        self.paint(GALVANISED)


class _StairSteel(Part):
    def __init__(self, fp: FlightPlan, w, run, landing, reach, gf, gl, flight_guards,
                 landing_guards):  # fmt: skip
        n, r, g = fp.risers, fp.riser, fp.going
        H = n * r
        t, D = STRINGER_T_EST, STRINGER_DEPTH_EST
        dz = D / math.cos(math.atan2(r, g))
        up = 20.0  # stringer top above the nosing line
        x_top0 = -(r + up) * g / r
        x_bot0 = (dz - up - r) * g / r
        for y in (-w / 2, w / 2 - t):
            prism_y(self, [(x_top0, 0.0), (x_bot0, 0.0), (run, H + up - dz),
                           (run, H + up)], y, y + t)  # fmt: skip
        # landing frame: edge plates 150 deep round the grating
        e = 150.0
        y_lo = -w / 2 - reach
        for y0, y1 in ((y_lo, y_lo + t), (w / 2 - t, w / 2)):
            _slab(self, run, run + landing, y0, y1, H - e, H - TREAD_BAR)
        for x0 in (run, run + landing - t):
            _slab(self, x0, x0 + t, y_lo, w / 2, H - e, H - TREAD_BAR)
        # landing posts to grade on the open (+y) side and against the wall
        p = STAIR_POST_EST
        for x in (run, run + landing - p):
            for y in (y_lo, w / 2 - p):
                _slab(self, x, x + p, y, y + p, 0.0, H - e)
        rb = RAIL_BAR
        # flight guards: rails parallel to the pitch line, posts every ~1.2 m
        for side in flight_guards:
            y = -w / 2 - rb if side == "-y" else w / 2
            k = int(gf // GUARD_INFILL_SPACING)
            for j in range(1, k + 1):
                h = gf if j == k else j * GUARD_INFILL_SPACING
                prism_y(self, [(0.0, r + h - rb), (run, H + h - rb), (run, H + h),
                               (0.0, r + h)], y, y + rb)  # fmt: skip
            m = max(1, math.ceil(run / 1200.0))
            for j in range(m + 1):
                x = j * (run - rb) / m
                zl = r + x * r / g
                _slab(self, x, x + rb, y, y + rb, zl - 200.0, zl + gf)
        # landing guards (floor-guard height)
        kl = int(gl // GUARD_INFILL_SPACING)
        hs = [gl if j == kl else j * GUARD_INFILL_SPACING for j in range(1, kl + 1)]
        if "+y" in landing_guards:
            y = w / 2
            for h in hs:
                _slab(self, run, run + landing, y, y + rb, H + h - rb, H + h)
            for x in (run, run + landing - rb):
                _slab(self, x, x + rb, y, y + rb, H - e, H + gl)
        if "end" in landing_guards:
            x = run + landing
            for h in hs:
                _slab(self, x, x + rb, y_lo, w / 2 + rb, H + h - rb, H + h)
            _slab(self, x, x + rb, y_lo, y_lo + rb, H - e, H + gl)
        self.paint(PAINTED_STEEL)


class _StairPads(Part):
    def __init__(self, fp: FlightPlan, w, run, landing, reach):
        g = fp.going
        _slab(self, -g - 300.0, 300.0, -w / 2 - 200, w / 2 + 200, -300.0, 0.0)
        p = STAIR_POST_EST
        for x in (run, run + landing - p):
            for y in (-w / 2 - reach, w / 2 - p):
                _slab(self, x - 150, x + p + 150, y - 150, y + p + 150, -400.0, 0.0)
        self.paint(std.CONCRETE)


@assembly(
    category="Architecture",
    name="Exterior steel stair",
    standard="Straight steel stair with grating treads, top landing and guards, to a code profile",
)
class ExteriorStair(Assembly):
    """A straight external steel stair from grade to ``rise`` with a top
    landing, laid out by ``codes.stair_steps(rise, code, use)``: flat-plate
    stringers (``STRINGER_DEPTH_EST``), 274 deep grating treads after the
    Lionweld Kennedy 35BP [S148], a grating landing on SHS posts, concrete
    pads, and guards at the code's stair / floor guard heights with rails
    at < 4 in (``GUARD_INFILL_SPACING``). The flight guard's top rail is the
    handrail, so it sits inside the code's handrail band.

    Args:
        rise: grade to the landing top (the upper floor).
        code / use: stair rule profile (IRC house by default).
        width: flight width (raised to the code minimum).
        landing: landing length along the climb (>= the code landing).
        reach: landing widened toward -Y by this much (to meet a wall the
            flight stands off from).
        flight_guards: guarded flight sides, ``"-y"`` / ``"+y"``.
        landing_guards: guarded landing edges, ``"+y"`` / ``"end"``.
    """

    def __init__(
        self,
        rise: Num(min=500, max=3658, step=10) = 3000.0,
        code: OneOf[CODES] = "IRC",
        use: str = "house",
        width: Num(min=600, max=2000, step=10) = std.STAIR_WIDTH,
        landing: Num(min=600, max=4000, step=10) = 1200.0,
        reach: Num(min=0, max=1000, step=10) = 0.0,
        flight_guards: Sequence[str] = ("-y", "+y"),
        landing_guards: Sequence[str] = ("+y", "end"),
    ):
        super().__init__()
        fp = stair_steps(float(rise), code, use, width=float(width))
        if len(fp.flights) != 1:
            raise ArchitectureError(
                f"ExteriorStair is a single straight flight: {fp.risers} risers need "
                f"{len(fp.flights)} flights under {fp.rule.source}"
            )
        rule = fp.rule
        w, R = fp.width, float(reach)
        L = max(float(landing), fp.landing)
        run = (fp.risers - 1) * fp.going
        # flight guard = handrail: the stair guard minimum, inside the band
        gf = max(rule.stair_guard or 0.0, rule.handrail[0] if rule.handrail else 0.0)
        gf = max(
            gf, min(STAIR_GUARD_TARGET, rule.handrail[1] if rule.handrail else 1e9)
        )
        gl = rule.floor_guard or gf
        self.plan, self.width, self.run, self.landing = fp, w, run, L
        self.rise = fp.risers * fp.riser
        self.guard_flight, self.guard_landing = gf, gl
        tr = _named(_Treads(fp, w, run, L, R), "treads")
        face(tr, "foot", (0.0, 0.0, 0.0), z_axis=(0.0, 0.0, -1.0))
        self.ground(tr)
        steel = _StairSteel(
            fp, w, run, L, R, gf, gl, tuple(flight_guards), tuple(landing_guards)
        )
        self.ground(_named(steel, "steel"))
        self.ground(_named(_StairPads(fp, w, run, L, R), "pads"))

    def check(self):
        from .codes import Finding

        fp, rule = self.plan, self.plan.rule
        out = [
            Finding("riser", round(fp.riser, 1), f"<= {rule.max_riser:.0f}",
                    fp.riser <= rule.max_riser + 1e-6, rule.source),
            Finding("going", fp.going, f">= {rule.min_going:.0f}",
                    fp.going >= rule.min_going - 1e-6, rule.source),
            Finding("tread depth (nosing overlap)", TREAD_DEPTH, f">= going {fp.going:.0f}",
                    TREAD_DEPTH >= fp.going, "Lionweld 35BP [S148]"),
            Finding("flight width", fp.width, f">= {rule.min_width:.0f}",
                    fp.width >= rule.min_width - 1e-6, rule.source),
            Finding("landing length", self.landing, f">= {fp.landing:.0f}",
                    self.landing >= fp.landing - 1e-6, rule.source),
        ]  # fmt: skip
        if rule.stair_guard:
            out.append(Finding("flight guard", self.guard_flight, f">= {rule.stair_guard:.0f}",
                               self.guard_flight >= rule.stair_guard - 1e-6, rule.source))  # fmt: skip
        if rule.handrail:
            lo, hi = rule.handrail
            out.append(Finding("handrail (guard top rail)", self.guard_flight, f"{lo:.0f}..{hi:.0f}",
                               lo - 1e-6 <= self.guard_flight <= hi + 1e-6, rule.source))  # fmt: skip
        if rule.floor_guard:
            out.append(Finding("landing guard", self.guard_landing, f">= {rule.floor_guard:.0f}",
                               self.guard_landing >= rule.floor_guard - 1e-6, rule.source))  # fmt: skip
        return out


# --------------------------------------------------------------------------- #
# foundations
# --------------------------------------------------------------------------- #


@part(
    category="Architecture",
    name="Pier footing",
    standard="Round concrete pier on a square spread footing (container corner casting)",
)
class PierFooting(Part):
    """A Ø ``PIER_DIAMETER`` concrete pier on a ``FOOTING_WIDTH`` square
    footing ``FOOTING_THICK`` thick with its underside ``FOOTING_DEPTH``
    below grade [S149], the pier ``above_grade`` proud, topped by an embed
    plate the corner casting is welded to. ``piers`` > 1 puts that many
    piers ``spacing`` apart along Y on one longer footing (two castings of
    neighbouring boxes). Frame: z = 0 the pier top, grade at -above_grade.

    Args:
        above_grade: pier top above grade.
        piers: piers on this footing (along Y).
        spacing: pier centre spacing.
    """

    def __init__(
        self,
        above_grade: Num(min=0, max=1500, step=10) = PIER_ABOVE_GRADE_EST,
        piers: Num(min=1, max=4, step=1, unit=None, integer=True) = 1,
        spacing: Num(min=0, max=3000, step=1) = 0.0,
    ):
        a = float(above_grade)
        n, s = int(piers), float(spacing)
        ys = [(k - (n - 1) / 2) * s for k in range(n)]
        zf = -a - FOOTING_DEPTH
        half = FOOTING_WIDTH / 2
        _slab(self, -half, half, ys[0] - half, ys[-1] + half, zf, zf + FOOTING_THICK)
        for y in ys:
            _cyl(self, 0.0, y, PIER_DIAMETER / 2, zf + FOOTING_THICK, -PIER_PLATE[2])
        self.paint(std.CONCRETE)
        self.pier_ys = ys
        face(self, "top", (0.0, 0.0, 0.0))


class _EmbedPlates(Part):
    def __init__(self, ys):
        px, py, pt = PIER_PLATE
        for y in ys:
            _slab(self, -px / 2, px / 2, y - py / 2, y + py / 2, -pt, 0.0)
        self.paint(PAINTED_STEEL)


__all__ = [
    "Basin",
    "BasinSet",
    "Bed",
    "DiningTable",
    "EntranceDoor",
    "ExteriorStair",
    "FOOTING_DEPTH",
    "FOOTING_THICK",
    "FOOTING_WIDTH",
    "GlazedWindow",
    "KitchenRun",
    "PIER_ABOVE_GRADE_EST",
    "PIER_DIAMETER",
    "PierFooting",
    "Shower",
    "Sofa",
    "WC",
    "WORKTOP_HEIGHT",
]

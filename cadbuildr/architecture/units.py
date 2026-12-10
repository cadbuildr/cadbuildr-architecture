"""Dwelling units: ``UnitType("2b4p")`` from the UK Nationally Described
Space Standard (NDSS 2015, Table 1 [S1]) expanded into rooms, the room
area / width checks, and the accessible bathroom template.

A unit type ``<b>b<p>p`` has ``b`` bedrooms and ``p`` bedspaces. A dwelling
with two or more bedspaces needs a double bedroom; the bedrooms are
``p - b`` doubles and ``2b - p`` singles (derived from the bedspace count).
NDSS is the cited floor for every jurisdiction: no other
national unit-size minimum was found, so a ``Building(units=...)`` under
``code="IBC"`` / ``"DE"`` is checked against NDSS and says so.

Layout of one unit strip (``unit_layout``), seen from above with the
building corridor to the north::

    corridor ---------------------------[front door]------
    | Bath  | Store |  |                                  |
    |-------+-------|  |                                  |
    |     Hall     [door]          Living / kitchen       |
    |---[d]---+--[d]---|                                  |
    | Bedroom | Bedroom|                                  |
    south facade (windows) ---------------------------------

Living / kitchen takes the west column at full depth (front door off the
corridor, windows on the facade); bedrooms line the facade east of it; a
hall joins them to the bath and the store along the corridor wall.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from cadbuildr.foundation import (
    Assembly,
    Circle,
    Extrusion,
    Part,
    Point,
    Sketch,
)
from cadbuildr.foundation.library import OneOf, assembly, part

from . import codes
from . import standards as std
from .codes import INCH, CodeError, Finding, UnknownCodeValue
from .elements import ArchitectureError, box, face

# --------------------------------------------------------------------------- #
# NDSS Table 1 [S1]
# --------------------------------------------------------------------------- #

# Minimum gross internal area (m2) by storeys in the dwelling (1, 2, 3);
# None = no NDSS row for that storey count.
NDSS_GIA: Dict[str, Tuple[Optional[float], Optional[float], Optional[float]]] = {
    "1b1p": (39.0, None, None),  # 37 with a shower room instead of a bath [S1]
    "1b2p": (50.0, 58.0, None),
    "2b3p": (61.0, 70.0, None),
    "2b4p": (70.0, 79.0, None),
    "3b4p": (74.0, 84.0, 90.0),
    "3b5p": (86.0, 93.0, 99.0),
    "3b6p": (95.0, 102.0, 108.0),
    "4b5p": (90.0, 97.0, 103.0),
    "4b6p": (99.0, 106.0, 112.0),
    "4b7p": (108.0, 115.0, 121.0),
    "4b8p": (117.0, 124.0, 130.0),
    "5b6p": (103.0, 110.0, 116.0),
    "5b7p": (112.0, 119.0, 125.0),
    "5b8p": (121.0, 128.0, 134.0),
    "6b7p": (116.0, 123.0, 129.0),
    "6b8p": (125.0, 132.0, 138.0),
}
NDSS_GIA_SHOWER_1B1P = 37.0  # [S1]
# Built-in storage (m2) by bedrooms; 1b1p 1.0, 1b2p 1.5 [S1]
NDSS_STORAGE = {1: 1.5, 2: 2.0, 3: 2.5, 4: 3.0, 5: 3.5, 6: 4.0}
NDSS_STORAGE_1B1P = 1.0
# Bedrooms [S1]
SINGLE_BEDROOM_AREA = 7.5  # m2
SINGLE_BEDROOM_WIDTH = 2150.0
DOUBLE_BEDROOM_AREA = 11.5  # m2
FIRST_DOUBLE_WIDTH = 2750.0  # one double at least this wide
OTHER_DOUBLE_WIDTH = 2550.0  # every other double
NDSS_SOURCE = "NDSS Table 1 [S1]"
# France (décence, décret 2002-120): one main room >= 9 m2 [S11]
FR_MAIN_ROOM_AREA = 9.0


# --------------------------------------------------------------------------- #
# Accessible bathroom template
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class BathroomTemplate:
    """An accessible bathroom: a turning circle beside a WC zone (no
    overlap assumed, so the room is conservative). All mm.

    ``room`` = (width, depth) inside the walls, derived as
    ``wc_zone + turning`` wide and ``max(turning, wc_zone_depth)`` deep.
    ``None`` values are not sourced and are reported as not modelled."""

    code: str
    turning: float  # turning-circle diameter
    wc_zone: float  # width of the WC zone measured from the side wall
    wc_zone_depth: Optional[float]  # from the rear wall; None = unknown
    wc_centre: float  # WC centreline to the side wall
    seat: float  # WC seat height
    grab_height: float  # grab-bar height
    side_bar: float  # side grab-bar length
    source: str

    @property
    def room(self) -> Tuple[float, float]:
        d = max(self.turning, self.wc_zone_depth or 0.0)
        return (self.wc_zone + self.turning, d)


# ADA 2010 [S10]: 60 in turning circle; WC clearance >= 60 in from the side
# wall x >= 56 in from the rear wall; centreline 16..18 in (17 in used, the
# middle); seat 17..19 in (18 in used); grab bars 33..36 in high (34.5 in,
# the middle), side bar >= 42 in long.
ADA_BATHROOM = BathroomTemplate(
    "US", 60 * INCH, 60 * INCH, 56 * INCH, 17 * INCH, 18 * INCH,
    34.5 * INCH, 42 * INCH, "ADA 2010 604 / 304 [S10]",
)  # fmt: skip
# ADM [S3][S4]: 1500 turning circle; WC centre 400 from the rail / wall; the
# WC zone is taken as twice that (derived); the Diagram 18 transfer space is
# not in the extractable text (unknown). Seat 480 (ambulant cubicle), grab
# rail at 680 (the lower of the 680 / 800 pair), 1465 rail length [S4].
ADM_BATHROOM = BathroomTemplate(
    "UK", 1500.0, 800.0, None, 400.0, 480.0, 680.0, 1465.0,
    "ADM vol 1 / vol 2 [S3][S4]",
)  # fmt: skip
BATHROOMS = {"IBC": ADA_BATHROOM, "IRC": ADA_BATHROOM, "UK": ADM_BATHROOM}


def bathroom_template(code: Optional[str] = None) -> BathroomTemplate:
    """The accessible bathroom of a jurisdiction (US: ADA, UK: ADM). DIN
    18040 (DE) and the French rules are not sourced: pass the bathroom size
    yourself (``UnitType(..., bathroom=(w, d))``)."""
    c = codes.resolve_code(code)
    if c not in BATHROOMS:
        raise UnknownCodeValue(
            f"no sourced accessible bathroom for {c} (DIN 18040 paywalled, French "
            "rules not searched): pass bathroom=(width, depth) in mm"
        )
    return BATHROOMS[c]


# --------------------------------------------------------------------------- #
# Unit types
# --------------------------------------------------------------------------- #

_TYPE = re.compile(r"^(\d)b(\d)p$")


@dataclass(frozen=True)
class RoomSpec:
    """One room of a unit program: ``kind`` is ``living`` / ``double`` /
    ``single`` / ``bath`` / ``store`` / ``hall``; ``area`` the least m2
    (``None`` = no sourced minimum); ``min_width`` mm (``None`` = none)."""

    name: str
    kind: str
    area: Optional[float]
    min_width: Optional[float]


@dataclass(frozen=True)
class UnitType:
    """A dwelling type from NDSS Table 1 [S1], e.g. ``UnitType("2b4p")``:
    2 bedrooms, 4 bedspaces, minimum GIA 70 m2 on one storey.

    Args:
        name: ``"<bedrooms>b<persons>p"`` (``1b1p`` .. ``6b8p``).
        storeys: storeys inside the dwelling (1 for a flat), picks the GIA column.
        shower: a 1b1p with a shower room instead of a bath (37 m2).
        bathroom: ``(width, depth)`` mm of the bathroom; ``None`` = the
            accessible template of the building's code.
    """

    name: str
    storeys: int = 1
    shower: bool = False
    bathroom: Optional[Tuple[float, float]] = None

    def __post_init__(self) -> None:
        m = _TYPE.match(str(self.name))
        if not m or self.name not in NDSS_GIA:
            raise ArchitectureError(
                f"unit type must be one of {sorted(NDSS_GIA)} (NDSS Table 1), got {self.name!r}"
            )
        if self.min_gia is None:
            raise ArchitectureError(
                f"NDSS has no {self.storeys}-storey {self.name} row (Table 1 [S1])"
            )

    @property
    def bedrooms(self) -> int:
        return int(self.name[0])

    @property
    def persons(self) -> int:
        return int(self.name[2])

    @property
    def doubles(self) -> int:
        return self.persons - self.bedrooms

    @property
    def singles(self) -> int:
        return self.bedrooms - self.doubles

    @property
    def min_gia(self) -> Optional[float]:
        """NDSS minimum gross internal area, m2 [S1]."""
        if self.name == "1b1p" and self.shower:
            return NDSS_GIA_SHOWER_1B1P
        if not 1 <= int(self.storeys) <= 3:
            return None
        return NDSS_GIA[self.name][int(self.storeys) - 1]

    @property
    def storage(self) -> float:
        """NDSS built-in storage, m2 [S1]."""
        if self.name == "1b1p":
            return NDSS_STORAGE_1B1P
        return NDSS_STORAGE[self.bedrooms]

    def program(self) -> List[RoomSpec]:
        """The rooms this type expands into, with their NDSS minimums."""
        out = [RoomSpec("Living/kitchen", "living", None, None)]
        for i in range(self.bedrooms):
            if i < self.doubles:
                w = FIRST_DOUBLE_WIDTH if i == 0 else OTHER_DOUBLE_WIDTH
                out.append(
                    RoomSpec(f"Bedroom {i + 1}", "double", DOUBLE_BEDROOM_AREA, w)
                )
            else:
                out.append(
                    RoomSpec(
                        f"Bedroom {i + 1}",
                        "single",
                        SINGLE_BEDROOM_AREA,
                        SINGLE_BEDROOM_WIDTH,
                    )
                )
        out.append(RoomSpec("Bath", "bath", None, None))
        out.append(RoomSpec("Store", "store", self.storage, None))
        out.append(RoomSpec("Hall", "hall", None, None))
        return out


def as_unit_type(u) -> UnitType:
    return u if isinstance(u, UnitType) else UnitType(str(u))


# --------------------------------------------------------------------------- #
# Layout of one unit
# --------------------------------------------------------------------------- #

UNIT_HALL = 1050.0  # ADM vol 1 corridor for 775 mm clear doors [S3]
DOOR_SETBACK = 300.0  # door edge to the wall it starts from (as Building)


@dataclass
class UnitPlan:
    """A laid-out unit (building frame, mm): its envelope, rooms and the
    offset of the front door's centre from the envelope's west edge."""

    label: str
    unit: UnitType
    x0: float
    y0: float
    x1: float
    y1: float
    rooms: list = field(default_factory=list)
    walls: list = field(default_factory=list)
    front_door: float = 0.0

    @property
    def gia(self) -> float:
        """Gross internal area, m2: to the inner faces of the envelope,
        partitions included (NDSS measuring rule [S1])."""
        return (self.x1 - self.x0) * (self.y1 - self.y0) / 1e6


@dataclass(frozen=True)
class UnitGeometry:
    """Column widths of a unit for a given depth (see ``unit_geometry``)."""

    bath: Tuple[float, float]
    hall: float
    store: float  # least store width
    beds: Tuple[float, ...]  # least bedroom widths
    bed_depth: float
    east: float  # least width of the bedroom / service column
    living: float  # least living width (front door + NDSS GIA)


def unit_geometry(
    unit: UnitType,
    depth: float,
    code: str,
    wall: float = std.INTERIOR_WALL,
    door: float = std.DOOR_WIDTH,
) -> UnitGeometry:
    """Least column widths of ``unit`` in a strip ``depth`` deep (clear),
    so that every room meets its NDSS area and width and the whole unit
    meets the NDSS GIA. Raises ``ArchitectureError`` when it cannot fit."""
    ti = float(wall)
    bw, bd = unit.bathroom or bathroom_template(code).room
    # hall: the code's dwelling corridor, at least UNIT_HALL (ADM vol 1:
    # 1050 lets the doors off it be 775 clear [S3]) and the door + jambs
    hall = max(
        codes.CORRIDORS.get((code, "house")) or std.CORRIDOR_WIDTH,
        UNIT_HALL,
        door + 2 * ti,
    )
    bed_depth = depth - bd - hall - 2 * ti
    beds = [r for r in unit.program() if r.kind in ("double", "single")]
    if bed_depth <= 0:
        raise ArchitectureError(
            f"a {depth:.0f} mm deep unit leaves no bedroom depth after the "
            f"{bd:.0f} mm bath band and the {hall:.0f} mm hall"
        )
    widths = tuple(max(r.min_width, r.area * 1e6 / bed_depth) for r in beds)
    store = max(unit.storage * 1e6 / bd, door + 2 * ti)
    east = max(sum(widths) + ti * (len(widths) - 1), bw + ti + store)
    living = max(
        door + 2 * DOOR_SETBACK, unit.min_gia * 1e6 / depth - ti - east
    )  # fmt: skip
    return UnitGeometry((bw, bd), hall, store, widths, bed_depth, east, living)


def unit_layout(
    unit: UnitType,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    code: str,
    label: str = "",
    wall: float = std.INTERIOR_WALL,
    door: Tuple[float, float] = (std.DOOR_WIDTH, std.DOOR_HEIGHT),
):
    """Lay ``unit`` out in the clear strip ``x0..x1`` x ``y0..y1`` (south
    facade at ``y0``, the building corridor at ``y1``). Returns a
    ``UnitPlan`` whose ``walls`` are ``building.WallPlan``s and ``rooms``
    ``building.Room``s."""
    from .building import Room, WallPlan
    from .elements import Opening

    ti = float(wall)
    g = unit_geometry(unit, y1 - y0, code, ti, door[0])
    W = x1 - x0
    if W < g.living + ti + g.east - 1e-6:
        raise ArchitectureError(
            f"{unit.name} needs {g.living + ti + g.east:.0f} mm of width, has {W:.0f}"
        )
    east = g.east  # spare width goes to the living / kitchen
    xa = x1 - east - ti  # living | east-column partition (west face)
    xb = xa + ti  # east column starts
    bw, bd = g.bath
    ys = y1 - bd  # service band south face
    yh1 = ys - ti  # hall north face
    yh0 = yh1 - g.hall  # hall south face
    yb = yh0 - ti  # bedrooms north face
    beds = [r for r in unit.program() if r.kind in ("double", "single")]
    # extra width goes to the bedrooms in proportion
    need = sum(g.beds) + ti * (len(beds) - 1)
    extra = max(0.0, east - need)
    bed_w = [w + extra * w / sum(g.beds) for w in g.beds]
    rooms = [Room("Living/kitchen", x0, y0, xa, y1, kind="living")]
    walls: List[WallPlan] = []
    dw, dh = door

    def _door(off):
        return Opening.door(off, storeys=None, width=dw, height=dh)

    # living | east column, door into the hall
    walls.append(
        WallPlan(
            (xa + ti / 2, y0), (0.0, 1.0), y1 - y0, ti,
            [_door((yh0 + yh1) / 2 - y0)], False,
        )
    )  # fmt: skip
    # bedrooms along the facade, doors off the hall (wall runs west so the
    # leaves swing south into the bedrooms)
    x = xb
    bed_doors = []
    for i, (r, w) in enumerate(zip(beds, bed_w)):
        rooms.append(Room(r.name, x, y0, x + w, yb, kind=r.kind))
        bed_doors.append(x + DOOR_SETBACK + dw / 2)
        if i < len(beds) - 1:
            walls.append(
                WallPlan((x + w + ti / 2, y0), (0.0, 1.0), yb - y0, ti, [], False)
            )
            x += w + ti
    walls.append(
        WallPlan(
            (x1, yb + ti / 2), (-1.0, 0.0), x1 - xb, ti,
            [_door(x1 - c) for c in bed_doors], False,
        )
    )  # fmt: skip
    rooms.append(Room("Hall", xb, yh0, x1, yh1, kind="hall"))
    # service band: bath (west) and store (east)
    xs = xb + bw
    t = bathroom_template(code) if unit.bathroom is None else None
    rooms.append(
        Room("Bath", xb, ys, xs, y1, kind="bath", circle=t.turning if t else None)
    )
    rooms.append(Room("Store", xs + ti, ys, x1, y1, kind="store"))
    # hall | bath wall runs east so the bath door swings north into the bath
    walls.append(
        WallPlan(
            (xb, ys - ti / 2), (1.0, 0.0), bw + ti / 2, ti,
            [_door(t.wc_zone + t.turning / 2 if t else bw / 2)], False,
        )
    )  # fmt: skip
    # hall | store wall runs west so the store door swings south into the hall
    walls.append(
        WallPlan(
            (x1, ys - ti / 2), (-1.0, 0.0), x1 - xs - ti / 2, ti,
            [_door((x1 - xs - ti / 2) / 2)], False,
        )
    )  # fmt: skip
    walls.append(WallPlan((xs + ti / 2, ys), (0.0, 1.0), bd, ti, [], False))
    _check_doors_fit(walls)
    return UnitPlan(label, unit, x0, y0, x1, y1, rooms, walls, DOOR_SETBACK + dw / 2)


def _check_doors_fit(walls) -> None:
    for wp in walls:
        for o in wp.openings:
            if (
                o.offset - o.width / 2 < -1e-6
                or o.offset + o.width / 2 > wp.length + 1e-6
            ):
                raise ArchitectureError(
                    f"a {o.width:.0f} mm door does not fit in a {wp.length:.0f} mm "
                    "unit partition: widen the unit"
                )


def unit_findings(plans: Sequence[UnitPlan], code: str) -> List[Finding]:
    """NDSS checks of laid-out units: GIA, storage, bedroom areas and
    widths [S1]; the bathroom turning circle; FR main room >= 9 m2 [S11]."""
    out: List[Finding] = []
    src = NDSS_SOURCE if code == "UK" else f"{NDSS_SOURCE}, cited floor for {code}"
    for up in plans:
        u, tag = up.unit, f"{up.label} {up.unit.name}".strip()
        out.append(
            Finding(f"{tag} GIA m2", up.gia, f">= {u.min_gia:g}",
                    up.gia >= u.min_gia - 1e-6, src)
        )  # fmt: skip
        for r in up.rooms:
            a = r.area_m2
            w = min(r.x1 - r.x0, r.y1 - r.y0)
            if r.kind == "store":
                out.append(
                    Finding(f"{tag} storage m2", a, f">= {u.storage:g}",
                            a >= u.storage - 1e-6, src)
                )  # fmt: skip
            elif r.kind in ("double", "single"):
                spec = next(s for s in u.program() if s.name == r.name)
                out.append(
                    Finding(f"{tag} {r.name} ({r.kind}) m2", a, f">= {spec.area:g}",
                            a >= spec.area - 1e-6, src)
                )  # fmt: skip
                out.append(
                    Finding(f"{tag} {r.name} width", w, f">= {spec.min_width:.0f}",
                            w >= spec.min_width - 1e-6, src)
                )  # fmt: skip
            elif r.kind == "bath" and r.circle:
                t = bathroom_template(code)
                out.append(
                    Finding(f"{tag} bath turning circle", w, f">= {r.circle:.0f}",
                            w >= r.circle - 1e-6, t.source)
                )  # fmt: skip
                if t.wc_zone_depth is None:
                    out.append(
                        Finding(f"{tag} bath WC transfer space", None,
                                "unknown (ADM Diagram 18 not extractable)", None, t.source)
                    )  # fmt: skip
            elif r.kind == "living" and code == "FR":
                out.append(
                    Finding(f"{tag} main room m2", a, f">= {FR_MAIN_ROOM_AREA:g}",
                            a >= FR_MAIN_ROOM_AREA - 1e-6, "décence [S11]")
                )  # fmt: skip
    return out


# --------------------------------------------------------------------------- #
# Accessible bathroom (3D template)
# --------------------------------------------------------------------------- #

# Viewer geometry, not code values (fixture sizes are not sourced; the
# heights and positions are): WC pan footprint, basin, bar section.
WC_PAN = (380.0, 700.0)  # width x projection from the rear wall
WC_CISTERN = (380.0, 180.0, 800.0)  # width x depth x top height
BASIN = (550.0, 450.0, 120.0)  # width x projection x thickness
BASIN_RIM = 34 * INCH  # ADA 606.3: rim <= 34 in; viewer only
GRAB_BAR = 35.0  # round bar diameter (viewer)
FLOOR_MARK = 5.0  # turning-circle mark thickness on the floor
FLOOR_TILE = "#d9d4c7"
SANITARY = "#f4f4f2"
STEEL = "#9aa1a8"
TURNING_MARK = "#4f8fd6"


class _Disc(Part):
    def __init__(self, diameter: float, color: str):
        s = Sketch(self.xy())
        c = Circle(Point(s, 0.0, 0.0), float(diameter) / 2)
        self.add_operation(Extrusion(c, FLOOR_MARK))
        self.paint(color)
        face(self, "seat", (0.0, 0.0, 0.0), z_axis=(0.0, 0.0, -1.0))


class _Box(Part):
    """A box sitting on its ``seat`` (the bottom face centre)."""

    def __init__(self, size: Sequence[float], color: str):
        w, d, h = (float(v) for v in size)
        box(self, (-w / 2, -d / 2, 0.0), (w / 2, d / 2, h))
        self.paint(color)
        face(self, "seat", (0.0, 0.0, 0.0), z_axis=(0.0, 0.0, -1.0))


@assembly(
    category="Architecture",
    name="AccessibleBathroom",
    standard="Accessible bathroom: ADA 2010 (US) / ADM (UK) turning circle, WC and grab bars",
    configurations={
        "ADA (US)": dict(code="IBC"),
        "ADM (UK)": dict(code="UK"),
    },
)
class AccessibleBathroom(Assembly):
    """The accessible bathroom template of a code (``bathroom_template``):
    a floor the size of the room, the turning circle marked on it, a WC
    with its centreline ``wc_centre`` from the west wall at ``seat`` height,
    side and rear grab bars at ``grab_height`` and a basin beside the
    circle. Frame: z = 0 the floor top, x east from the west wall, y north
    from the south wall (the WC on the north wall).

    Args:
        code: jurisdiction (US codes -> ADA, ``UK`` -> ADM).
    """

    def __init__(self, code: OneOf[("IBC", "IRC", "UK")] = "IBC"):
        super().__init__()
        t = bathroom_template(code)
        self.template = t
        W, D = t.room
        self.width, self.depth = W, D
        fl = _Box((W, D, 20.0), FLOOR_TILE)
        fl.name.value = "floor"  # type: ignore[attr-defined]
        face(fl, "top", (0.0, 0.0, 20.0))
        # positions on the floor top, floor-centre frame
        cx, cy = -W / 2, -D / 2  # west / south wall corner
        spots = {
            "circle": (cx + t.wc_zone + t.turning / 2, cy + D / 2),
            "pan": (cx + t.wc_centre, cy + D - WC_CISTERN[1] - WC_PAN[1] / 2),
            "cistern": (cx + t.wc_centre, cy + D - WC_CISTERN[1] / 2),
            "basin": (cx + t.wc_zone + t.turning / 2, cy + D - BASIN[1] / 2),
        }
        for k, (x, y) in spots.items():
            face(fl, k, (x, y, 20.0))
        # side bar on the west wall at grab height, from the rear wall out
        face(
            fl,
            "side_bar",
            (cx + GRAB_BAR / 2, cy + D - t.side_bar / 2, 20.0 + t.grab_height),
        )
        face(
            fl,
            "rear_bar",
            (cx + t.wc_centre, cy + D - GRAB_BAR / 2, 20.0 + t.grab_height),
        )
        bx, by = spots["basin"]
        face(fl, "basin_rim", (bx, by, 20.0 + BASIN_RIM - BASIN[2]))
        self.ground(fl)
        parts = {
            "circle": _Disc(t.turning, TURNING_MARK),
            "pan": _Box((WC_PAN[0], WC_PAN[1], t.seat), SANITARY),
            "cistern": _Box(WC_CISTERN, SANITARY),
            "basin": _Box((BASIN[0], BASIN[1], BASIN[2]), SANITARY),
            "side_bar": _Box((GRAB_BAR, t.side_bar, GRAB_BAR), STEEL),
            "rear_bar": _Box((t.side_bar * 0.8, GRAB_BAR, GRAB_BAR), STEEL),
        }
        self.seat_height = t.seat
        for k, p in parts.items():
            p.name.value = k  # type: ignore[attr-defined]
            seat = fl.interface("basin_rim" if k == "basin" else k)
            self.connect(p.interface("seat"), seat, name=k)


__all__ = [
    "ADA_BATHROOM",
    "ADM_BATHROOM",
    "AccessibleBathroom",
    "BathroomTemplate",
    "NDSS_GIA",
    "NDSS_STORAGE",
    "RoomSpec",
    "UnitGeometry",
    "UnitPlan",
    "UnitType",
    "as_unit_type",
    "bathroom_template",
    "unit_findings",
    "unit_geometry",
    "unit_layout",
]

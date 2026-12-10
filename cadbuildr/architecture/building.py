"""``Building``: storeys of slab + walls stacked with ``connect``, a room
program laid out as partitions, a stair core, and a roof.

Frame: centred on the footprint, z = 0 the underside of the ground slab,
+Y north. Facades run counter-clockwise seen from above, so each wall's +Y
is the inside: ``south`` (+X, full width), ``east`` (+Y, between the long
walls), ``north`` (-X, full width), ``west`` (-Y).

Placement is anchors + ``connect`` only: every wall's ``base`` lands on a
``wall_<facade>`` / ``partition_<i>`` face of its slab, the slab of storey
``k`` bears on the top of the south wall of storey ``k - 1``, windows and
doors seat in their openings, the stair's foot on its slab, the roof on the
top storey's south wall.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from cadbuildr.foundation import Assembly
from cadbuildr.foundation.library import Num, OneOf, assembly

from . import codes, walls
from .codes import UnknownCodeValue
from . import standards as std
from .codes import CODES, DEFAULT_CODE, USES, CodeError, Finding, FlightPlan
from .elements import (
    ArchitectureError,
    Door,
    GableInfill,
    GableRoof,
    Glazing,
    Opening,
    SkillionInfill,
    SkillionRoof,
    Slab,
    Wall,
    Window,
    door_leaf,
    door_opening,
    face,
)
from .roofs import (
    COVERING_COLORS,
    DEFAULT_COVERING,
    DESIGN_FALL,
    MANSARD_LOWER_PITCH,
    ButterflyInfill,
    ButterflyRoof,
    EavesBands,
    FlatRoof,
    HipEnds,
    HipRoof,
    MansardLowerEnds,
    MansardRoof,
    MansardUpper,
    Parapet,
    check_covering,
    covering_rule,
    flat_roof_findings,
)
from .stairs import Guard, Handrail, Stair
from .units import (
    UNIT_HALL,
    UnitPlan,
    as_unit_type,
    unit_findings,
    unit_geometry,
    unit_layout,
)

FACADES = ("south", "east", "north", "west")
ROOFS = ("gable", "skillion", "flat", "hip", "mansard", "butterfly")
SKILLION_PITCH = (
    10.0  # deg: above standing seam 1/4:12 [S111] and ~4 deg sheeting [S122]
)
PARTITION_DOOR_SETBACK = 300.0  # door edge to the wall it starts from


@dataclass
class Room:
    name: str
    x0: float
    y0: float
    x1: float
    y1: float
    kind: str = ""  # units: living / double / single / bath / store / hall
    circle: Optional[float] = None  # turning circle drawn in the plan (bath)

    @property
    def area_m2(self) -> float:
        return (self.x1 - self.x0) * (self.y1 - self.y0) / 1e6


@dataclass
class WallPlan:
    """A wall as the plan drawer sees it (building frame, mm)."""

    start: Tuple[float, float]
    direction: Tuple[float, float]
    length: float
    thickness: float
    openings: List[Opening]
    exterior: bool


@dataclass
class StoreyPlan:
    index: int
    z: float  # slab top
    walls: List[WallPlan] = field(default_factory=list)
    rooms: List[Room] = field(default_factory=list)
    stair: Optional["StairView"] = None
    void: Optional[Tuple[float, float, float, float]] = None


@dataclass
class StairView:
    """A storey's stair as the plan drawer sees it (building frame, mm):
    ``flights`` = ``(x0, y0, x1, y1, risers, climb)`` with ``climb`` +1
    (north) or -1 (south); ``landings`` = rectangles of the half landing."""

    flights: List[Tuple[float, float, float, float, int, int]]
    landings: List[Tuple[float, float, float, float]]
    plan: FlightPlan


def facade_lines(
    W: float, D: float, t: float
) -> Dict[str, Tuple[Tuple[float, float], Tuple[float, float], float]]:
    """Centreline start, direction and length of each facade wall."""
    h = t / 2.0
    return {
        "south": ((-W / 2, -D / 2 + h), (1.0, 0.0), W),
        "east": ((W / 2 - h, -D / 2 + t), (0.0, 1.0), D - 2 * t),
        "north": ((W / 2, D / 2 - h), (-1.0, 0.0), W),
        "west": ((-W / 2 + h, D / 2 - t), (0.0, -1.0), D - 2 * t),
    }


def layout_rooms(
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    rooms: Sequence[Tuple[str, float]],
    wall: float,
) -> Tuple[List[float], List[Room]]:
    """Split the strip ``x0..x1`` into rooms side by side, widths in
    proportion to their requested areas; returns partition centre-x values
    and the rooms (clear inside the partitions)."""
    if not rooms:
        return [], [Room("", x0, y0, x1, y1)]
    clear = (x1 - x0) - wall * (len(rooms) - 1)
    total = sum(a for _, a in rooms)
    if clear <= 0 or total <= 0:
        raise ArchitectureError("no room left for the room program")
    xs, out, x = [], [], x0
    for i, (name, area) in enumerate(rooms):
        w = clear * area / total
        out.append(Room(name, x, y0, x + w, y1))
        x += w
        if i < len(rooms) - 1:
            xs.append(x + wall / 2.0)
            x += wall
    return xs, out


@assembly(
    category="Architecture",
    name="Building",
    standard="Stacked storeys to a code profile: slab + walls with openings, room program, stair, roof",
    configurations={
        "Skillion-roof house (US)": dict(
            width=12000, depth=8000, storeys=1, roof="skillion", pitch=8, code="IRC"
        ),
        "Gable house, 2 storeys (UK)": dict(
            width=10000, depth=8000, storeys=2, roof="gable", pitch=35, code="UK"
        ),
        "3-storey apartment block (UK)": dict(
            width=20000, depth=11000, storeys=3, roof="flat", code="UK", use="flats"
        ),
    },
)
class Building(Assembly):
    """A rectangular building to a code profile: ``storeys`` floors of slab +
    exterior walls, a room program per storey (partitions, each with a door),
    an optional stair core at the west end and a gable, skillion or flat roof.

    ``code`` picks the jurisdiction (``IBC`` default, ``IRC``, ``UK``, ``DE``;
    aliases ``US``, ``GB``, ``DIN``...) and ``use`` the rule set inside it:
    ``house`` (one dwelling), ``flats`` (common stair and corridor of a block)
    or ``public``. ``use=None`` infers ``flats`` when the building has a stair
    core and a corridor with rooms (a multi-unit block), else ``house``. The
    stair (risers, going, landings, dog-leg when a flight cap is hit, width,
    handrails), the door leaves and the guards round the stair well follow
    the profile; ``check()`` reports every rule with its source and the
    constructor raises ``CodeError`` on a failure.

    Openings use ``Opening(offset, ..., wall=<facade>, storeys=...)``;
    ``offset`` is measured along the facade from its left end seen from
    outside. Doors left at ``width=None`` are sized from the code. Default
    openings: a front door and windows on the south facade.

    Args:
        width: footprint along X (outside faces).
        depth: footprint along Y.
        storeys: number of storeys.
        storey_height: floor-to-floor height.
        wall: exterior wall thickness.
        slab: floor slab thickness.
        roof: ``gable`` (ridge along X), ``skillion`` (rising to the north) or ``flat``.
        pitch: roof pitch in degrees (``None``: ``GABLE_PITCH`` 35 deg for a
            gable or hip, ``SKILLION_PITCH`` 10 deg for a skillion or
            butterfly, ``MANSARD_LOWER_PITCH`` 70 deg for a mansard's lower
            slopes; ignored for flat).
        covering: roof covering (``roofs.COVERINGS``: ``plain_tile``,
            ``slate``, ``asphalt_shingles``, ``standing_seam``,
            ``membrane``...); ``None`` = ``roofs.DEFAULT_COVERING`` for the
            shape. Its minimum pitch for the code's region is checked.
        upper_pitch: a mansard's upper slope, degrees (required for a
            mansard: no published source gives one).
        fall: flat-roof fall, rise / run (``DESIGN_FALL`` 1:40, BS 6229).
        parapet: flat-roof parapet height above the deck's high edge
            (0 = none; a parapet drops the overhang).
        overhang: eaves overhang.
        wall_stack: exterior wall layer stack (``walls.WALL_STACKS``:
            ``uk_cavity``, ``de_masonry_240``, ``us_cmu_8``,
            ``uk_timber_frame``, ``de_holzrahmen``, ``us_stud_2x4`` /
            ``2x6``). Sets the wall thickness (overrides ``wall``) and
            colour, rounds ``width`` / ``depth`` up to the stack's module
            (225 brick, 12.5 cm, 8 in, 600 / 625 stud grid; reported by
            ``check()``) and draws the layers in the plan.
        framing: ``"wood"``: size the floor joists and rafters from the
            span tables (IRC R502 / R802 DF-L No.2 at 16 in, TRADA C16 at
            400) and cross-check them with ``cadbuildr.architecture.timber.span_check``;
            ``building.framing_schedule`` lists the picks.
        stair: put a stair core at the west end (needs >= 2 storeys).
        corridor: give every room its own door off a circulation zone: a
            landing passage beside the stair (joining both stair landings)
            and a corridor along the north wall. ``None`` = on when there is
            a stair core (a multi-unit block); off = rooms open into each
            other through the partitions.
        rooms: room program ``[(name, area_m2), ...]`` laid out east of the core.
        units: dwelling units instead of rooms, e.g. ``["1b2p", "2b4p"]``
            (``units.UnitType`` / NDSS Table 1 names), laid out east of the
            core off the corridor, every storey. Each unit expands into a
            living / kitchen, bedrooms, bath (the code's accessible
            template), store and hall, sized to the NDSS minimums; spare
            width goes to the living rooms. ``check()`` reports GIA,
            storage and bedroom areas / widths.
        openings: door / window openings (None = the default south facade).
        code: jurisdiction (``codes.CODES`` or an alias).
        use: ``house`` / ``flats`` / ``public`` (None = inferred).
        strict: raise ``CodeError`` when ``check()`` finds a failure.
        wall_color: exterior wall colour.
        name: assembly name.
    """

    def __init__(
        self,
        width: Num(min=3000, max=60000, step=100) = 12000.0,
        depth: Num(min=2000, max=40000, step=100) = 8000.0,
        storeys: Num(min=1, max=12, step=1, unit=None, integer=True) = 1,
        storey_height: Num(min=2400, max=5000, step=50) = std.STOREY_HEIGHT,
        wall: Num(min=50, max=600, step=10) = std.EXTERIOR_WALL,
        slab: Num(min=100, max=400, step=10) = std.FLOOR_SLAB,
        roof: OneOf[ROOFS] = "gable",
        pitch: Optional[float] = None,
        covering: Optional[str] = None,
        upper_pitch: Optional[float] = None,
        fall: float = DESIGN_FALL,
        parapet: Num(min=0, max=2000, step=50) = 0.0,
        wall_stack: Optional[str] = None,
        framing: Optional[str] = None,
        overhang: Num(min=0, max=1500, step=50) = std.EAVES_OVERHANG,
        stair: bool = True,
        corridor: Optional[bool] = None,
        rooms: Optional[Sequence[Tuple[str, float]]] = None,
        units: Optional[Sequence] = None,
        openings: Optional[Sequence[Opening]] = None,
        code: OneOf[CODES] = DEFAULT_CODE,
        use: Optional[str] = None,
        strict: bool = True,
        wall_color: str = std.PLASTER,
        name: str = "building",
    ):
        super().__init__()
        self.name.value = name
        W, D, n = float(width), float(depth), int(storeys)
        H, t, ts = float(storey_height), float(wall), float(slab)
        self.wall_stack, self.snapped = None, None
        if wall_stack is not None:
            st = walls.wall_stack(wall_stack)
            self.wall_stack, t = st, st.thickness
            if wall_color == std.PLASTER:
                wall_color = st.color
            if st.module is not None:
                self.snapped = ((W, D), (st.snap(W), st.snap(D)))
                W, D = self.snapped[1]
        if framing not in (None, "wood"):
            raise ArchitectureError(f"framing must be None or 'wood', got {framing!r}")
        self.framing = framing
        if roof not in ROOFS:
            raise ArchitectureError(f"roof must be one of {ROOFS}, got {roof!r}")
        if n < 1:
            raise ArchitectureError("storeys must be >= 1")
        if pitch is None:
            pitch = {
                "gable": std.GABLE_PITCH,
                "hip": std.GABLE_PITCH,
                "mansard": MANSARD_LOWER_PITCH,
            }.get(roof, SKILLION_PITCH)
        if roof == "mansard" and upper_pitch is None:
            raise ArchitectureError(
                "a mansard needs upper_pitch=: no published source gives an upper-slope "
                "pitch (only the 60..70 deg lower slope [S120])"
            )
        self.covering = covering or DEFAULT_COVERING[roof]
        covering_rule(self.covering, code)  # unknown covering / region fails here
        wall_h = H - ts
        self.width, self.depth, self.storeys = W, D, n
        self.storey_height, self.wall_thickness = H, t
        self.code = codes.resolve_code(code)
        lines = facade_lines(W, D, t)
        rooms = list(rooms or [])
        unit_types = [as_unit_type(u) for u in (units or [])]
        if rooms and unit_types:
            raise ArchitectureError("pass rooms= or units=, not both")
        has_core = bool(stair) and n > 1
        use_corridor = has_core if corridor is None else bool(corridor)
        if unit_types and corridor is False:
            raise ArchitectureError("units open off a corridor: leave corridor on")
        self.corridor = (use_corridor or bool(unit_types)) and bool(rooms or unit_types)
        if use is None:
            use = "flats" if (has_core and self.corridor) else "house"
        self.use = codes.resolve_use(use)

        # stair core along the west wall: straight (climbs north) or dog-leg
        # (flight 1 climbs north on the east half, the half landing on the
        # north wall, flight 2 climbs back south on the west half)
        core, self.flight_plan, self.stair_view = None, None, None
        y_s, y_n = -D / 2 + t, D / 2 - t
        if has_core:
            load = None
            if self.code == "IBC" and self.use != "house":
                load = W * D / codes.IBC_RESIDENTIAL_AREA_PER_OCCUPANT  # [S5]
            fp = codes.stair_steps(
                H, self.code, self.use, width=std.STAIR_WIDTH, occupant_load=load
            )
            self.flight_plan = fp
            need = fp.core_depth
            if need > y_n - y_s + 1e-6:
                raise ArchitectureError(
                    f"a {fp.risers}-riser {fp.kind} stair needs {need + 2 * t:.0f} mm of "
                    f"depth, the building has {D:.0f}"
                )
            cx0 = -W / 2 + t
            cx1 = cx0 + fp.core_width
            w = fp.width
            if fp.kind == "straight":
                cy0 = y_s + fp.landing
                cy1 = cy0 + fp.runs[0]
                foot = ((cx0 + cx1) / 2, cy0)
                view = StairView([(cx0, cy0, cx1, cy1, fp.risers, 1)], [], fp)
                void = (cx0, cy0 - 1.0, cx1, cy1 + 1.0)
                top_edges = [((cx0, cy0), (1.0, 0.0), cx1 - cx0)]
            else:
                cy1 = y_n
                cy0 = cy1 - fp.mid_landing - max(fp.runs)
                foot = (cx1 - w / 2, cy0)
                n1, n2 = fp.flights
                view = StairView(
                    [
                        (cx1 - w, cy0, cx1, cy0 + fp.runs[0], n1, 1),
                        (cx0, cy0, cx0 + w, cy0 + fp.runs[1], n2, -1),
                    ],
                    [(cx0, cy1 - fp.mid_landing, cx1, cy1)],
                    fp,
                )
                void = (cx0, cy0 - 1.0, cx1, cy1)
                top_edges = [((cx1 - w, cy0), (1.0, 0.0), w)]
            self.landing_depth = cy0 - y_s
            core = (cx0, cy0, cx1, cy1, fp.risers)
            self.stair_view = view
            # guards on the stair-well edges a person can fall over: the
            # passage side every storey above the ground, plus the edge
            # where no flight continues up on the top storey
            east_edge = ((cx1, cy0), (0.0, 1.0), void[3] - cy0)
        door_w = std.CORRIDOR_WIDTH if self.corridor else None
        inner_role = "entrance" if self.use != "house" else "internal"
        self.inner_door = codes.door_size(self.code, self.use, inner_role, door_w)
        self.entrance_door = codes.door_size(self.code, self.use, "entrance")
        inner_hole = door_opening(
            self.inner_door.leaf_width, self.inner_door.leaf_height
        )
        entry_hole = door_opening(
            self.entrance_door.leaf_width, self.entrance_door.leaf_height
        )
        self.units: List[UnitPlan] = []
        unit_door = None
        self.unit_door = None
        if unit_types:
            # doors inside a dwelling, off its hall (>= 1050 wide, see
            # units.unit_geometry: ADM 775 clear off a 1050 corridor [S3])
            ud = codes.door_size(self.code, "house", "internal", UNIT_HALL)
            self.unit_door = ud
            unit_door = door_opening(ud.leaf_width, ud.leaf_height)
        inner, room_rects = interior_layout(
            W, D, t, core, rooms, self.corridor, door=inner_hole, storeys=n,
            core_kind=self.flight_plan.kind if self.flight_plan else "straight",
            units=unit_types, code=self.code, unit_door=unit_door,
            unit_plans=self.units,
        )  # fmt: skip
        if openings is None:
            spans = [
                (r.name, r.x0 + W / 2, r.x1 + W / 2)
                for r in room_rects
                if abs(r.y0 - (-D / 2 + t)) < 1.0
            ]
            openings = default_openings(W, spans if inner else None, entry_hole[0])
        openings = [o.sized(*entry_hole) for o in openings]
        for o in openings:
            if o.wall not in FACADES:
                raise ArchitectureError(
                    f"opening wall must be one of {FACADES}, got {o.wall!r}"
                )
        _check_partition_ends(W, D, t, inner, openings)
        self.openings = openings
        self.inner_walls = inner

        self.plans: List[StoreyPlan] = []
        self.walls: List[Wall] = []
        self.stairs: List[Stair] = []
        self.guards: List[Guard] = []
        guard_h = None
        if core:
            guard_h = self.flight_plan.rule.floor_guard
        below_top = None
        for k in range(n):
            void_k = void if (core and k > 0) else None
            fl = Slab(W, D, ts, voids=[void_k] if void_k else [])
            fl.name.value = f"slab_{k}"  # type: ignore[attr-defined]
            for f, ((sx, sy), (dx, dy), _L) in lines.items():
                face(fl, f"wall_{f}", (sx, sy, ts), x_axis=(dx, dy, 0.0))
            for i, wp in enumerate(inner, start=1):
                (px, py), (dx, dy) = wp.start, wp.direction
                face(fl, f"partition_{i}", (px, py, ts), x_axis=(dx, dy, 0.0))
            if core and k < n - 1:
                face(fl, "stair", (foot[0], foot[1], ts), x_axis=(0.0, 1.0, 0.0))
            edges = []
            if void_k and guard_h is not None:
                # the passage side is open only with a corridor layout (else
                # the stair-hall partition closes it)
                edges = ([east_edge] if self.corridor else []) + (
                    top_edges if k == n - 1 else []
                )
                for j, ((ex, ey), (dx, dy), L) in enumerate(edges, start=1):
                    # the well is left of the edge direction: the panel sits
                    # on the slab, on its right
                    off = std.GUARD_PANEL / 2
                    pos = (ex + dy * off, ey - dx * off, ts)
                    face(fl, f"guard_{j}", pos, x_axis=(dx, dy, 0.0))
            sx, sy = lines["south"][0]
            face(fl, "bearing", (sx, sy, 0.0), z_axis=(0.0, 0.0, -1.0))
            if below_top is None:
                self.ground(fl)
            else:
                self.connect(fl.interface("bearing"), below_top, name=f"slab_{k}")
            plan = StoreyPlan(k, k * H + ts, rooms=room_rects, void=void_k)
            for f, ((sx, sy), d, L) in lines.items():
                ops = [
                    o
                    for o in openings
                    if o.wall == f and (o.storeys is None or k in o.storeys)
                ]
                w_ = Wall(L, wall_h, t, ops, color=wall_color)
                w_.name.value = f"wall_{f}_{k}"  # type: ignore[attr-defined]
                self.connect(
                    w_.interface("base"),
                    fl.interface(f"wall_{f}"),
                    name=f"wall_{f}_{k}",
                )
                self._fill_openings(w_, f"{f}_{k}")
                self.walls.append(w_)
                plan.walls.append(WallPlan((sx, sy), d, L, t, ops, True))
                if f == "south":
                    south = w_
            for i, wp0 in enumerate(inner, start=1):
                wp = WallPlan(
                    wp0.start, wp0.direction, wp0.length, wp0.thickness,
                    [o for o in wp0.openings if o.storeys is None or k in o.storeys],
                    False,
                )  # fmt: skip
                pw = Wall(
                    wp.length, wall_h, wp.thickness, wp.openings, color=std.PLASTER
                )
                pw.name.value = f"partition_{i}_{k}"  # type: ignore[attr-defined]
                self.connect(
                    pw.interface("base"),
                    fl.interface(f"partition_{i}"),
                    name=f"partition_{i}_{k}",
                )
                self._fill_openings(pw, f"partition_{i}_{k}")
                self.walls.append(pw)
                plan.walls.append(wp)
            for j, (_, _, L) in enumerate(edges, start=1):
                g = Guard(L, guard_h)
                g.name.value = f"guard_{k}_{j}"  # type: ignore[attr-defined]
                self.connect(
                    g.interface("seat"),
                    fl.interface(f"guard_{j}"),
                    name=f"guard_{k}_{j}",
                )
                self.guards.append(g)
            if core and k < n - 1:
                st = Stair(rise=H, plan=self.flight_plan)
                st.name.value = f"stair_{k}"  # type: ignore[attr-defined]
                self.connect(
                    st.interface("foot"), fl.interface("stair"), name=f"stair_{k}"
                )
                for rail, run, risers in st.rails:
                    hr = Handrail(
                        run, risers, self.flight_plan.riser,
                        self.flight_plan.handrail_height,
                    )  # fmt: skip
                    self.connect(
                        hr.interface("seat"),
                        st.interface(rail),
                        name=f"{rail}_{k}",
                    )
                self.stairs.append(st)
                plan.stair = view
            self.plans.append(plan)
            below_top = south.interface("top")

        self.roof_kind = roof
        self.overhang, self.slab_thickness = float(overhang), ts
        self.pitch, self.upper_pitch = float(pitch), upper_pitch
        self._add_roof(
            roof, W, D, t, ts, float(pitch), float(overhang), below_top,
            fall=float(fall), parapet=float(parapet), wall_h=wall_h,
        )  # fmt: skip
        self.height = n * H + getattr(self, "roof_height", 0.0)
        self._check_eaves(roof, openings, n, H, ts, wall_h)
        self.findings = (
            self._code_findings(H, ts)
            + self._roof_findings()
            + self._wall_findings()
            + self._framing_findings(t)
        )
        failed = [f for f in self.findings if f.ok is False]
        if strict and failed:
            raise CodeError(
                f"{self.code} / {self.use}: "
                + "; ".join(str(f) for f in failed)
                + " (fix the inputs, or strict=False to build it anyway)"
            )

    def check(self) -> List[Finding]:
        """Every code rule this building was built to, with its value, the
        limit, pass / fail (``None`` = rule unknown, not modelled) and the
        source key. ``print(*b.check(), sep="\n")`` for a report."""
        return list(self.findings)

    def _code_findings(self, H: float, ts: float) -> List[Finding]:
        out: List[Finding] = []
        ceil = codes.CEILINGS[self.code]
        out.append(
            Finding("clear storey height", H - ts, f">= {ceil:.0f}", H - ts >= ceil - 1e-6,
                    f"{self.code} ceiling height")
        )  # fmt: skip
        if self.corridor:
            need = codes.CORRIDORS.get((self.code, self.use))
            cw = std.CORRIDOR_WIDTH
            out.append(
                Finding("corridor width", cw,
                        "unknown (not sourced)" if need is None else f">= {need:.0f}",
                        None if need is None else cw >= need - 1e-6,
                        f"{self.code} corridor")
            )  # fmt: skip
        unit_walls = {id(w) for up in self.units for w in up.walls}
        inner_label = "room door" if self.use == "house" else "unit / room door"
        for role, ops in (
            ("street door", [o for o in self.openings if o.kind == "door"]),
            (inner_label, [o for w in self.inner_walls if id(w) not in unit_walls
                           for o in w.openings]),
            ("door inside a unit", [o for w in self.inner_walls if id(w) in unit_walls
                                    for o in w.openings]),
        ):  # fmt: skip
            size = {
                "street door": self.entrance_door,
                "door inside a unit": self.unit_door,
            }.get(role, self.inner_door)
            for o in ops:
                lw, lh = door_leaf(o.width, o.height)
                clear = lw - codes.CLEAR_LOSS
                need = size.min_clear
                out.append(
                    Finding(f"{role} clear width", clear,
                            "no sourced minimum" if need is None else f">= {need:.0f}",
                            None if need is None else clear >= need - 1e-6, size.source)
                )  # fmt: skip
                if size.min_clear_height is not None:
                    out.append(
                        Finding(f"{role} clear height", lh,
                                f">= {size.min_clear_height:.0f}",
                                lh >= size.min_clear_height - 1e-6, size.source)
                    )  # fmt: skip
        out += unit_findings(self.units, self.code)
        if self.flight_plan is not None:
            fp = self.flight_plan
            head = self.stairs[0].headroom(H, ts) if self.stairs else None
            out += codes.check_stair(fp, head)
            out.append(
                Finding("floor landing depth", self.landing_depth,
                        f">= {fp.landing:.0f}", self.landing_depth >= fp.landing - 1e-6,
                        fp.rule.source)
            )  # fmt: skip
            g = fp.rule.floor_guard
            out.append(
                Finding("stair-well guard", g,
                        "unknown (not sourced): not modelled" if g is None else f">= {g:.0f}",
                        None if g is None else True, fp.rule.source)
            )  # fmt: skip
        return out

    def _check_eaves(self, roof, openings, n, H, ts, wall_h) -> None:
        """The eave soffit (lowest point of the roof underside) must clear
        the heads of the top storey's openings under it by
        ``EAVE_HEAD_CLEARANCE``."""
        eaves = {
            "gable": ("south", "north"),
            "skillion": ("south",),
            "butterfly": ("south", "north"),
        }.get(roof, FACADES)
        base = (n - 1) * H + ts  # top storey's wall base
        self.wall_plate = base + wall_h
        self.eave_soffit = self.wall_plate + self.roof_soffit
        heads = [
            base + o.sill + o.height
            for o in openings
            if o.wall in eaves and (o.storeys is None or n - 1 in o.storeys)
        ]
        self.top_head = max(heads, default=base)
        gap = self.eave_soffit - self.top_head
        if heads and gap < std.EAVE_HEAD_CLEARANCE - 1e-6:
            raise ArchitectureError(
                f"the {roof} roof's eave soffit is {gap:.0f} mm above the top-storey "
                f"window / door heads, under the {std.EAVE_HEAD_CLEARANCE:.0f} mm "
                "EAVE_HEAD_CLEARANCE: lower the pitch or the overhang, or the openings"
            )

    def _fill_openings(self, w: Wall, tag: str) -> None:
        for i, o in enumerate(w.openings, start=1):
            seat = w.interface(f"opening_{i}")
            if o.kind == "window":
                fr, gl = Window(o.width, o.height), Glazing(o.width, o.height)
                self.connect(fr.interface("seat"), seat, name=f"window_{tag}_{i}")
                self.connect(gl.interface("seat"), seat, name=f"glazing_{tag}_{i}")
            else:
                d = Door(o.width, o.height)
                self.connect(d.interface("seat"), seat, name=f"door_{tag}_{i}")

    def _add_roof(
        self, roof, W, D, t, ts, pitch, overhang, below_top, fall, parapet, wall_h
    ) -> None:
        color = COVERING_COLORS[self.covering]
        heel = std.ROOF_HEEL
        if roof == "flat":
            r = FlatRoof(W, D, t, fall, overhang, ts, parapet, color=color)
            parts = [r]
            if parapet > 0:
                parts.append(Parapet(W, D, t, r.high_side + parapet))
            self.roof_height = r.high_side + parapet
            self.roof_soffit = 0.0
        elif roof == "gable":
            r = GableRoof(W, D, t, pitch, overhang, color=color)
            self.roof_height = r.ridge_height
            self.roof_soffit = r.eave_soffit
            parts = [r, GableInfill(W, D, t, pitch)]
        elif roof == "skillion":
            r = SkillionRoof(W, D, t, pitch, overhang, color=color)
            self.roof_height = r.high_side
            self.roof_soffit = r.eave_soffit
            parts = [r, SkillionInfill(W, D, t, pitch)]
        elif roof == "hip":
            r = HipRoof(W, D, t, pitch, overhang, color=color)
            ends = HipEnds(W, D, t, pitch, overhang, std.ROOF_THICKNESS, color, heel)
            self.roof_height = r.ridge_height
            self.roof_soffit = r.eave_soffit
            parts = [r, ends, EavesBands(W, D, t, pitch, heel, FACADES)]
        elif roof == "butterfly":
            r = ButterflyRoof(W, D, t, pitch, overhang, color=color)
            self.roof_height = r.high_side
            self.roof_soffit = r.eave_soffit
            parts = [r, ButterflyInfill(W, D, t, pitch)]
        else:  # mansard: overhang 0, the lower slopes rise one attic storey
            th = std.ROOF_THICKNESS
            r = MansardRoof(W, D, t, pitch, wall_h, 0.0, th, color, heel)
            up = float(self.upper_pitch)
            parts = [
                r,
                MansardLowerEnds(W, D, t, pitch, wall_h, 0.0, th, color, heel),
                MansardUpper(W, D, t, r, up, th, color),
                MansardUpper(W, D, t, r, up, th, color, ends=True),
                EavesBands(W, D, t, pitch, heel, FACADES),
            ]
            self.roof_height = parts[2].ridge_height
            self.roof_soffit = r.eave_soffit
        r.name.value = "roof"  # type: ignore[attr-defined]
        for i, p in enumerate(parts):
            self.connect(
                p.interface("bearing"), below_top, name=f"roof_{i}_{type(p).__name__}"
            )
        self.roof = r
        self.roof_parts = parts

    def _wall_findings(self) -> List[Finding]:
        st = self.wall_stack
        if st is None:
            return []
        if self.snapped is None:
            return [Finding(f"{st.name} module", None, st.module_what, None, st.source)]
        (w0, d0), (w1, d1) = self.snapped
        return [
            Finding(f"{what} on the {st.module:g} mm {st.module_what} module", new,
                    f"asked {old:.0f}, {new / st.module:.0f} modules", True, st.source)
            for what, old, new in (("width", w0, w1), ("depth", d0, d1))
        ]  # fmt: skip

    def _framing_findings(self, t: float) -> List[Finding]:
        """Joist / rafter sizes from the span tables, cross-checked with
        ``cadbuildr.architecture.timber.span_check`` (US tables)."""
        self.framing_schedule: List[dict] = []
        if self.framing != "wood":
            return []
        out: List[Finding] = []
        clear = min(self.width, self.depth) - 2 * t
        runs = {"gable": self.depth / 2, "hip": self.depth / 2,
                "butterfly": self.depth / 2, "skillion": self.depth}  # fmt: skip
        members = []
        if self.storeys > 1:
            members.append(("floor", clear))
        if self.roof_kind in runs:
            # IRC rafter spans are horizontal projections: outer wall face to ridge
            members.append(("rafter", runs[self.roof_kind]))
        for member, span in members:
            try:
                size, allow, tab = walls.pick_member(self.code, member, span)
            except UnknownCodeValue as e:
                out.append(
                    Finding(f"{member} span table", span, str(e), None, "span tables")
                )
                continue
            except CodeError as e:
                out.append(Finding(f"{member} span", span, str(e), False, "span tables"))
                continue
            self.framing_schedule.append(
                dict(member=member, size=size, spacing=tab.spacing, span=span,
                     allowable=allow, grade=tab.grade, source=tab.source)
            )  # fmt: skip
            out.append(
                Finding(f"{member} {size} @ {tab.spacing:.0f} ({tab.grade}) span", span,
                        f"<= {allow:.0f} ({tab.loads})", True, tab.source)
            )  # fmt: skip
            x = walls.wood_cross_check(self.code, member, size, span)
            if x is not None:
                out.append(x)
        return out

    def _roof_findings(self) -> List[Finding]:
        if self.roof_kind == "flat":
            return flat_roof_findings(self.roof, self.code, self.covering)
        if self.roof_kind == "mansard":
            return [
                check_covering(
                    self.covering, self.upper_pitch, self.code, "mansard upper"
                ),
                check_covering(self.covering, self.pitch, self.code, "mansard lower"),
            ]
        return [
            check_covering(
                self.covering, self.pitch, self.code, f"{self.roof_kind} roof"
            )
        ]

    def elevation_svg(self, facade: str = "south", title: Optional[str] = None) -> str:
        """Elevation of one facade (``drawings.elevation_svg``)."""
        from .drawings import elevation_svg

        return elevation_svg(self, facade, title=title)

    def section_svg(self, title: Optional[str] = None) -> str:
        """Section A-A across the depth at x = 0 (``drawings.section_svg``)."""
        from .drawings import section_svg

        return section_svg(self, title=title)

    def permit_set(self, jurisdiction: Optional[str] = None, **title_block):
        """The sheet index and sheets for ``jurisdiction`` (``drawings.permit_set``)."""
        from .drawings import permit_set

        return permit_set(self, jurisdiction, **title_block)

    def floor_plan_svg(self, storey: int = 0, title: Optional[str] = None) -> str:
        """The storey's floor plan as an SVG at 1:100 (see ``plan.floor_plan_svg``)."""
        from .plan import floor_plan_svg

        return floor_plan_svg(self, storey, title=title)


def _check_partition_ends(
    W: float, D: float, t: float, inner: Sequence[WallPlan], openings: Sequence[Opening]
) -> None:
    """An interior wall must not end in a facade window or door."""
    lines = facade_lines(W, D, t)
    for wp in inner:
        (sx, sy), (dx, dy) = wp.start, wp.direction
        for ex, ey in ((sx, sy), (sx + dx * wp.length, sy + dy * wp.length)):
            for f, ((fx, fy), (fdx, fdy), L) in lines.items():
                # inside face of the facade: the wall end touches it
                nx, ny = -fdy, fdx
                if abs((ex - fx) * nx + (ey - fy) * ny - t / 2) > 1.0:
                    continue
                u = (ex - fx) * fdx + (ey - fy) * fdy  # along the facade
                for o in openings:
                    if o.wall == f and abs(u - o.offset) < (o.width + wp.thickness) / 2:
                        raise ArchitectureError(
                            f"an interior wall meets the {f} facade at {u:.0f} mm, "
                            f"inside the {o.kind} at offset {o.offset:g}: move the "
                            "opening or change the room program"
                        )


def interior_layout(
    W: float,
    D: float,
    t: float,
    core: Optional[Tuple[float, float, float, float, int]],
    rooms: Sequence[Tuple[str, float]],
    corridor: bool,
    door: Tuple[float, float] = (std.DOOR_WIDTH, std.DOOR_HEIGHT),
    storeys: int = 1,
    core_kind: str = "straight",
    units: Sequence = (),
    code: str = DEFAULT_CODE,
    unit_door: Optional[Tuple[float, float]] = None,
    unit_plans: Optional[list] = None,
) -> Tuple[List[WallPlan], List[Room]]:
    """Interior walls (same on every storey) and rooms, building frame.

    Without a corridor the rooms fill the strip east of the stair core side
    by side, each partition with a door (rooms open into each other). With
    one, a landing passage ``CORRIDOR_WIDTH`` wide runs beside the stair
    (joining its bottom and top landings, so every storey reaches both),
    a corridor as wide runs along the north wall, and every room gets its
    own door off the corridor, near its west end; partitions between rooms
    have no door."""
    ti = std.INTERIOR_WALL
    x_west, x_east = -W / 2 + t, W / 2 - t
    y_s, y_n = -D / 2 + t, D / 2 - t
    walls: List[WallPlan] = []
    extra: List[Room] = []
    if core:
        extra.append(Room("Stair", core[0], y_s, core[2], y_n))
    if not corridor:
        cw_ = (core[2] - core[0]) if core else 0.0
        x0 = x_west + (cw_ + ti if core else 0.0)
        xs, out = layout_rooms(x0, x_east, y_s, y_n, list(rooms), ti)
        if core:
            xs = [x_west + cw_ + ti / 2] + xs
        L = y_n - y_s
        south = PARTITION_DOOR_SETBACK + door[0] / 2
        for i, x in enumerate(xs):
            ds = [Opening.door(south, storeys=None, width=door[0], height=door[1])]
            if core and i == 0 and storeys > 1 and core_kind == "straight":
                # a straight flight lands at the north end: upstairs the door
                # out of the stair hall opens off that top landing, not over
                # the well (the ground floor keeps the south door)
                ds = [
                    Opening.door(south, storeys=(0,), width=door[0], height=door[1]),
                    Opening.door(
                        L - south,
                        storeys=tuple(range(1, storeys)),
                        width=door[0],
                        height=door[1],
                    ),
                ]
            walls.append(WallPlan((x, y_s), (0.0, 1.0), L, ti, ds, False))
        return walls, extra + out

    cw = std.CORRIDOR_WIDTH
    x_pass = core[2] + cw if core else x_west  # east edge of the landing passage
    y_cor = y_n - cw  # south edge of the corridor (clear)
    y_units = y_cor - ti  # north edge of the rooms
    if y_units - y_s < 2 * cw:
        raise ArchitectureError(
            f"a {cw:.0f} mm corridor leaves no room depth in a {D:.0f} mm building"
        )
    x0 = x_pass + (ti if core else 0.0)
    if units:
        return _unit_strips(
            x0, x_east, y_s, y_units, y_cor, x_pass, x_west, core, units, code,
            door, unit_door or door, unit_plans, extra,
        )  # fmt: skip
    xs, out = layout_rooms(x0, x_east, y_s, y_units, list(rooms), ti)
    if core:  # passage / first room
        extra.append(Room("Landing", core[2], y_s, x_pass, y_n))
        xs = [x_pass + ti / 2] + xs
    for x in xs:
        walls.append(WallPlan((x, y_s), (0.0, 1.0), y_units - y_s, ti, [], False))
    # corridor wall, run from the east end so its doors swing into the rooms
    x_c0 = x_pass if core else x_west
    doors = [
        Opening.door(
            x_east - (r.x0 + PARTITION_DOOR_SETBACK + door[0] / 2),
            storeys=None,
            width=door[0],
            height=door[1],
        )
        for r in out
    ]
    walls.append(
        WallPlan((x_east, y_cor - ti / 2), (-1.0, 0.0), x_east - x_c0, ti, doors, False)
    )
    extra.append(Room("Corridor", x_c0, y_cor, x_east, y_n))
    return walls, extra + out


def _unit_strips(
    x0, x_east, y_s, y_units, y_cor, x_pass, x_west, core, units, code,
    door, unit_door, unit_plans, extra,
):  # fmt: skip
    """Dwelling units side by side east of the core, each a strip from the
    facade to the corridor; party walls between them; each unit's front
    door in the corridor wall opens into its living / kitchen."""
    ti = std.INTERIOR_WALL
    depth = y_units - y_s
    geo = [unit_geometry(u, depth, code, ti, unit_door[0]) for u in units]
    need = [g.living + ti + g.east for g in geo]
    avail = x_east - x0 - ti * (len(units) - 1)
    if sum(need) > avail + 1e-6:
        raise ArchitectureError(
            f"units {[u.name for u in units]} need {sum(need) + ti * (len(units) - 1):.0f} mm "
            f"of width east of the core, the building has {x_east - x0:.0f}: widen it "
            "or drop a unit"
        )
    spare = (avail - sum(need)) / len(units)
    walls: List[WallPlan] = []
    rooms: List[Room] = []
    plans = unit_plans if unit_plans is not None else []
    x = x0
    doors = []
    for i, (u, w) in enumerate(zip(units, need)):
        up = unit_layout(
            u, x, x + w + spare, y_s, y_units, code, label=f"Flat {chr(65 + i)}",
            wall=ti, door=unit_door,
        )  # fmt: skip
        plans.append(up)
        walls += up.walls
        rooms += up.rooms
        doors.append(x + up.front_door)
        x += w + spare
        if i < len(units) - 1:
            walls.append(WallPlan((x + ti / 2, y_s), (0.0, 1.0), depth, ti, [], False))
            x += ti
    if core:
        extra.append(Room("Landing", core[2], y_s, x_pass, y_core_n(y_cor)))
        walls.append(WallPlan((x_pass + ti / 2, y_s), (0.0, 1.0), depth, ti, [], False))
    x_c0 = x_pass if core else x_west
    walls.append(
        WallPlan(
            (x_east, y_cor - ti / 2), (-1.0, 0.0), x_east - x_c0, ti,
            [Opening.door(x_east - d, storeys=None, width=door[0], height=door[1])
             for d in doors],
            False,
        )
    )  # fmt: skip
    extra.append(Room("Corridor", x_c0, y_cor, x_east, y_core_n(y_cor)))
    return walls, extra + rooms


def y_core_n(y_cor: float) -> float:
    """North clear edge of the corridor (it is ``CORRIDOR_WIDTH`` wide)."""
    return y_cor + std.CORRIDOR_WIDTH


CIRCULATION = ("Stair", "Landing", "Corridor")
WINDOW_JAMB = 300.0  # least wall between a default window and a partition


def default_openings(
    width: float,
    spans: Optional[Sequence[Tuple[str, float, float]]] = None,
    door_width: float = std.DOOR_WIDTH,
) -> List[Opening]:
    """Default south-facade openings, every storey (door on the ground floor
    only). ``spans``: ``(room, start, end)`` offsets along the south facade
    of the spaces behind it. Without them: a door in the middle and a window
    in each third. With them: the door into the landing passage (else the
    stair, else the widest room) and a window centred in every other room
    wide enough, so no partition lands in an opening."""
    W = float(width)
    if not spans:
        out = [Opening.door(W / 2, "south")]
        for x in (W / 6, 5 * W / 6):
            if x - std.WINDOW_WIDTH / 2 > 0 and x + std.WINDOW_WIDTH / 2 < W:
                out.append(Opening.window(x, "south"))
        return out
    by_name = {name: (a, b) for name, a, b in spans}
    fits = {
        n for n, a, b in spans if b - a >= door_width + 2 * std.INTERIOR_WALL
    }  # the door clears the partitions either side
    entry = next((n for n in ("Landing", "Stair") if n in fits), None)
    if entry is None:
        entry = max(spans, key=lambda s: s[2] - s[1])[0]
    a, b = by_name[entry]
    out = [Opening.door((a + b) / 2, "south")]
    for name, a, b in spans:
        if name == entry or name in CIRCULATION:
            continue
        if b - a >= std.WINDOW_WIDTH + 2 * WINDOW_JAMB:
            out.append(Opening.window((a + b) / 2, "south"))
    return out


__all__ = [
    "Building",
    "FACADES",
    "ROOFS",
    "Room",
    "StairView",
    "StoreyPlan",
    "WallPlan",
    "default_openings",
    "facade_lines",
    "interior_layout",
    "layout_rooms",
]

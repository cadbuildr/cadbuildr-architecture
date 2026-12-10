"""Light-frame wall framing: studs, plates, king / jack studs, headers, sills, cripples.

:class:`StudFrame` lays out a wood-stud wall the way the IRC prescribes it:

* single bottom plate, double top plate (IRC R602.3.2);
* studs at ``spacing`` on centre (16" = 406 mm or 24" = 610 mm, metric
  400 / 600) measured from the start of the wall, an end stud flush at each
  end; spacing is checked against IRC Table R602.3(5);
* at each opening: king studs (full height) and jack studs (trimmers) each
  side, a built-up header on the jacks sized from IRC Table R602.7 (plies of
  2x lumber on edge with a plywood or rigid-foam spacer to the wall depth),
  cripples above the header at the layout positions, and for windows a flat
  sill with cripples below;
* the bottom plate is cut out across door openings.

Frame (mm): X along the wall from its start, Y across the wall from the
frame's exterior face (0) to its interior face (stud depth), Z up from the
underside of the bottom plate. Every member is connected to the member it
bears on (``FramingEnd`` -> ``FramingSeat``); the bottom plate is grounded.

Lumber: PS 20-20 / CSA O141 dressed sizes (2x4 = 38 x 89 mm), eased edges
r = 3.2 mm (Estimated). King-stud count per side: 1 for rough openings up to
4 ft, 2 beyond (Estimated, after IRC Table R602.7.5 for 115 mph wind).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple

from cadbuildr.foundation import Assembly, make_anchor
from cadbuildr.foundation.library import Num, OneOf
from cadbuildr.architecture._library import (
    assembly,
    part,
)  # ids architecture.<sub>:<Class>

from ._geom import ArchPart, rect, rounded_rect
from ._place import Placer
from .errors import HeaderSizingError, InvalidDimension, OpeningError
from .standards import (
    EASED_EDGE,
    FOOT,
    INCH,
    LUMBER,
    LUMBER_NAMES,
    STUD_SPACINGS,
    header_for,
    lumber,
    max_stud_spacing,
)
from .units import length, preset

__all__ = [
    "FramingMember",
    "HeaderSpacer",
    "FramedOpening",
    "StudFrame",
    "stud_positions",
]

SPRUCE = "#e3c58f"
PLY = "#c9a46a"
FOAM = "#d9e7f2"

Orientation = Literal["vertical", "flat", "edge"]


@part(
    category="Architecture/Framing",
    name="Framing member",
    standard="PS 20-20 / CSA O141",
    configurations={
        '2x4 stud 92-5/8"': preset(
            section="2x4", length=2353, orientation="vertical", role="stud"
        ),
        "2x6 stud": preset(
            section="2x6", length=2353, orientation="vertical", role="stud"
        ),
        "2x4 plate 12'": preset(
            section="2x4", length=3658, orientation="flat", role="plate"
        ),
        "2x10 header ply": preset(
            section="2x10", length=1000, orientation="edge", role="header"
        ),
    },
    bom={"procurement": "buy"},
)
class FramingMember(ArchPart):
    """One piece of dressed dimension lumber with eased edges.

    Geometry is drawn in the assembly frame axes: ``vertical`` runs along +Z
    (thickness along X, depth along Y: a stud), ``flat`` runs along +X
    (thickness along Z, depth along Y: a plate or sill), ``edge`` runs along
    +X standing on edge (thickness along Y, depth along Z: a header ply,
    joist or rim), ``edge_y`` the same along +Y. The local origin is the
    member's min corner.

    Args:
        section: nominal size (PS 20-20 Table 3 / CSA O141).
        length: cut length (any length input).
        orientation: vertical / flat / edge / edge_y (see above).
        role: stud, king, jack, cripple, plate, top_plate, sill, header, blocking, joist...
        rip: rip the member to this depth (blocking narrower than the stock).
    """

    def __init__(
        self,
        section: OneOf[LUMBER_NAMES] = "2x4",
        length: Num(min=10, max=12000, step=1, unit="mm") = 2353,
        orientation: Literal["vertical", "flat", "edge", "edge_y"] = "vertical",
        role: str = "stud",
        rip: Optional[float] = None,
    ):
        from .units import length as _len

        lum = lumber(section)
        L = _len(length, "length")
        if L <= 0:
            raise InvalidDimension(f"FramingMember: length must be > 0 (got {L})")
        b, d = lum.thickness, lum.depth
        if rip is not None:
            r = float(rip)
            if not (5.0 <= r <= d):
                raise InvalidDimension(
                    f"FramingMember: rip {r:g} mm outside 5..{d:g} for a {section}"
                )
            d = r
        self._arch_init("spf", f"{section} {role}")
        r_e = EASED_EDGE if rip is None else 0.0
        if orientation == "vertical":
            self.prism(rounded_rect(0, 0, b, d, r_e), 0.0, L)
            dims = (b, d, L)
        elif orientation == "flat":
            self.prism(
                rounded_rect(0, 0, d, b, r_e), 0.0, L, normal=(1, 0, 0), x_dir=(0, 1, 0)
            )
            dims = (L, d, b)
        elif orientation == "edge":
            self.prism(
                rounded_rect(0, 0, b, d, r_e), 0.0, L, normal=(1, 0, 0), x_dir=(0, 1, 0)
            )
            dims = (L, b, d)
        elif orientation == "edge_y":
            # along +Y on edge: sketch u = Z, v = X (normal +Y, x_dir +Z)
            self.prism(
                rounded_rect(0, 0, d, b, r_e), 0.0, L, normal=(0, 1, 0), x_dir=(0, 0, 1)
            )
            dims = (b, L, d)
        else:
            raise InvalidDimension(
                f"FramingMember: orientation {orientation!r} not vertical/flat/edge/edge_y"
            )
        object.__setattr__(self, "section", lum.nominal)
        object.__setattr__(self, "length", L)
        object.__setattr__(self, "orientation", orientation)
        object.__setattr__(self, "role", role)
        object.__setattr__(self, "dims", dims)
        self._note(section=lum.nominal, length=round(L, 1), role=role)
        self.paint(SPRUCE)

    def __bom__(self) -> Dict[str, Any]:
        out = super().__bom__()
        out["procurement"] = "buy"
        out["extra"].update(
            {"cut_length_mm": round(self.length, 1), "stock": self.section}
        )
        return out


@part(category="Architecture/Framing", name="Header spacer", bom={"procurement": "buy"})
class HeaderSpacer(ArchPart):
    """Spacer between header plies: 1/2" plywood, or rigid foam when the gap
    is wider than 19 mm (an insulated header).

    Args:
        thickness: spacer thickness across the wall.
        length: header length.
        depth: header depth.
    """

    def __init__(
        self,
        thickness: Num(min=1, max=150, unit="mm") = 12.7,
        length: Num(min=100, max=6000, unit="mm") = 1000,
        depth: Num(min=38, max=300, unit="mm") = 235,
    ):
        t, L, d = float(thickness), float(length), float(depth)
        foam = t > 19.0
        self._arch_init("mineral_wool" if foam else "plywood", "header spacer")
        self.prism(rect(0, 0, t, d), 0.0, L, normal=(1, 0, 0), x_dir=(0, 1, 0))
        object.__setattr__(self, "dims", (L, t, d))
        object.__setattr__(self, "role", "spacer")
        self._note(spacer="rigid foam" if foam else "plywood", thickness=t)
        self.paint(FOAM if foam else PLY)


# --------------------------------------------------------------------------- #
# Layout
# --------------------------------------------------------------------------- #


def stud_positions(length_: float, spacing: float, b: float = 38.0) -> List[float]:
    """Left edges (x) of the common studs of a ``length_`` wall at ``spacing``
    on centre from its start: an end stud flush at each end, the others
    centred on the layout marks (``i * spacing``)."""
    if spacing <= b:
        raise InvalidDimension(
            f"stud spacing {spacing:g} mm must exceed the stud thickness {b:g}"
        )
    xs = [0.0]
    i = 1
    while True:
        x = i * spacing - b / 2.0
        if x + b > length_ - b - 1e-6:
            break
        xs.append(x)
        i += 1
    if length_ - b > 1e-6:
        xs.append(length_ - b)
    return xs


@dataclass
class FramedOpening:
    """A rough opening in a stud frame: ``x`` = left edge, ``width`` x
    ``height`` above ``sill`` (0 for a door: from the wall base)."""

    x: float
    width: float
    height: float
    sill: float = 0.0
    kind: str = "window"
    header: Optional[str] = None  # override, e.g. "2-2x10"
    # filled by the frame:
    jacks: int = 0
    kings: int = 0
    header_size: str = ""
    header_table: str = ""

    @property
    def top(self) -> float:
        return self.sill + self.height


def _spacing(value: Any) -> float:
    if isinstance(value, str) and value in STUD_SPACINGS:
        return STUD_SPACINGS[value]
    return length(value, "spacing")


@assembly(
    category="Architecture/Framing",
    name="Stud wall frame",
    standard="IRC R602",
    configurations={
        '2x4 @ 16", 12 ft, window': preset(
            length="12'",
            stud="2x4",
            spacing='16" o.c.',
            openings="window:4'0\":3'0\"x4'0\"@3'0\"",
        ),
        '2x6 @ 24", 16 ft, door + window': preset(
            length="16'",
            stud="2x6",
            spacing='24" o.c.',
            openings="door:2'0\":3'0\"x6'10-1/2\",window:9'0\":4'0\"x4'0\"@3'0\"",
        ),
        "2x4 @ 400 mm, 4.8 m": preset(
            length=4800, stud="2x4", spacing="400 mm", openings=""
        ),
    },
)
class StudFrame(Assembly):
    """A wood-stud wall frame per IRC R602 with framed openings.

    Args:
        length: wall length.
        height: frame height to the top of the double top plate (default:
            92-5/8" precut stud + 3 plates = 97-1/8", an 8 ft ceiling).
        stud: stud size (2x4, 2x6...).
        spacing: on-centre spacing ('16" o.c.', '24" o.c.', '400 mm', '600 mm' or a length).
        openings: comma-separated ``kind:x:WxH[@sill]`` rough openings
            (``door:2'0":3'0"x6'10-1/2"``, ``window:4':3'x4'@3'``).
        exterior: exterior wall (IRC R602.7(1) headers) or interior (R602.7(2)).
        supports: what the wall carries (roof, 1 floor, 2 floors, nonbearing).
        building_width: building width for header sizing (12 / 24 / 36 ft columns).
        header_style: fill (deepest table header that fits under the top plate,
            no cripples above: common practice) or lightest (the table minimum).

    Programmatic option: ``opening_list=[FramedOpening(...)]`` instead of ``openings``.
    """

    def __init__(
        self,
        length: Num(min=300, max=20000, step=1, unit="mm") = 3658,
        height: Num(min=1000, max=6000, step=1, unit="mm") = 2467,
        stud: OneOf[["2x4", "2x6", "2x3", "2x8"]] = "2x4",
        spacing: OneOf[list(STUD_SPACINGS)] = '16" o.c.',
        openings: str = "",
        exterior: bool = True,
        supports: Literal["roof", "1 floor", "2 floors", "nonbearing"] = "roof",
        building_width: Num(min=1000, max=11000, unit="mm") = 24 * FOOT,
        header_style: Literal["fill", "lightest"] = "fill",
        **options: Any,
    ):
        (opening_list,) = _take(options, "StudFrame", "opening_list")
        L = length_ = _len_or(length, "length")
        H = _len_or(height, "height")
        s = _spacing(spacing)
        lum = lumber(stud)
        b, d = lum.thickness, lum.depth
        ops = (
            list(opening_list) if opening_list is not None else parse_openings(openings)
        )
        if H < 4 * b + 300:
            raise InvalidDimension(
                f"StudFrame: height {H:g} too low for plates and studs"
            )
        z_stud0, z_stud1 = b, H - 2 * b  # stud bottom / top
        object.__setattr__(self, "length", L)
        object.__setattr__(self, "height", H)
        object.__setattr__(self, "stud", lum.nominal)
        object.__setattr__(self, "depth", d)
        object.__setattr__(self, "spacing", s)
        object.__setattr__(self, "exterior", bool(exterior))
        object.__setattr__(self, "supports", supports)
        object.__setattr__(self, "openings", ops)
        object.__setattr__(self, "members", [])
        P = Placer(self)
        object.__setattr__(self, "_placer", P)

        def add(m: FramingMember) -> FramingMember:
            self.members.append(m)
            return m

        # --- openings: validate, size headers, reserve zones ----------------
        ops.sort(key=lambda o: o.x)
        zones: List[Tuple[float, float]] = []
        for o in ops:
            if o.width <= 0 or o.height <= 0:
                raise OpeningError(f"opening at x={o.x:g}: size must be > 0")
            if o.kind == "door":
                o.sill = 0.0
            if o.top > z_stud1 - 1e-6:
                raise OpeningError(
                    f"{o.kind} at x={o.x:g}: top {o.top:g} mm is above the top-plate underside "
                    f"{z_stud1:g} mm; lower it or raise the wall"
                )
            if o.kind == "window" and o.sill < z_stud0 + b + 1e-6:
                raise OpeningError(
                    f"window at x={o.x:g}: sill {o.sill:g} too low for a framed sill"
                )
            if o.header:
                plies, member = o.header.split("-", 1)
                o.header_size, o.header_table = o.header, "user"
                o.jacks = 1 if o.width <= 6 * FOOT else 2
                hp, hm = int(plies), lumber(member)
            else:
                ch = header_for(
                    o.width,
                    d,
                    float(building_width),
                    exterior=bool(exterior),
                    max_depth=z_stud1 - o.top,
                    fill=header_style == "fill",
                )
                o.header_size, o.header_table, o.jacks = ch.size, ch.table, ch.jacks
                hp, hm = ch.plies, lumber(ch.member)
            o.kings = 1 if o.width <= 4 * FOOT + 1e-6 else 2
            if hp * b > d + 1e-6:
                raise HeaderSizingError(
                    f"{hp} plies of {hm.nominal} ({hp * b:g} mm) do not fit a {d:g} mm wall"
                )
            if o.top + hm.depth > z_stud1 + 1e-6:
                raise OpeningError(
                    f"{o.kind} at x={o.x:g}: a {o.header_size} header ({hm.depth:g} mm) above a "
                    f"{o.top:g} mm opening top passes the top plate ({z_stud1:g}); lower the opening"
                )
            x0 = o.x - (o.jacks + o.kings) * b
            x1 = o.x + o.width + (o.jacks + o.kings) * b
            if x0 < b - 1e-6 or x1 > L - b + 1e-6:
                raise OpeningError(
                    f"{o.kind} at x={o.x:g} ({o.width:g} wide): its kings/jacks need "
                    f"{x0:.0f}..{x1:.0f}, outside the wall's end studs (0..{L:g}); move it in"
                )
            for z0, z1 in zones:
                if x0 < z1 - 1e-6 and x1 > z0 + 1e-6:
                    raise OpeningError(
                        f"{o.kind} at x={o.x:g} overlaps another opening's framing"
                    )
            zones.append((x0, x1))
            object.__setattr__(o, "_header", (hp, hm))

        # --- plates -----------------------------------------------------------
        bottom = add(FramingMember(lum.nominal, L, "flat", "bottom_plate"))
        P.ground(bottom, (0.0, 0.0, 0.0))
        plate_section = d * b - (4.0 - math.pi) * EASED_EDGE**2
        for o in ops:
            if o.kind == "door":
                before = bottom.volume
                # cut 0.5 mm past the plate all round, so the opening is clean
                bottom.prism(
                    rect(0, 0, d + 1, b + 1),
                    o.x,
                    o.x + o.width,
                    origin=(0, -0.5, -0.5),
                    normal=(1, 0, 0),
                    x_dir=(0, 1, 0),
                    cut=True,
                )
                object.__setattr__(
                    bottom, "_arch_vol", before - plate_section * o.width
                )
        # --- studs ------------------------------------------------------------
        studs: List[FramingMember] = []
        cripple_xs: List[Tuple[FramedOpening, float]] = []
        for x in stud_positions(L, s, b):
            hit = next(
                (
                    o
                    for o, z in zip(ops, zones)
                    if x < z[1] - 1e-6 and x + b > z[0] + 1e-6
                ),
                None,
            )
            if hit is not None:
                if hit.x - 1e-6 <= x and x + b <= hit.x + hit.width + 1e-6:
                    cripple_xs.append((hit, x))
                continue
            st = add(FramingMember(lum.nominal, z_stud1 - z_stud0, "vertical", "stud"))
            P.rest(st, (x, 0.0, z_stud0), bottom, (x + b / 2, d / 2, z_stud0), "stud")
            studs.append(st)
        # --- openings ---------------------------------------------------------
        for o in ops:
            hp, hm = o.__dict__["_header"]
            for side in (-1, 1):
                for k in range(o.kings):
                    x = (
                        (o.x - (o.jacks + k + 1) * b)
                        if side < 0
                        else (o.x + o.width + (o.jacks + k) * b)
                    )
                    st = add(
                        FramingMember(
                            lum.nominal, z_stud1 - z_stud0, "vertical", "king"
                        )
                    )
                    P.rest(
                        st,
                        (x, 0.0, z_stud0),
                        bottom,
                        (x + b / 2, d / 2, z_stud0),
                        "king",
                    )
                    studs.append(st)
            jack_top = o.top
            jacks_l: List[FramingMember] = []
            for side in (-1, 1):
                for k in range(o.jacks):
                    x = (o.x - (k + 1) * b) if side < 0 else (o.x + o.width + k * b)
                    jk = add(
                        FramingMember(
                            lum.nominal, jack_top - z_stud0, "vertical", "jack"
                        )
                    )
                    P.rest(
                        jk,
                        (x, 0.0, z_stud0),
                        bottom,
                        (x + b / 2, d / 2, z_stud0),
                        "jack",
                    )
                    if side < 0:
                        jacks_l.append(jk)
            # header plies (on edge) + spacer, bearing on the outermost left jack
            jl = jacks_l[-1]
            jx = P.where(jl)[0]
            hx0, hlen = o.x - o.jacks * b, o.width + 2 * o.jacks * b
            spacer_t = d - hp * b
            plies: List[Any] = []
            y = 0.0
            for k in range(hp):
                ply = add(FramingMember(hm.nominal, hlen, "edge", "header"))
                P.rest(
                    ply,
                    (hx0, y, jack_top),
                    jl,
                    (jx + b / 2, y + b / 2, jack_top),
                    "header",
                )
                plies.append(ply)
                y += b
                if k == 0 and spacer_t > 0.5:
                    sp = HeaderSpacer(spacer_t, hlen, hm.depth)
                    P.rest(
                        sp,
                        (hx0, y, jack_top),
                        jl,
                        (jx + b / 2, y + spacer_t / 2, jack_top),
                        "spacer",
                    )
                    self.members.append(sp)
                    y += spacer_t
            htop = jack_top + hm.depth
            gap = z_stud1 - htop
            above = [x for (oo, x) in cripple_xs if oo is o]
            if gap > 1.0:
                if gap < 38.0:
                    blk = _Block(hlen, d, gap)
                    P.rest(
                        blk,
                        (hx0, 0.0, htop),
                        plies[0],
                        (hx0 + hlen / 2, b / 2, htop),
                        "blocking",
                    )
                    self.members.append(blk)
                else:
                    for x in above:
                        cr = add(FramingMember(lum.nominal, gap, "vertical", "cripple"))
                        P.rest(
                            cr,
                            (x, 0.0, htop),
                            plies[0],
                            (x + b / 2, b / 2, htop),
                            "cripple",
                        )
            if o.kind == "window":
                sill = add(FramingMember(lum.nominal, o.width, "flat", "sill"))
                sill_z = o.sill - b
                low = sorted(set([o.x] + [x for x in above] + [o.x + o.width - b]))
                first = None
                for x in low:
                    cr = add(
                        FramingMember(
                            lum.nominal, sill_z - z_stud0, "vertical", "cripple"
                        )
                    )
                    P.rest(
                        cr,
                        (x, 0.0, z_stud0),
                        bottom,
                        (x + b / 2, d / 2, z_stud0),
                        "cripple",
                    )
                    first = first or cr
                P.rest(
                    sill,
                    (o.x, 0.0, sill_z),
                    first,
                    (o.x + b / 2, d / 2, sill_z),
                    "sill",
                )
        # --- top plates -------------------------------------------------------
        studs.sort(key=lambda m: P.where(m)[0])
        top1 = add(FramingMember(lum.nominal, L, "flat", "top_plate"))
        P.rest(
            top1, (0.0, 0.0, z_stud1), studs[0], (b / 2, d / 2, z_stud1), "top_plate"
        )
        # close the loop on the last stud: a clean check() proves the studs fit
        # between the plates
        last = studs[-1]
        lx = P.where(last)[0]
        P.rest(
            last,
            P.where(last),
            top1,
            (lx + b / 2, d / 2, z_stud1),
            "top_plate",
            normal=(0, 0, -1),
        )
        top2 = add(FramingMember(lum.nominal, L, "flat", "top_plate"))
        P.rest(
            top2,
            (0.0, 0.0, z_stud1 + b),
            top1,
            (L / 2, d / 2, z_stud1 + b),
            "cap_plate",
        )
        object.__setattr__(self, "bottom_plate", bottom)
        object.__setattr__(self, "top_plate", top2)
        object.__setattr__(self, "studs", studs)
        # anchors the wall uses
        self._frame_interfaces(L, H, d)

    def _frame_interfaces(self, L: float, H: float, d: float) -> None:
        from .interfaces import LayerInner, LayerOuter

        bot = self.bottom_plate
        a = bot.add_anchor(
            make_anchor("outer", (0.0, 0.0, 0.0), z_axis=(0, -1, 0), x_axis=(1, 0, 0))
        )
        bot.add_interface(LayerOuter(), a)
        c = bot.add_anchor(
            make_anchor("inner", (0.0, d, 0.0), z_axis=(0, 1, 0), x_axis=(1, 0, 0))
        )
        bot.add_interface(LayerInner(), c)
        self.expose(bot.interface("outer"), "outer")
        self.expose(bot.interface("inner"), "inner")

    # -- reports ------------------------------------------------------------- #
    def counts(self) -> Dict[str, int]:
        out: Dict[str, int] = {}
        for m in self.members:
            role = getattr(m, "role", "spacer")
            out[role] = out.get(role, 0) + 1
        return out

    def cut_list(self) -> List[Dict[str, Any]]:
        """Members grouped by (stock, cut length)."""
        rows: Dict[Tuple[str, float], Dict[str, Any]] = {}
        for m in self.members:
            if not isinstance(m, FramingMember):
                continue
            key = (m.section, round(m.length, 1))
            row = rows.setdefault(
                key, {"stock": m.section, "length_mm": key[1], "qty": 0, "roles": set()}
            )
            row["qty"] += 1
            row["roles"].add(m.role)
        return [
            dict(r, roles=sorted(r["roles"]))
            for r in sorted(rows.values(), key=lambda r: (r["stock"], -r["length_mm"]))
        ]

    @property
    def lumber_volume(self) -> float:
        return sum(m.volume for m in self.members if isinstance(m, FramingMember))

    def __checks__(self):
        from cadbuildr.foundation import issue

        found = []
        from .errors import UnknownCode

        try:
            lim = max_stud_spacing(self.stud, self.supports)
        except UnknownCode as exc:
            lim = "skip"
            found.append(
                issue(
                    "warning",
                    "architecture.stud_table",
                    f"{exc}; stud spacing / height not checked",
                    fix="engineer the wall",
                )
            )
        if lim is None:
            found.append(
                issue(
                    "error",
                    "architecture.stud_not_permitted",
                    f"IRC R602.3(5) does not permit {self.stud} studs supporting {self.supports}",
                    fix="use 2x6 studs",
                )
            )
        elif lim != "skip":
            max_s, max_h = lim
            if self.spacing > max_s + 0.5:
                found.append(
                    issue(
                        "error",
                        "architecture.stud_spacing",
                        f"{self.stud} studs at {self.spacing:.0f} mm o.c. supporting {self.supports}: "
                        f"IRC R602.3(5) allows {max_s:.0f} mm",
                        delta={"mm": self.spacing - max_s},
                        fix=f'space studs at {max_s / INCH:.0f}" o.c. or use deeper studs',
                    )
                )
            stud_h = self.height - 3 * LUMBER[self.stud].thickness
            if self.height > max_h + 0.5:
                found.append(
                    issue(
                        "warning",
                        "architecture.stud_height",
                        f"{self.height:.0f} mm wall exceeds the {max_h:.0f} mm laterally unsupported "
                        f"stud height of IRC R602.3(5) ({stud_h:.0f} mm studs)",
                        fix="engineer the wall or add mid-height bracing",
                    )
                )
        for o in self.openings:
            found.append(
                issue(
                    "info",
                    "architecture.header",
                    f"{o.kind} {o.width:.0f} x {o.height:.0f} at x={o.x:.0f}: header {o.header_size} "
                    f"({o.header_table}), {o.jacks} jack + {o.kings} king stud(s) each side",
                )
            )
        return found


def _take(options: dict, owner: str, *names: str) -> list:
    """Programmatic keyword options (kept out of the library inputs)."""
    unknown = set(options) - set(names)
    if unknown:
        raise TypeError(
            f"{owner}: unexpected keyword(s) {sorted(unknown)} (options: {list(names)})"
        )
    return [options.get(n) for n in names]


def _len_or(v: Any, name: str) -> float:
    return length(v, name)


class _Block(ArchPart):
    """Solid blocking ripped to fill a gap above a header (flat)."""

    def __init__(self, L: float = 100.0, d: float = 89.0, h: float = 20.0):
        self._arch_init("spf", "blocking")
        self.prism(rect(0, 0, d, h), 0.0, L, normal=(1, 0, 0), x_dir=(0, 1, 0))
        object.__setattr__(self, "role", "blocking")
        object.__setattr__(self, "dims", (L, d, h))
        self._note(role="blocking", rip=round(h, 1))
        self.paint(SPRUCE)


def parse_openings(spec: str) -> List[FramedOpening]:
    """``"door:2'0\\":3'0\\"x6'10-1/2\\",window:4':3'x4'@3'"`` -> openings."""
    out: List[FramedOpening] = []
    if not spec or not str(spec).strip():
        return out
    for item in _split_items(str(spec)):
        try:
            kind, x, size = item.split(":", 2)
        except ValueError:
            raise OpeningError(
                f"opening {item!r}: expected kind:x:WxH[@sill]"
            ) from None
        kind = kind.strip().lower()
        if kind not in ("door", "window"):
            raise OpeningError(f"opening {item!r}: kind must be door or window")
        sill = 0.0
        if "@" in size:
            size, sill_s = size.split("@", 1)
            sill = length(sill_s.strip(), "sill")
        if "x" not in size:
            raise OpeningError(f"opening {item!r}: size must be WxH")
        w, h = size.split("x", 1)
        out.append(
            FramedOpening(
                length(x.strip(), "x"),
                length(w.strip(), "width"),
                length(h.strip(), "height"),
                sill,
                kind,
            )
        )
    return out


def _split_items(spec: str) -> List[str]:
    return [s.strip() for s in spec.split(",") if s.strip()]

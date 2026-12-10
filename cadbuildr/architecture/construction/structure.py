"""Slabs, footings, columns and beams on the grid.

* :class:`Slab` - slab-on-grade (IRC R506: >= 3-1/2" = 89 mm) with an
  optional monolithic thickened edge (turndown footing, IRC R403.1: >= 12"
  wide, bottom >= 12" below grade), or a suspended slab with openings.
  Seats for walls (``WallSeat``), stairs and guards (``FloorSeat``) and floor
  edges (``FloorEdge``) are added with :meth:`Slab.wall_seat` /
  :meth:`Slab.floor_seat` / :meth:`Slab.floor_edge` **before** the slab is
  placed.
* :class:`StripFooting` / :class:`PadFooting` - continuous and isolated
  spread footings (IRC R403.1: 12" x 6" minimum), a pad with an optional
  pedestal. ``grid`` (``GridPoint``) sets it out on a grid node; ``top``
  (``SupportTop``) carries a column.
* :class:`Column` - steel W / HE / IPE (root fillets as arcs) or SHS / HSS
  (rounded corners, hollow) with a base plate, a timber post (4x4 / 6x6) or
  a round concrete column. ``base`` (``SupportBase``) onto a footing, ``top``
  (``SupportTop``) for beams.
* :class:`Beam` - steel section or built-up lumber (``"3-2x10"``) between
  two supports: ``end_0`` / ``end_1`` (``BeamEnd``); connecting the second
  end closes a loop, so a beam whose length does not match the grid fails.
* :class:`PostAndBeamBay` - a grid, pads, columns and beams assembled by
  connect only.

Sections: AISC Shapes Database v16.0 (W, HSS), EN 10365:2017 (HEA / HEB /
IPE), EN 10219-2 (SHS). Estimated: base plate 20 mm thick, 50 mm past the
section each side; SHS inner corner radius = outer - t.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple

from cadbuildr.foundation import Assembly, make_anchor
from cadbuildr.foundation.library import Num, OneOf
from cadbuildr.architecture._library import (
    assembly,
    part,
)  # ids architecture.<sub>:<Class>

from ._geom import ArchPart, arc_points, circle, poly, polygon_area, rect, rounded_rect
from .errors import InvalidDimension, UnknownSize
from .grid import Grid, GridDatum, Levels
from .interfaces import (
    BeamEnd,
    FloorEdge,
    FloorSeat,
    GridPoint,
    SupportBase,
    SupportTop,
    WallSeat,
)
from .standards import (
    FOOTING_MIN,
    LUMBER,
    SECTION_NAMES,
    SECTIONS,
    SLAB_MIN_THICKNESS,
    SteelSection,
    lumber,
)
from .units import INCH, length as mm, preset

__all__ = [
    "Slab",
    "StripFooting",
    "PadFooting",
    "Column",
    "Beam",
    "PostAndBeamBay",
    "i_section_points",
]

CONCRETE = "#b9b7b1"
STEEL = "#7f8a94"
TIMBER = "#c9a36b"


def _dir(angle_deg: float) -> Tuple[float, float, float]:
    a = math.radians(float(angle_deg))
    return (round(math.cos(a), 12), round(math.sin(a), 12), 0.0)


@part(
    category="Architecture/Foundations",
    name="Slab",
    standard="IRC R506, R403.1",
    configurations={
        "Slab-on-grade 26' x 20', thickened edge": preset(
            width="26'", depth="20'", thickness='4"', edge_width='12"', edge_depth='18"'
        ),
        "Slab 8 x 6 m, 150 mm, no turndown": preset(
            width=8000, depth=6000, thickness=150, edge_depth=0
        ),
    },
)
class Slab(ArchPart):
    """A concrete slab: top at z = 0, the plan rectangle from (0, 0) to (width, depth).

    Args:
        width: slab size along X.
        depth: slab size along Y.
        thickness: slab thickness (IRC R506.1: >= 3-1/2").
        edge_width: thickened-edge (turndown) width.
        edge_depth: total depth at the edge, from the slab top (0 = no turndown).
        holes: comma-separated ``x:y:w:d`` openings through the slab.
        grade: finished grade below the slab top (for the frost-depth check).
    """

    def __init__(
        self,
        width: Num(min=500, max=60000, unit="mm") = 7925,
        depth: Num(min=500, max=60000, unit="mm") = 6096,
        thickness: Num(min=50, max=600, unit="mm") = 101.6,
        edge_width: Num(min=0, max=1500, unit="mm") = 304.8,
        edge_depth: Num(min=0, max=2000, unit="mm") = 457.2,
        holes: str = "",
        grade: Num(min=0, max=1000, unit="mm") = 152.4,
    ):
        W, D = mm(width, "width"), mm(depth, "depth")
        t = mm(thickness, "thickness")
        ew, ed = mm(edge_width, "edge_width"), mm(edge_depth, "edge_depth")
        g = mm(grade, "grade")
        self._arch_init("concrete", "slab")
        self.box_prism((0.0, 0.0, -t), (W, D, 0.0))
        if ed > t + 1e-6:
            if 2 * ew >= min(W, D):
                raise InvalidDimension(
                    f"Slab: edge_width {ew:g} too wide for a {W:g} x {D:g} slab"
                )
            self.prism(rect(0, 0, W, D), -ed, -t)
            self.prism(rect(ew, ew, W - ew, D - ew), -ed, -t, cut=True)
        for item in [s for s in str(holes or "").split(",") if s.strip()]:
            x, y, w, d = (float(v) for v in item.split(":"))
            if x < 0 or y < 0 or x + w > W or y + d > D:
                raise InvalidDimension(f"Slab: hole {item!r} is off the slab")
            before = self.volume
            self.box_prism((x, y, -t - 0.5), (x + w, y + d, 0.5), cut=True)
            object.__setattr__(self, "_arch_vol", before - w * d * t)
        object.__setattr__(self, "plan", (W, D))
        object.__setattr__(self, "thickness", t)
        object.__setattr__(self, "edge", (ew, ed))
        object.__setattr__(self, "grade", g)
        object.__setattr__(self, "_seats", 0)
        self._note(
            area_m2=round(W * D / 1e6, 3), concrete_m3=round(self.volume / 1e9, 3)
        )
        self.paint(CONCRETE)

    # -- seats (add before placing the slab) -------------------------------- #
    def _seat(
        self, kind: Any, x: Any, y: Any, angle: float, name: Optional[str], **kw: Any
    ) -> Any:
        k = self.__dict__["_seats"]
        object.__setattr__(self, "_seats", k + 1)
        name = name or f"{type(kind).__name__.lower()}_{k}"
        a = self.add_anchor(
            make_anchor(
                name,
                (mm(x, "x"), mm(y, "y"), 0.0),
                z_axis=(0, 0, 1),
                x_axis=_dir(angle),
            )
        )
        return self.add_interface(kind, a)

    def wall_seat(
        self,
        x: Any,
        y: Any,
        angle: float = 0.0,
        thickness: Any = None,
        name: Optional[str] = None,
    ) -> Any:
        """``WallSeat`` at (x, y) on the top, the wall running at ``angle`` degrees from +X."""
        return self._seat(
            WallSeat(thickness=None if thickness is None else mm(thickness)),
            x,
            y,
            angle,
            name,
        )

    def floor_seat(
        self, x: Any, y: Any, angle: float = 0.0, name: Optional[str] = None
    ) -> Any:
        """``FloorSeat`` at (x, y): a stair foot or guard start, its run at ``angle``."""
        return self._seat(FloorSeat(surface="slab"), x, y, angle, name)

    def __checks__(self):
        from cadbuildr.foundation import issue

        out = []
        if self.thickness < SLAB_MIN_THICKNESS - 0.5:
            out.append(
                issue(
                    "error",
                    "architecture.slab_thickness",
                    f'slab {self.thickness:.0f} mm < 89 mm (3-1/2", IRC R506.1)',
                    fix="thicken the slab",
                )
            )
        ew, ed = self.edge
        if ed > self.thickness:
            if ew < FOOTING_MIN["width"] - 0.5:
                out.append(
                    issue(
                        "error",
                        "architecture.footing_width",
                        f'thickened edge {ew:.0f} mm wide < 305 mm (12", IRC R403.1)',
                    )
                )
            below = ed - self.grade
            if below < FOOTING_MIN["depth_below_grade"] - 0.5:
                out.append(
                    issue(
                        "error",
                        "architecture.footing_depth",
                        f'edge footing bottom {below:.0f} mm below grade < 305 mm (12", IRC R403.1.4)',
                        fix="deepen the turndown (frost depth may need more)",
                    )
                )
        return out


@part(category="Architecture/Foundations", name="Strip footing", standard="IRC R403.1")
class StripFooting(ArchPart):
    """A continuous spread footing along +X, top at z = 0, centred on Y = 0.

    Args:
        length: footing length.
        width: footing width (IRC Table R403.1(1): >= 12").
        thickness: footing thickness (IRC R403.1.1: >= 6").
    """

    def __init__(
        self,
        length: Num(min=300, max=60000, unit="mm") = 6000,
        width: Num(min=100, max=3000, unit="mm") = 406.4,
        thickness: Num(min=50, max=1500, unit="mm") = 203.2,
    ):
        L, w, t = mm(length, "length"), mm(width, "width"), mm(thickness, "thickness")
        self._arch_init("concrete", "strip footing")
        self.box_prism((0.0, -w / 2, -t), (L, w / 2, 0.0))
        a = self.add_anchor(
            make_anchor("top", (L / 2, 0.0, 0.0), z_axis=(0, 0, 1), x_axis=(1, 0, 0))
        )
        self.add_interface(SupportTop(width=L, depth=w), a)
        b = self.add_anchor(
            make_anchor("start", (0.0, 0.0, 0.0), z_axis=(0, 0, 1), x_axis=(1, 0, 0))
        )
        self.add_interface(WallSeat(thickness=None), b)
        object.__setattr__(self, "dims", (L, w, t))
        self.paint(CONCRETE)

    def __checks__(self):
        from cadbuildr.foundation import issue

        L, w, t = self.dims
        out = []
        if w < FOOTING_MIN["width"] - 0.5:
            out.append(
                issue(
                    "error",
                    "architecture.footing_width",
                    f'strip footing {w:.0f} mm wide < 305 mm (12", IRC R403.1)',
                )
            )
        if t < FOOTING_MIN["thickness"] - 0.5:
            out.append(
                issue(
                    "error",
                    "architecture.footing_thickness",
                    f'strip footing {t:.0f} mm thick < 152 mm (6", IRC R403.1.1)',
                )
            )
        return out


@part(
    category="Architecture/Foundations",
    name="Pad footing",
    standard="IRC R403.1",
    configurations={
        "600 square, 300 deep": preset(width=600, thickness=300),
        "2' square with 16\" pedestal": preset(
            width='24"', thickness='12"', pedestal='16"', pedestal_height='12"'
        ),
    },
)
class PadFooting(ArchPart):
    """An isolated square footing (optionally with a pedestal), top centre at the origin.

    Args:
        width: pad width (square).
        thickness: pad thickness.
        pedestal: pedestal width (0 = none).
        pedestal_height: pedestal height above the pad.
        top_offset: top of the support relative to the grid level (negative = below).
    """

    def __init__(
        self,
        width: Num(min=200, max=5000, unit="mm") = 610,
        thickness: Num(min=100, max=2000, unit="mm") = 305,
        pedestal: Num(min=0, max=2000, unit="mm") = 0,
        pedestal_height: Num(min=0, max=3000, unit="mm") = 0,
        top_offset: Num(min=-3000, max=3000, unit="mm") = 0,
    ):
        w, t = mm(width, "width"), mm(thickness, "thickness")
        pw, ph = mm(pedestal, "pedestal"), mm(pedestal_height, "pedestal_height")
        off = mm(top_offset, "top_offset")
        if pw <= 0:
            ph = 0.0
        if pw > w:
            raise InvalidDimension(
                f"PadFooting: pedestal {pw:g} wider than the pad {w:g}"
            )
        self._arch_init("concrete", "pad footing")
        top = 0.0
        self.box_prism((-w / 2, -w / 2, -t - ph), (w / 2, w / 2, -ph))
        if pw > 0 and ph > 0:
            self.box_prism((-pw / 2, -pw / 2, -ph), (pw / 2, pw / 2, 0.0))
            sw = pw
        else:
            sw = w
        a = self.add_anchor(
            make_anchor("top", (0.0, 0.0, top), z_axis=(0, 0, 1), x_axis=(1, 0, 0))
        )
        self.add_interface(SupportTop(width=sw, depth=sw), a)
        g = self.add_anchor(
            make_anchor("grid", (0.0, 0.0, -off), z_axis=(0, 0, -1), x_axis=(1, 0, 0))
        )
        self.add_interface(GridPoint(element="footing"), g)
        object.__setattr__(self, "dims", (w, t, pw, ph))
        self.paint(CONCRETE)

    def __checks__(self):
        from cadbuildr.foundation import issue

        w, t, _, _ = self.dims
        out = []
        if w < FOOTING_MIN["width"] - 0.5:
            out.append(
                issue(
                    "error",
                    "architecture.footing_width",
                    f'pad {w:.0f} mm < 305 mm (12", IRC R403.1)',
                )
            )
        if t < FOOTING_MIN["thickness"] - 0.5:
            out.append(
                issue(
                    "error",
                    "architecture.footing_thickness",
                    f'pad {t:.0f} mm thick < 152 mm (6", IRC R403.1.1)',
                )
            )
        return out


def i_section_points(s: SteelSection, n: int = 4) -> List[Tuple[float, float]]:
    """Outline of an I / H section centred on the origin (X = flange width,
    Y = depth), root fillets as ``n``-segment arcs."""
    d, b, tw, tf, r = s.d, s.bf, s.tw, s.tf, s.r
    x_w, y_f = tw / 2, d / 2 - tf
    pts: List[Tuple[float, float]] = []
    pts += [(-b / 2, -d / 2), (b / 2, -d / 2), (b / 2, -y_f)]
    # bottom-right root fillet: centre (x_w + r, -y_f + r), from 270 to 180 deg
    pts += arc_points(x_w + r, -y_f + r, r, 270, 180, n)
    pts += arc_points(x_w + r, y_f - r, r, 180, 90, n)
    pts += [(b / 2, y_f), (b / 2, d / 2), (-b / 2, d / 2), (-b / 2, y_f)]
    pts += arc_points(-x_w - r, y_f - r, r, 90, 0, n)
    pts += arc_points(-x_w - r, -y_f + r, r, 0, -90, n)
    pts += [(-b / 2, -y_f)]
    return pts


def _section_shapes(
    section: str,
) -> Tuple[List[Any], List[Any], Tuple[float, float], str, Dict[str, Any]]:
    """(solid shapes, hole shapes, (width x, depth y), material, info) of a column / beam section."""
    if section in SECTIONS:
        s = SECTIONS[section]
        if s.kind == "I":
            return (
                [poly(i_section_points(s))],
                [],
                (s.bf, s.d),
                "steel",
                {"published_area": s.area, "source": s.source},
            )
        ri = max(s.r - s.tw, 0.5)
        outer = rounded_rect(-s.bf / 2, -s.d / 2, s.bf / 2, s.d / 2, s.r)
        inner = rounded_rect(
            -s.bf / 2 + s.tw, -s.d / 2 + s.tw, s.bf / 2 - s.tw, s.d / 2 - s.tw, ri
        )
        return (
            [outer],
            [inner],
            (s.bf, s.d),
            "steel",
            {"published_area": s.area, "source": s.source},
        )
    if section.startswith("round"):
        dia = mm(section.split(" ", 1)[1] if " " in section else 300, "diameter")
        return [circle(0, 0, dia / 2)], [], (dia, dia), "concrete", {}
    if "-" in section and section.split("-", 1)[0].isdigit():
        n, member = section.split("-", 1)
        lum = lumber(member)
        w = int(n) * lum.thickness
        shapes = [
            rect(
                -w / 2 + k * lum.thickness,
                -lum.depth / 2,
                -w / 2 + (k + 1) * lum.thickness,
                lum.depth / 2,
            )
            for k in range(int(n))
        ]
        return (
            shapes,
            [],
            (w, lum.depth),
            "spf",
            {"plies": int(n), "member": lum.nominal},
        )
    if section in LUMBER:
        lum = LUMBER[section]
        return (
            [
                rounded_rect(
                    -lum.thickness / 2,
                    -lum.depth / 2,
                    lum.thickness / 2,
                    lum.depth / 2,
                    3.2,
                )
            ],
            [],
            (lum.thickness, lum.depth),
            "spf",
            {},
        )
    raise UnknownSize(
        f"unknown section {section!r}; one of {SECTION_NAMES}, a lumber size (6x6), "
        "built-up lumber ('3-2x10') or 'round <diameter>'"
    )


COLUMN_SECTIONS = SECTION_NAMES + ["4x4", "6x6", "round 300"]
BEAM_SECTIONS = SECTION_NAMES + ["2-2x10", "3-2x10", "3-2x12", "4x6", "6x6"]


@part(
    category="Architecture/Structure",
    name="Column",
    configurations={
        "W8x31 steel, 3 m": preset(section="W8x31", height=3000),
        "HEA200, 3.2 m": preset(section="HEA200", height=3200),
        "HSS4x4x1/4 post": preset(section="HSS4x4x1/4", height=2700),
        "6x6 timber post": preset(section="6x6", height=2400, base_plate=False),
        "Round concrete 300": preset(
            section="round 300", height=3000, base_plate=False
        ),
    },
)
class Column(ArchPart):
    """A column / post standing on its base centre (origin), up +Z.

    Args:
        section: steel (W, HE, IPE, HSS / SHS), lumber (4x4, 6x6) or "round <dia>".
        height: overall height including the base plate.
        base_plate: add a steel base plate (steel sections).
        rotate: turn the section 90° (strong axis along Y).
    """

    def __init__(
        self,
        section: OneOf[COLUMN_SECTIONS] = "W8x31",
        height: Num(min=300, max=20000, unit="mm") = 3000,
        base_plate: bool = True,
        rotate: bool = False,
    ):
        H = mm(height, "height")
        solids, holes, (bx, by), mat, info = _section_shapes(section)
        self._arch_init(mat, f"column {section}")
        z0 = 0.0
        if base_plate and mat == "steel":
            pt, ext = 20.0, 50.0
            self.box_prism(
                (-bx / 2 - ext, -by / 2 - ext, 0.0), (bx / 2 + ext, by / 2 + ext, pt)
            )
            z0 = pt
        xd = (0.0, 1.0, 0.0) if rotate else (1.0, 0.0, 0.0)
        for sh in solids:
            self.prism(sh, z0, H, x_dir=xd)
        for sh in holes:
            self.prism(sh, z0 + 0.0, H, x_dir=xd, cut=True)
        if rotate:
            bx, by = by, bx
        a = self.add_anchor(
            make_anchor("base", (0, 0, 0), z_axis=(0, 0, -1), x_axis=(1, 0, 0))
        )
        self.add_interface(
            SupportBase(
                width=round(bx + (100 if z0 else 0), 3),
                depth=round(by + (100 if z0 else 0), 3),
            ),
            a,
        )
        t = self.add_anchor(
            make_anchor("top", (0, 0, H), z_axis=(0, 0, 1), x_axis=(1, 0, 0))
        )
        self.add_interface(SupportTop(width=round(bx, 3), depth=round(by, 3)), t)
        object.__setattr__(self, "section", section)
        object.__setattr__(
            self,
            "section_area",
            sum(s.area for s in solids) - sum(h.area for h in holes),
        )
        object.__setattr__(self, "footprint", (bx, by))
        object.__setattr__(self, "info", info)
        self._note(section=section, height=round(H, 1))
        self.paint(STEEL if mat == "steel" else (TIMBER if mat == "spf" else CONCRETE))


@part(
    category="Architecture/Structure",
    name="Beam",
    configurations={
        "W12x26, 6 m span": preset(section="W12x26", span=6000, bearing=203),
        "3-2x10 header beam, 12 ft": preset(section="3-2x10", span="12'", bearing=140),
        "IPE240, 5 m": preset(section="IPE240", span=5000, bearing=200),
    },
)
class Beam(ArchPart):
    """A beam along +X between two supports ``span`` apart (support centres),
    extending ``bearing / 2`` past each; underside at z = 0, centred on Y = 0.

    Args:
        section: steel, built-up lumber ("3-2x10") or solid lumber.
        span: centre-to-centre distance of the supports.
        bearing: bearing length on each support (the support's size along the beam).
        along: grid direction the beam runs in (x or y), for the end anchors' clocking.
    """

    def __init__(
        self,
        section: OneOf[BEAM_SECTIONS] = "W12x26",
        span: Num(min=300, max=30000, unit="mm") = 6000,
        bearing: Num(min=10, max=1000, unit="mm") = 203,
        along: Literal["x", "y"] = "x",
    ):
        S, b = mm(span, "span"), mm(bearing, "bearing")
        solids, holes, (bw, bd), mat, info = _section_shapes(section)
        L = S + b
        self._arch_init(mat, f"beam {section}")
        # section drawn in the YZ plane (sketch u = Y, v = Z), centred, underside at z = 0
        for sh in solids:
            self.prism(
                _lift(sh, bd / 2), -b / 2, L - b / 2, normal=(1, 0, 0), x_dir=(0, 1, 0)
            )
        for sh in holes:
            self.prism(
                _lift(sh, bd / 2),
                -b / 2,
                L - b / 2,
                normal=(1, 0, 0),
                x_dir=(0, 1, 0),
                cut=True,
            )
        xa = (1.0, 0.0, 0.0) if along == "x" else (0.0, -1.0, 0.0)
        for k, x in enumerate((0.0, S)):
            a = self.add_anchor(
                make_anchor(f"end_{k}", (x, 0.0, 0.0), z_axis=(0, 0, -1), x_axis=xa)
            )
            self.add_interface(BeamEnd(depth=round(bd, 3), bearing=round(b, 3)), a)
        object.__setattr__(self, "section", section)
        object.__setattr__(self, "length", L)
        object.__setattr__(self, "depth", bd)
        object.__setattr__(
            self,
            "section_area",
            sum(s.area for s in solids) - sum(h.area for h in holes),
        )
        self._note(section=section, length=round(L, 1), span=round(S, 1))
        self.paint(STEEL if mat == "steel" else TIMBER)


def _lift(shape: Any, dz: float) -> Any:
    """``shape`` moved up by ``dz`` in its sketch v direction."""
    from ._geom import Shape

    d = dict(shape.data)
    if shape.kind == "poly":
        pts = [(x, y + dz) for x, y in d["pts"]]
        return poly(pts)
    d["cy"] = d["cy"] + dz
    return Shape(shape.kind, d, shape.area, [(x, y + dz) for x, y in shape.outline])


@assembly(
    category="Architecture/Structure",
    name="Post-and-beam bay",
    configurations={
        "2 x 1 bays, W8x31 / W12x26": preset(x_spacings="6000,6000", y_spacings="5000"),
        "Timber porch 2 bays": preset(
            x_spacings="8',8'",
            y_spacings="6'",
            column="6x6",
            beam="3-2x10",
            height="8'",
        ),
    },
)
class PostAndBeamBay(Assembly):
    """A grid with a pad footing and a column on every node and beams along the
    lettered direction, all placed with connect (the beams close loops).

    Args:
        x_spacings: lettered-axis spacings (comma separated).
        y_spacings: numbered-axis spacings.
        column: column section.
        beam: beam section.
        height: column height.
    """

    def __init__(
        self,
        x_spacings: str = "6000,6000",
        y_spacings: str = "5000",
        column: OneOf[COLUMN_SECTIONS] = "W8x31",
        beam: OneOf[BEAM_SECTIONS] = "W12x26",
        height: Num(min=1000, max=10000, unit="mm") = 3000,
    ):
        datum = GridDatum(x_spacings, y_spacings)
        grid: Grid = datum.grid
        self.ground(datum)
        cols: Dict[str, Column] = {}
        for node in grid.nodes():
            pad = PadFooting(width=900 if column in SECTIONS else 610, thickness=305)
            self.connect(pad.interface("grid"), datum.interface(node))
            col = Column(column, height, base_plate=column in SECTIONS)
            self.connect(col.interface("base"), pad.interface("top"))
            cols[node] = col
        beams = []
        xs, ys = list(grid.x_axes), list(grid.y_axes)
        for ya in ys:
            for xa, xb in zip(xs, xs[1:]):
                a, b = cols[f"{xa}{ya}"], cols[f"{xb}{ya}"]
                bw = a.footprint[0]
                bm = Beam(beam, grid.spacing(f"{xa}{ya}", f"{xb}{ya}"), bearing=bw)
                self.connect(bm.interface("end_0"), a.interface("top"))
                self.connect(bm.interface("end_1"), b.interface("top"))  # closes a loop
                beams.append(bm)
        object.__setattr__(self, "grid", grid)
        object.__setattr__(self, "columns", cols)
        object.__setattr__(self, "beams", beams)

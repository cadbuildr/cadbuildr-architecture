"""Steel member and plate parts (library configurables, millimetres).

Every member follows the analysis *member contract*:

- part-local frame: the member runs along **+Z** from the origin; the
  section depth is **+Y**, the width **+X**;
- anchors: ``start`` (identity, what :func:`ground_member` grounds),
  ``end_a`` / ``end_b`` (end faces, normals out of the member) and
  ``top`` / ``bottom`` (outer flange faces at the start, anchor X along the
  member, so ``part.anchor("top").offset([d, 0, 0])`` is ``d`` mm along it);
- interfaces: :class:`PlaneFace` on both end faces (plates mate face to face);
- ``structural_member()``: section + grade + *system line* (the analytical
  centre line, which :meth:`with_system_line` can extend past the cut piece,
  e.g. to a column centre line) for :func:`idealize_members`.

Section dimensions come from :mod:`cadbuildr.architecture.steel.standards`, the same
tables the analysis uses.
"""

from __future__ import annotations

from typing import ClassVar, Literal

from cadbuildr.analysis.core.section_properties import en10219_corner_radii
from cadbuildr.analysis.interop.members import StructuralMember
from cadbuildr.foundation import (
    Circle,
    Extrusion,
    Part,
    Point,
    Rectangle,
    Sketch,
    make_anchor,
)
from cadbuildr.foundation.interfaces import PlaneFace, ScrewHole
from cadbuildr.foundation.library import Num, OneOf
from cadbuildr.architecture._library import part  # ids architecture.<sub>:<Class>

from .standards import (
    BOLT_SIZES,
    HOLLOW_SECTIONS,
    I_SECTIONS,
    PLATE_THICKNESSES,
    STEEL_GRADES,
    steel_material,
    steel_section,
)

STEEL = "#8a9099"
PRIMER = "#b5523b"

__all__ = ["BasePlate", "HollowSection", "RolledBeam", "SteelPlate"]


def _polygon(sketch: Sketch, pts):
    pencil = sketch.pencil
    pencil.move_to(*pts[0])
    for p in pts[1:]:
        pencil.line_to(*p)
    return pencil.close()


def _i_profile(sketch: Sketch, h: float, b: float, tw: float, tf: float, r: float):
    """I / H outline with the four web-to-flange root fillets of radius ``r``
    (parallel flanges, sharp flange tips — as EN 10365 IPE / HE and AISC W)."""
    w, hh, t = b / 2, h / 2, tw / 2
    p = sketch.pencil
    p.move_to(0.0, -hh)
    p.line_to(w, -hh)
    p.line_to(w, -hh + tf)
    if r > 0:
        p.line_to(t + r, -hh + tf)
        p.tangent_arc_to(t, -hh + tf + r)
        p.line_to(t, hh - tf - r)
        p.tangent_arc_to(t + r, hh - tf)
    else:
        p.line_to(t, -hh + tf)
        p.line_to(t, hh - tf)
    p.line_to(w, hh - tf)
    p.line_to(w, hh)
    p.line_to(-w, hh)
    p.line_to(-w, hh - tf)
    if r > 0:
        p.line_to(-t - r, hh - tf)
        p.tangent_arc_to(-t, hh - tf - r)
        p.line_to(-t, -hh + tf + r)
        p.tangent_arc_to(-t - r, -hh + tf)
    else:
        p.line_to(-t, hh - tf)
        p.line_to(-t, -hh + tf)
    p.line_to(-w, -hh + tf)
    p.line_to(-w, -hh)
    return p.close()


def _rounded_rect(sketch: Sketch, w: float, h: float, r: float):
    """Centred rectangle with corner radius ``r`` (tangent arcs)."""
    if r <= 0:
        return _polygon(sketch, _rect(w, h))
    a, c = w / 2, h / 2
    p = sketch.pencil
    p.move_to(0.0, -c)
    p.line_to(a - r, -c)
    p.tangent_arc_to(a, -c + r)
    p.line_to(a, c - r)
    p.tangent_arc_to(a - r, c)
    p.line_to(-a + r, c)
    p.tangent_arc_to(-a, c - r)
    p.line_to(-a, -c + r)
    p.tangent_arc_to(-a + r, -c)
    return p.close()


def _rect(w: float, h: float):
    return [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]


class _Member(Part):
    """Shared anchors / interfaces / idealization of a straight member."""

    KIND: ClassVar[str] = "member"

    def _member_frame(self, length: float, depth: float) -> None:
        self.length = float(length)
        self._system = (0.0, 0.0)
        self.add_anchor(make_anchor("start", (0.0, 0.0, 0.0)))
        end_a = self.add_anchor(make_anchor("end_a", (0.0, 0.0, 0.0), z_down=True))
        end_b = self.add_anchor(make_anchor("end_b", (0.0, 0.0, self.length)))
        self.add_anchor(
            make_anchor(
                "top", (0.0, depth / 2, 0.0), z_axis=(0, 1, 0), x_axis=(0, 0, 1)
            )
        )
        self.add_anchor(
            make_anchor(
                "bottom", (0.0, -depth / 2, 0.0), z_axis=(0, -1, 0), x_axis=(0, 0, 1)
            )
        )
        self.add_interface(PlaneFace(name="end_a"), end_a)
        self.add_interface(PlaneFace(name="end_b"), end_b)

    def with_system_line(
        self, start_extension: float = 0.0, end_extension: float = 0.0
    ):
        """Extend (or shorten, negative) the analytical line past the cut
        ends, e.g. a beam framing between column flanges reaches the column
        centre lines. Returns ``self``."""
        self._system = (float(start_extension), float(end_extension))
        return self

    def structural_member(self) -> StructuralMember:
        s, e = self._system
        return StructuralMember(
            section=steel_section(self.section),
            material=steel_material(self.grade),
            start=(0.0, 0.0, -s),
            end=(0.0, 0.0, self.length + e),
            kind=self.KIND,
        )

    @property
    def mass_kg(self) -> float:
        """Mass of the cut piece (kg) from the tabulated section area."""
        return steel_section(self.section).mass_per_m(7850.0) * self.length / 1000.0


@part(
    category="Sections",
    name="Rolled I/H beam",
    standard="EN 10365 / AISC",
    configurations={
        "IPE 200 x 3 m": dict(section="IPE 200", length=3000),
        "HEA 200 column": dict(section="HEA 200", length=4000),
        "W8x31 x 12 ft": dict(section="W8x31", length=3658, grade="A992"),
    },
)
class RolledBeam(_Member):
    """Hot-rolled I / H section (IPE, HEA, HEB, AISC W) cut to length.

    Drawn with the tabulated web-to-flange root fillets (EN 10365 ``r``,
    AISC ``k_des - tf``); the analysis section uses the same radius.

    Args:
        section: tabulated designation (``IPE 200``, ``HEB 240``, ``W8x31``…).
        length: cut length along the member axis (+Z).
        grade: steel grade (yield strength and stiffness for analysis).
    """

    KIND: ClassVar[str] = "beam"

    def __init__(
        self,
        section: OneOf[I_SECTIONS] = "IPE 200",
        length: Num(min=100, max=24000, step=10) = 3000,
        grade: OneOf[STEEL_GRADES] = "S355",
    ):
        if section not in I_SECTIONS:
            raise KeyError(f"RolledBeam: unknown section '{section}'")
        if length <= 0:
            raise ValueError("RolledBeam: length must be > 0")
        d = I_SECTIONS[section]
        self.section, self.grade = section, grade
        s = Sketch(self.xy())
        self.add_operation(
            Extrusion(
                _i_profile(s, d["h"], d["b"], d["tw"], d["tf"], d["r"]), float(length)
            )
        )
        self._member_frame(length, d["h"])
        self.paint(STEEL)


@part(
    category="Sections",
    name="Hollow section (SHS / RHS)",
    standard="EN 10219",
    configurations={
        "SHS 100x100x6 x 3 m": dict(section="SHS 100x100x6", length=3000),
        "RHS 150x100x6 x 4 m": dict(section="RHS 150x100x6", length=4000),
    },
)
class HollowSection(_Member):
    """Square / rectangular hollow section cut to length, with the EN 10219-2
    corner radii (``ro = 2t`` / ``2.5t`` / ``3t``, ``ri = ro - t``) in both
    the solid and the analysis section.

    Args:
        section: tabulated designation, depth first for RHS (``RHS 150x100x6``).
        length: cut length along the member axis (+Z).
        grade: steel grade.
    """

    KIND: ClassVar[str] = "column"

    def __init__(
        self,
        section: OneOf[HOLLOW_SECTIONS] = "SHS 100x100x6",
        length: Num(min=100, max=24000, step=10) = 3000,
        grade: OneOf[STEEL_GRADES] = "S355",
    ):
        if section not in HOLLOW_SECTIONS:
            raise KeyError(f"HollowSection: unknown section '{section}'")
        if length <= 0:
            raise ValueError("HollowSection: length must be > 0")
        d = HOLLOW_SECTIONS[section]
        self.section, self.grade = section, grade
        b, h, t = d["b"], d["h"], d["t"]
        ro, ri = en10219_corner_radii(t)
        self.add_operation(
            Extrusion(_rounded_rect(Sketch(self.xy()), b, h, ro), float(length))
        )
        self.add_operation(
            Extrusion(
                _rounded_rect(Sketch(self.xy()), b - 2 * t, h - 2 * t, ri),
                0.0,
                float(length),
                cut=True,
            )
        )
        self._member_frame(length, h)
        self.paint(STEEL)


@part(category="Plates", name="Steel plate", standard="EN 10029")
class SteelPlate(Part):
    """Flat plate ``width`` (X) x ``length`` (Y), ``thickness`` along +Z.

    Anchors: ``bottom`` (z=0, normal -Z), ``top`` (z=thickness, normal +Z),
    both centred, with :class:`PlaneFace` interfaces.

    Args:
        thickness: plate thickness (standard plate gauges).
        width: size along X.
        length: size along Y.
        grade: steel grade.
    """

    def __init__(
        self,
        thickness: OneOf[PLATE_THICKNESSES] = 10,
        width: Num(min=20, max=3000, step=5) = 200,
        length: Num(min=20, max=6000, step=5) = 300,
        grade: OneOf[STEEL_GRADES] = "S355",
    ):
        if min(thickness, width, length) <= 0:
            raise ValueError("SteelPlate: dimensions must be > 0")
        self.thickness, self.width, self.length, self.grade = (
            float(thickness),
            float(width),
            float(length),
            grade,
        )
        s = Sketch(self.xy())
        self.add_operation(
            Extrusion(
                Rectangle.from_center_and_sides(s.origin, width, length),
                float(thickness),
            )
        )
        bottom = self.add_anchor(make_anchor("bottom", (0.0, 0.0, 0.0), z_down=True))
        top = self.add_anchor(make_anchor("top", (0.0, 0.0, float(thickness))))
        self.add_interface(PlaneFace(name="bottom"), bottom)
        self.add_interface(PlaneFace(name="top"), top)
        self.paint(PRIMER)

    @property
    def mass_kg(self) -> float:
        return self.thickness * self.width * self.length * 1e-9 * 7850.0


@part(
    category="Connections",
    name="Column base plate",
    configurations={
        "4 x M20, 300 x 300 x 20": dict(size=300, thickness=20, bolt="M20"),
        "4 x M16, 250 x 250 x 15": dict(size=250, thickness=15, bolt="M16"),
    },
)
class BasePlate(Part):
    """Square column base plate with four anchor-bolt holes.

    Frame: plate on ``z = -thickness .. 0``; ``column`` anchor on the top
    face (normal +Z) where a column's ``end_a`` mates; ``ground`` on the
    underside (normal -Z). Each hole top carries a :class:`ScrewHole`
    (group ``anchor_bolts``) for anchor rods / nuts from stdlib.

    Args:
        size: plate side length.
        thickness: plate thickness.
        bolt: anchor rod size (EN 1090-2 oversize hole: +3 mm M12 ... +8 mm M30).
        edge: hole centre distance from the plate edges.
        grade: steel grade.
    """

    def __init__(
        self,
        size: Num(min=120, max=1000, step=10) = 300,
        thickness: OneOf[PLATE_THICKNESSES] = 20,
        bolt: OneOf[BOLT_SIZES] = "M20",
        edge: Num(min=25, max=200, step=5) = 50,
        grade: OneOf[STEEL_GRADES] = "S355",
    ):
        b = BOLT_SIZES[bolt]
        if edge < 1.2 * b["oversize"]:
            raise ValueError(
                f"BasePlate: edge {edge} mm is below 1.2 x hole ({1.2 * b['oversize']:.0f} mm) for {bolt}"
            )
        if 2 * edge >= size:
            raise ValueError(
                f"BasePlate: edge {edge} mm leaves no room on a {size} mm plate"
            )
        self.size, self.thickness, self.bolt, self.edge, self.grade = (
            float(size),
            float(thickness),
            bolt,
            float(edge),
            grade,
        )
        t = float(thickness)
        s = Sketch(self.xy())
        self.add_operation(
            Extrusion(Rectangle.from_center_and_sides(s.origin, size, size), -t, 0.0)
        )
        c = size / 2 - edge
        self.hole_positions = [(x, y) for x in (-c, c) for y in (-c, c)]
        for x, y in self.hole_positions:
            hs = Sketch(self.xy())
            self.add_operation(
                Extrusion(
                    Circle(Point(hs, x, y), b["oversize"] / 2), -t - 1, 1.0, cut=True
                )
            )
        top = self.add_anchor(make_anchor("column", (0.0, 0.0, 0.0)))
        self.add_anchor(make_anchor("ground", (0.0, 0.0, -t), z_down=True))
        self.add_interface(PlaneFace(name="column"), top)
        for i, (x, y) in enumerate(self.hole_positions):
            hole = self.add_anchor(make_anchor(f"bolt_{i}", (x, y, 0.0)))
            self.add_interface(
                ScrewHole(size=bolt, depth=t, drilled=True), hole, group="anchor_bolts"
            )
        self.paint(PRIMER)


# Typing helper for assemblies.
BaseFixity = Literal["fixed", "pinned"]

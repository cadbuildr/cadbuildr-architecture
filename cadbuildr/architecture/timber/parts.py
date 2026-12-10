"""Timber member and panel parts (library configurables, millimetres).

Members follow the analysis *member contract* (same as
:mod:`cadbuildr.architecture.steel.parts` and the ``cadbuildr.woodworking.Beam`` axes):
the member runs along **+Z** from the origin, the section depth ("on edge")
is **+Y**, the thickness **+X**. Anchors: ``start`` (identity, grounded by
:func:`ground_member`), ``end_a`` / ``end_b`` (end faces, ``PlaneFace``),
``top`` / ``bottom`` (edge faces at the start, anchor X along the member)
and ``face_px`` / ``face_nx`` (wide faces). ``structural_member()`` gives the
section, the grade's material and the system line for
:func:`idealize_members`.

For joinery (mortise and tenon, dovetails, lap joints…) use
``cadbuildr-woodworking``; this library is about structural framing.
"""

from __future__ import annotations

from typing import ClassVar

from cadbuildr.analysis.core.section_properties import rectangular_section
from cadbuildr.analysis.interop.members import StructuralMember
from cadbuildr.foundation import Extrusion, Part, Point, Rectangle, Sketch, make_anchor
from cadbuildr.foundation.interfaces import PlaneFace
from cadbuildr.foundation.library import Num, OneOf
from cadbuildr.architecture._library import part  # ids architecture.<sub>:<Class>

from .standards import (
    GLULAM_GRADES,
    LUMBER_SIZES,
    PANEL_PRODUCTS,
    SHEET_SIZES,
    SHEET_THICKNESSES,
    SOLID_GRADES,
    timber_grade,
    timber_material,
)

TIMBER = "#c9a46b"
GLULAM = "#d8b57e"
OSB = "#b89462"

__all__ = ["DimensionalLumber", "GlulamBeam", "SheathingSheet"]


class _TimberMember(Part):
    KIND: ClassVar[str] = "member"

    def _build(self, thickness: float, depth: float, length: float, color: str) -> None:
        if min(thickness, depth, length) <= 0:
            raise ValueError(f"{type(self).__name__}: dimensions must be > 0")
        self.thickness, self.depth, self.length = (
            float(thickness),
            float(depth),
            float(length),
        )
        self._system = (0.0, 0.0)
        s = Sketch(self.xy())
        self.add_operation(
            Extrusion(
                Rectangle.from_center_and_sides(s.origin, thickness, depth), self.length
            )
        )
        t2, d2 = thickness / 2, depth / 2
        self.add_anchor(make_anchor("start", (0.0, 0.0, 0.0)))
        end_a = self.add_anchor(make_anchor("end_a", (0.0, 0.0, 0.0), z_down=True))
        end_b = self.add_anchor(make_anchor("end_b", (0.0, 0.0, self.length)))
        for name, pos, z in (
            ("top", (0.0, d2, 0.0), (0, 1, 0)),
            ("bottom", (0.0, -d2, 0.0), (0, -1, 0)),
            ("face_px", (t2, 0.0, 0.0), (1, 0, 0)),
            ("face_nx", (-t2, 0.0, 0.0), (-1, 0, 0)),
        ):
            self.add_anchor(make_anchor(name, pos, z_axis=z, x_axis=(0, 0, 1)))
        self.add_interface(PlaneFace(name="end_a"), end_a)
        self.add_interface(PlaneFace(name="end_b"), end_b)
        self.paint(color)

    def with_system_line(
        self, start_extension: float = 0.0, end_extension: float = 0.0
    ):
        """Extend the analytical line past the cut ends (e.g. a stud's line
        reaching the plate centre lines). Returns ``self``."""
        self._system = (float(start_extension), float(end_extension))
        return self

    def section_properties(self):
        return rectangular_section(self.thickness, self.depth, name=self.section_name)

    def structural_member(self) -> StructuralMember:
        s, e = self._system
        return StructuralMember(
            section=self.section_properties(),
            material=timber_material(self.grade),
            start=(0.0, 0.0, -s),
            end=(0.0, 0.0, self.length + e),
            kind=self.KIND,
        )

    @property
    def mass_kg(self) -> float:
        return (
            self.thickness
            * self.depth
            * self.length
            * 1e-9
            * timber_grade(self.grade)["density"]
        )


@part(
    category="Lumber",
    name="Dimensional lumber",
    standard="ALSC PS 20 / EN 336",
    configurations={
        "2x4 stud 8 ft": dict(size="2x4", length=2438),
        "2x10 joist 12 ft": dict(size="2x10", length=3658),
        "45x145 C24 3.6 m": dict(size="45x145mm", length=3600, grade="C24"),
    },
)
class DimensionalLumber(_TimberMember):
    """Sawn lumber by nominal size, on edge (depth along +Y), cut to length.

    Args:
        size: nominal size (``2x4``…) or metric section (``45x145mm``).
        length: cut length along the member (+Z).
        grade: strength class (EN 338) or NDS species / grade.
    """

    KIND: ClassVar[str] = "stud"

    def __init__(
        self,
        size: OneOf[LUMBER_SIZES] = "2x4",
        length: Num(min=100, max=7300, step=1) = 2438,
        grade: OneOf[SOLID_GRADES] = "SPF No.2",
    ):
        if size not in LUMBER_SIZES:
            raise KeyError(f"DimensionalLumber: unknown size '{size}'")
        d = LUMBER_SIZES[size]
        self.size, self.grade, self.section_name = size, grade, size
        self._build(d.thickness_mm, d.depth_mm, length, TIMBER)


@part(
    category="Lumber",
    name="Glulam beam",
    standard="EN 14080",
    configurations={
        "140 x 400 GL24h, 6 m": dict(width=140, depth=400, length=6000),
        "90 x 270 GL28h, 4 m": dict(width=90, depth=270, length=4000, grade="GL28h"),
    },
)
class GlulamBeam(_TimberMember):
    """Glued-laminated beam ``width`` x ``depth`` (on edge), cut to length.

    Args:
        width: beam width (across, +X); common widths 90-215 mm.
        depth: beam depth (on edge, +Y), lamellae of ~40 mm.
        length: cut length along the beam (+Z).
        grade: glulam strength class.
    """

    KIND: ClassVar[str] = "beam"

    def __init__(
        self,
        width: Num(min=60, max=300, step=5) = 140,
        depth: Num(min=100, max=2000, step=5) = 400,
        length: Num(min=500, max=30000, step=10) = 6000,
        grade: OneOf[GLULAM_GRADES] = "GL24h",
    ):
        if depth < width:
            raise ValueError(
                f"GlulamBeam: depth {depth} mm below width {width} mm — rotate it, or use a panel"
            )
        self.grade, self.section_name = grade, f"GL {width:g}x{depth:g}"
        self._build(width, depth, length, GLULAM)


@part(
    category="Panels",
    name="Sheathing sheet",
    standard="EN 300 / EN 636",
    configurations={
        "OSB 1220x2440x11": dict(sheet="1220x2440", thickness=11),
        "Plywood 1220x2440x18": dict(
            sheet="1220x2440", thickness=18, product="Plywood"
        ),
    },
)
class SheathingSheet(Part):
    """One structural sheet: ``width`` along +X, ``height`` along +Y,
    ``thickness`` along +Z, from the ``start`` corner anchor (identity).

    ``back`` (z=0, normal -Z) and ``front`` (z=thickness) carry
    :class:`PlaneFace` interfaces. Not part of the beam model (the backend
    has no shells): racking stiffness from sheathing is not analysed.

    Args:
        sheet: standard sheet size (width x height).
        thickness: sheet thickness.
        product: OSB/3 or plywood.
        trim_width: cut the sheet narrower (0 = full width).
        trim_height: cut the sheet shorter (0 = full height).
    """

    def __init__(
        self,
        sheet: OneOf[SHEET_SIZES] = "1220x2440",
        thickness: OneOf[SHEET_THICKNESSES] = 11,
        product: OneOf[PANEL_PRODUCTS] = "OSB/3",
        trim_width: Num(min=0, max=1250, step=1) = 0,
        trim_height: Num(min=0, max=3000, step=1) = 0,
    ):
        w, h = SHEET_SIZES[sheet]
        if trim_width:
            if trim_width > w:
                raise ValueError(
                    f"SheathingSheet: trim_width {trim_width} exceeds the {w:g} mm sheet"
                )
            w = float(trim_width)
        if trim_height:
            if trim_height > h:
                raise ValueError(
                    f"SheathingSheet: trim_height {trim_height} exceeds the {h:g} mm sheet"
                )
            h = float(trim_height)
        self.width, self.height, self.thickness, self.product = (
            w,
            h,
            float(thickness),
            product,
        )
        s = Sketch(self.xy())
        rect = Rectangle.from_2_points(Point(s, 0.0, 0.0), Point(s, w, h))
        self.add_operation(Extrusion(rect, float(thickness)))
        self.add_anchor(make_anchor("start", (0.0, 0.0, 0.0)))
        back = self.add_anchor(make_anchor("back", (w / 2, h / 2, 0.0), z_down=True))
        front = self.add_anchor(make_anchor("front", (w / 2, h / 2, float(thickness))))
        self.add_interface(PlaneFace(name="back"), back)
        self.add_interface(PlaneFace(name="front"), front)
        self.paint(OSB)

    @property
    def mass_kg(self) -> float:
        return (
            self.width
            * self.height
            * self.thickness
            * 1e-9
            * PANEL_PRODUCTS[self.product]["density"]
        )

"""A framed stud wall as a CAD assembly, analysed from its own DAG.

Wall in the XZ plane (length along +X, height along +Z), thickness across
Y centred on ``y = 0``. Sill plate on ``z = 0``, single top plate, studs at
``spacing`` on centre with an end stud flush at each end; optional
sheathing sheets on the -Y face. Everything is placed with anchors
(:func:`ground_member`, ``ground(..., rot_deg=)``), no transforms.

:meth:`StudWall.analysis_model` idealizes the assembly (studs' system lines
reach the plate centre lines, so :func:`connect` splits the plates at every
stud) and adds an axial load on the top plate and an out-of-plane wind
pressure on the studs. Sheathing is NOT in the beam model (no shells):
in-plane racking is not analysed, and every report says so.
"""

from __future__ import annotations

from cadbuildr.analysis import (
    CombinationTerm,
    IdealizedAssembly,
    LoadCombination,
    SupportCondition,
    add_line_load,
    add_self_weight,
    elements_of,
    ground_member,
    idealize_members,
    nodes_at,
    subdivide_beams,
)
from cadbuildr.foundation import Assembly, StringParameter
from cadbuildr.foundation.library import Num, OneOf
from cadbuildr.architecture._library import assembly  # ids architecture.<sub>:<Class>

from ..parts import DimensionalLumber, SheathingSheet
from ..standards import LUMBER_SIZES, SHEET_SIZES, SOLID_GRADES

__all__ = ["StudWall", "STUD_SPACINGS"]

STUD_SPACINGS = [300, 400, 406, 600, 610]  # mm on centre (EU / 12-16-24 in US)


def _named(part, name: str):
    part.name = StringParameter(value=name)
    return part


def stud_positions(length: float, spacing: float, thickness: float) -> list[float]:
    """Stud centre lines: flush end studs plus studs every ``spacing`` mm
    measured from the wall start (the usual layout)."""
    if spacing <= thickness:
        raise ValueError(
            f"stud spacing {spacing} mm must exceed the stud thickness {thickness} mm"
        )
    xs = [thickness / 2]
    x = spacing
    while x < length - thickness * 1.5:
        xs.append(float(x))
        x += spacing
    xs.append(length - thickness / 2)
    return xs


@assembly(
    category="Walls",
    name="Stud wall",
    configurations={
        "2x4 @ 16 in, 8 ft": dict(length=3658, height=2438, stud="2x4", spacing=406),
        "2x6 @ 24 in, 9 ft": dict(length=3658, height=2743, stud="2x6", spacing=610),
        "45x145 C24 @ 600, 2.6 m": dict(
            length=3600, height=2600, stud="45x145mm", spacing=600, grade="C24"
        ),
    },
)
class StudWall(Assembly):
    """Sill plate, top plate and studs at a regular spacing (+ sheathing).

    Args:
        length: wall length (outside of end studs).
        height: wall height, bottom of sill to top of top plate.
        stud: stud and plate lumber size.
        spacing: stud spacing on centre.
        grade: lumber grade.
        sheathing: clad the -Y face with sheets.
        sheet: sheathing sheet size.
    """

    def __init__(
        self,
        length: Num(min=600, max=12000, step=10) = 3658,
        height: Num(min=1200, max=6000, step=10) = 2438,
        stud: OneOf[LUMBER_SIZES] = "2x4",
        spacing: OneOf[STUD_SPACINGS] = 406,
        grade: OneOf[SOLID_GRADES] = "SPF No.2",
        sheathing: bool = False,
        sheet: OneOf[SHEET_SIZES] = "1220x2440",
    ):
        d = LUMBER_SIZES[stud]
        t, depth = d.thickness_mm, d.depth_mm
        if height <= 3 * t:
            raise ValueError(
                f"StudWall: height {height} mm too small for {stud} plates"
            )
        self.length, self.height, self.spacing = (
            float(length),
            float(height),
            float(spacing),
        )
        self.stud_size, self.grade, self.wall_thickness = stud, grade, depth
        across = (
            0.0,
            1.0,
            0.0,
        )  # lumber depth across the wall: plates lie flat, studs on edge

        z_sill, z_top = t / 2, height - t / 2
        self.sill = _named(
            DimensionalLumber(size=stud, length=length, grade=grade), "sill"
        )
        ground_member(
            self, self.sill, (0.0, 0.0, z_sill), (length, 0.0, z_sill), depth=across
        )
        self.top_plate = _named(
            DimensionalLumber(size=stud, length=length, grade=grade), "top_plate"
        )
        ground_member(
            self, self.top_plate, (0.0, 0.0, z_top), (length, 0.0, z_top), depth=across
        )

        self.studs = []
        stud_len = height - 2 * t
        for i, x in enumerate(stud_positions(length, spacing, t)):
            s = _named(
                DimensionalLumber(size=stud, length=stud_len, grade=grade), f"stud_{i}"
            )
            s.with_system_line(t / 2, t / 2)  # reach the plate centre lines
            ground_member(self, s, (x, 0.0, t), (x, 0.0, height - t), depth=across)
            self.studs.append(s)

        self.sheets = []
        if sheathing:
            w, h = SHEET_SIZES[sheet]
            x0 = 0.0
            k = 0
            while x0 < length - 1e-6:
                sw = min(w, length - x0)
                sh = min(h, height)
                sheet_part = _named(
                    SheathingSheet(
                        sheet=sheet,
                        trim_width=0 if sw == w else sw,
                        trim_height=0 if sh == h else sh,
                    ),
                    f"sheet_{k}",
                )
                # sheet X -> wall X, sheet Y -> up, thickness -> -Y (outside face)
                self.ground(
                    sheet_part.anchor("start"),
                    at=[x0, -depth / 2, 0.0],
                    rot_deg=[90.0, 0.0, 0.0],
                )
                self.sheets.append(sheet_part)
                x0 += sw
                k += 1

    def analysis_model(
        self,
        axial_kn_m: float = 5.0,
        wind_kpa: float = 0.8,
        segments: int = 4,
    ) -> IdealizedAssembly:
        """Beam model with load cases ``G`` (self weight), ``Q``
        (``axial_kn_m`` on the top plate, down), ``W`` (``wind_kpa`` on the
        studs' tributary width, +Y) and combinations ``ULS-Q`` (1.35 G + 1.5 Q)
        and ``ULS-W`` (1.35 G + 1.5 W + 1.05 Q).

        Supports: the sill is held in translation along its length with its
        rotations about X / Y free (studs pinned at the base); the top plate
        is held out of plane (``uy``) by the floor / roof diaphragm above. So
        each stud spans plate to plate out of plane, as in design practice.
        """
        ideal = idealize_members(self)
        m = ideal.model
        t = self.studs[0].thickness / 1000.0
        for nid in nodes_at(m, z=t / 2):
            m.supports.append(SupportCondition(node_id=nid, rx=False, ry=False))
        for nid in nodes_at(m, z=self.height / 1000.0 - t / 2):
            m.supports.append(
                SupportCondition(
                    node_id=nid, ux=False, uz=False, rx=False, ry=False, rz=False
                )
            )
        studs = {id(s) for s in self.studs}
        stud_ids = [mid for mid, src in ideal.members.items() if id(src) in studs]
        subdivide_beams(
            m, segments, [e for sid in stud_ids for e in elements_of(m, sid)]
        )
        add_self_weight(m, "G")
        add_line_load(
            m, "Q", elements_of(m, "top_plate"), (0.0, 0.0, -axial_kn_m * 1e3)
        )
        for sid in stud_ids:
            add_line_load(
                m, "W", elements_of(m, sid), (0.0, wind_kpa * self.spacing, 0.0)
            )  # kPa x mm = N/m
        m.add_load_combination(
            LoadCombination(
                "ULS-Q", [CombinationTerm("G", 1.35), CombinationTerm("Q", 1.5)]
            )
        )
        m.add_load_combination(
            LoadCombination(
                "ULS-W",
                [
                    CombinationTerm("G", 1.35),
                    CombinationTerm("W", 1.5),
                    CombinationTerm("Q", 1.05),
                ],
            )
        )
        # ASCE 7 §2.4.1 ASD combinations, for NDS (allowable-stress) grades.
        m.add_load_combination(
            LoadCombination(
                "ASD-Q", [CombinationTerm("G", 1.0), CombinationTerm("Q", 1.0)]
            )
        )
        m.add_load_combination(
            LoadCombination(
                "ASD-W",
                [
                    CombinationTerm("G", 1.0),
                    CombinationTerm("Q", 0.75),
                    CombinationTerm("W", 0.75 * 0.6),
                ],
            )
        )
        return ideal

    def report(self, **loads: float) -> "StudWallReport":
        """Solve the combinations matching the grade (EN: ``ULS-Q`` / ``ULS-W``;
        NDS: ``ASD-Q`` / ``ASD-W``), check equilibrium, and run
        :func:`stud_check` on every stud with its worst axial force and
        strong-axis moment (exact N / M diagrams along the stud)."""
        from cadbuildr.analysis import (
            check_equilibrium,
            extremes,
            member_diagram,
            solve_static,
        )

        from ..checks import stud_check

        ideal = self.analysis_model(**loads)
        m = ideal.model
        studs = {id(s): s for s in self.studs}
        worst: dict = {}
        from ..standards import timber_grade

        nds = timber_grade(self.grade)["standard"].startswith("NDS")
        for combo in ("ASD-Q", "ASD-W") if nds else ("ULS-Q", "ULS-W"):
            r = solve_static(m, combo)
            check_equilibrium(m, r)
            for mid, src in ideal.members.items():
                if id(src) not in studs:
                    continue
                ext = extremes(member_diagram(m, r, mid, 5))
                c = stud_check(
                    src,
                    ext["n"],
                    ext["my"],
                    effective_length=self.height - 2 * src.thickness,
                )
                if mid not in worst or c.utilization > worst[mid][1].utilization:
                    worst[mid] = (combo, c)
        return StudWallReport(self, worst)


class StudWallReport:
    """Worst stud check per stud (``checks[member] = (combination, StudCheck)``)."""

    def __init__(self, wall: StudWall, checks: dict):
        self.wall = wall
        self.checks = checks

    @property
    def ok(self) -> bool:
        return all(c.ok for _, c in self.checks.values())

    @property
    def governing(self):
        return max(self.checks.items(), key=lambda kv: kv[1][1].utilization)

    def to_text(self) -> str:
        w = self.wall
        mid, (combo, c) = self.governing
        lines = [
            f"Stud wall {w.length:g} x {w.height:g} mm, {w.stud_size} @ {w.spacing:g} mm, {w.grade}",
            f"{'stud':<10} {'combo':<6} {'N kN':>7} {'M kNm':>7} {'util':>6}",
        ]
        for k, (cb, ck) in self.checks.items():
            lines.append(
                f"{k:<10} {cb:<6} {ck.axial / 1e3:7.2f} {ck.moment / 1e3:7.3f} {ck.utilization:6.2f}"
                + ("" if ck.ok else "  FAIL")
            )
        lines += [
            "",
            f"Governing: {mid} ({combo})",
            c.to_text(),
            f"Overall: {'OK' if self.ok else 'NOT OK'}",
        ]
        return "\n".join(lines)

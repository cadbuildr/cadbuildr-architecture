"""A single-bay steel portal frame: CAD assembly + analysis + screening report.

Geometry and analysis share one source of truth: the parts are placed with
anchors (no transforms), and :meth:`PortalFrame.analysis_model` idealizes
THE SAME assembly from the DAG (:func:`idealize_members`), so changing an
input changes both.

Frame plane XZ, columns at ``x = 0`` and ``x = span`` (centre lines), rafter
centre line at ``z = height``. The rafter frames between the column flanges;
its system line reaches the column centre lines; the columns run to the top
of the rafter with their system line stopping at its centre line.
"""

from __future__ import annotations

from typing import ClassVar, Literal

from cadbuildr.analysis import (
    CombinationTerm,
    IdealizedAssembly,
    LoadCase,
    LoadCombination,
    NodalLoad,
    SupportCondition,
    add_line_load,
    add_self_weight,
    check_equilibrium,
    elements_of,
    ground_member,
    idealize_members,
    nodes_at,
    solve_static,
    subdivide_beams,
)
from cadbuildr.foundation import Assembly, StringParameter
from cadbuildr.foundation.library import Num, OneOf
from cadbuildr.architecture._library import assembly  # ids architecture.<sub>:<Class>

from ..checks import CheckReport, elastic_section_check
from ..parts import BasePlate, RolledBeam
from ..standards import I_SECTIONS, STEEL_GRADES, steel_grade, steel_section

__all__ = ["PitchedPortalFrame", "PortalFrame"]

# EN 1990 eq. 6.10 style combinations for G (permanent), Q (imposed), W (wind).
ULS_COMBINATIONS = {
    "ULS-1": [("G", 1.35), ("Q", 1.5)],
    "ULS-2": [("G", 1.35), ("W", 1.5)],
    "ULS-3": [("G", 1.0), ("W", 1.5)],
}
SLS_COMBINATIONS = {"SLS-GQ": [("G", 1.0), ("Q", 1.0)], "SLS-W": [("W", 1.0)]}


def _named(part, name: str):
    part.name = StringParameter(value=name)
    return part


class _FrameAnalysis:
    """Analysis + screening report shared by the portal frames.

    Needs ``span``, ``height`` (eave, rafter centre line at the columns),
    ``base``, ``grade``, ``column_section``, ``rafter_section`` and
    ``rafter_members`` (member ids that carry the roof loads)."""

    TITLE: ClassVar[str] = "Portal frame"

    # ------------------------------------------------------------------ #
    # Analysis
    # ------------------------------------------------------------------ #
    def analysis_model(
        self,
        dead_kn_m: float = 2.0,
        imposed_kn_m: float = 5.0,
        wind_kn: float = 10.0,
        segments: int = 8,
    ) -> IdealizedAssembly:
        """Beam model with supports, load cases ``G`` (self weight +
        ``dead_kn_m`` on the rafters), ``Q`` (``imposed_kn_m`` on the rafters,
        per metre of rafter — conservative on a pitched roof),
        ``W`` (``wind_kn`` at the windward eave, +X) and EN 1990-style
        combinations ``ULS-1..3`` / ``SLS-GQ`` / ``SLS-W``."""
        ideal = idealize_members(self)
        m = ideal.model
        for nid in nodes_at(m, z=0.0):
            m.supports.append(
                SupportCondition.fixed(nid)
                if self.base == "fixed"
                else SupportCondition.pinned(
                    nid, free="y"
                )  # out-of-plane assumed restrained
            )
        for rid in self.rafter_members:
            subdivide_beams(m, segments, elements_of(m, rid))
        rafter = [e for rid in self.rafter_members for e in elements_of(m, rid)]
        add_self_weight(m, "G")
        add_line_load(m, "G", rafter, (0.0, 0.0, -dead_kn_m * 1e3))
        add_line_load(m, "Q", rafter, (0.0, 0.0, -imposed_kn_m * 1e3))
        eave_z = self.height / 1000.0
        eave = min(nodes_at(m, z=eave_z), key=lambda nid: m.nodes[nid].x)
        m.add_load_case(LoadCase("W", [NodalLoad(node_id=eave, fx=wind_kn * 1e3)]))
        for name, terms in {**ULS_COMBINATIONS, **SLS_COMBINATIONS}.items():
            m.add_load_combination(
                LoadCombination(name, [CombinationTerm(c, f) for c, f in terms])
            )
        return ideal

    def report(self, **loads: float) -> CheckReport:
        """Solve every combination, check equilibrium, and report the worst
        elastic utilization per member plus rafter deflection (span / 250)
        and eave sway (height / 300)."""
        ideal = self.analysis_model(**loads)
        m = ideal.model
        fy = steel_grade(self.grade)["fy"]
        rep = CheckReport(
            title=f"{self.TITLE} {self.span:g} x {self.height:g} mm — {self.column_section} / {self.rafter_section} {self.grade}",
            lines=[
                f"Bases: {self.base}. Loads: {loads or 'defaults'}.",
                *(
                    f"{n}: {m.load_combinations[n].describe()}"
                    for n in ULS_COMBINATIONS
                ),
            ],
        )
        worst: dict[str, object] = {}
        for combo in ULS_COMBINATIONS:
            r = solve_static(m, combo)
            check_equilibrium(m, r)
            for member, source in ideal.members.items():
                c = elastic_section_check(
                    member,
                    steel_section(source.section),
                    self.grade,
                    fy,
                    [r.element_forces_by_id[e] for e in elements_of(m, member)],
                )
                if member not in worst or c.utilization > worst[member].utilization:  # type: ignore[attr-defined]
                    worst[member] = c
        rep.checks = list(worst.values())  # type: ignore[assignment]
        gq = solve_static(m, "SLS-GQ")
        rafter_elems = [e for rid in self.rafter_members for e in elements_of(m, rid)]
        rafter_nodes = {
            n
            for b in m.beam_elements
            if b.id in set(rafter_elems)
            for n in (b.start_node_id, b.end_node_id)
        }
        sag = max(-gq.displacements_by_node[n][2] for n in rafter_nodes) * 1e3
        w = solve_static(m, "SLS-W")
        sway = max(abs(d[0]) for d in w.displacements_by_node.values()) * 1e3
        rep.serviceability = [
            ("Rafter deflection (G+Q)", sag, self.span / 250.0),
            ("Eave sway (W)", sway, self.height / 300.0),
        ]
        return rep


@assembly(
    category="Frames",
    name="Portal frame",
    configurations={
        "6 m x 4 m, HEA 200 / IPE 300": dict(
            span=6000, height=4000, column="HEA 200", rafter="IPE 300"
        ),
        "20 ft x 12 ft, W10x33 / W12x26": dict(
            span=6096, height=3658, column="W10x33", rafter="W12x26", grade="A992"
        ),
    },
)
class PortalFrame(_FrameAnalysis, Assembly):
    """Single-bay rigid portal: two columns, one rafter, two base plates.

    Args:
        span: column centre-line distance.
        height: base to rafter centre line.
        column: column section (strong axis in the frame plane).
        rafter: rafter section.
        grade: steel grade of all members.
        base: ``fixed`` (moment) or ``pinned`` column bases (analysis supports).
        base_plates: add base plates under the columns.
    """

    def __init__(
        self,
        span: Num(min=2000, max=40000, step=100) = 6000,
        height: Num(min=2000, max=15000, step=100) = 4000,
        column: OneOf[I_SECTIONS] = "HEA 200",
        rafter: OneOf[I_SECTIONS] = "IPE 300",
        grade: OneOf[STEEL_GRADES] = "S355",
        base: Literal["fixed", "pinned"] = "fixed",
        base_plates: bool = True,
    ):
        hc = I_SECTIONS[column]["h"]
        hb = I_SECTIONS[rafter]["h"]
        if span <= hc:
            raise ValueError(
                f"PortalFrame: span {span} mm must exceed the column depth {hc} mm"
            )
        self.span, self.height, self.base = float(span), float(height), base
        self.column_section, self.rafter_section, self.grade = column, rafter, grade

        self.columns = []
        for name, x in (("col_left", 0.0), ("col_right", float(span))):
            col = _named(
                RolledBeam(section=column, length=height + hb / 2, grade=grade), name
            )
            col.with_system_line(0.0, -hb / 2)
            ground_member(
                self, col, (x, 0.0, 0.0), (x, 0.0, height), depth=(1.0, 0.0, 0.0)
            )
            self.columns.append(col)
            if base_plates:
                plate = _named(
                    BasePlate(size=max(250, round(hc / 10) * 10 + 100)),
                    f"base_{name[4:]}",
                )
                self.connect(plate.interface("column"), col.interface("end_a"))

        clear = span - hc
        raf = _named(RolledBeam(section=rafter, length=clear, grade=grade), "rafter")
        raf.with_system_line(hc / 2, hc / 2)
        ground_member(self, raf, (hc / 2, 0.0, height), (span - hc / 2, 0.0, height))
        self.rafter = raf
        self.rafter_members = ["rafter"]


@assembly(
    category="Frames",
    name="Pitched portal frame",
    configurations={
        "12 m, 10 deg, HEA 240 / IPE 300": dict(span=12000, height=5000, pitch=10),
        "40 ft, 4:12, W14x30 / W12x26": dict(
            span=12192,
            height=4877,
            pitch=18.43,
            column="W14x30",
            rafter="W12x26",
            grade="A992",
        ),
    },
)
class PitchedPortalFrame(_FrameAnalysis, Assembly):
    """Single-bay duo-pitch portal: two columns, two rafters meeting at the
    apex, base plates. The rafters frame against the column flanges; their
    system lines reach the column centre lines at eave height.

    Args:
        span: column centre-line distance.
        height: base to the rafter centre line at the columns (eave).
        pitch: roof pitch in degrees.
        column: column section.
        rafter: rafter section.
        grade: steel grade.
        base: fixed or pinned column bases.
        base_plates: add base plates.
    """

    TITLE: ClassVar[str] = "Pitched portal frame"

    def __init__(
        self,
        span: Num(min=4000, max=40000, step=100) = 12000,
        height: Num(min=2500, max=15000, step=100) = 5000,
        pitch: Num(min=3, max=45, step=0.5, unit="deg") = 10,
        column: OneOf[I_SECTIONS] = "HEA 240",
        rafter: OneOf[I_SECTIONS] = "IPE 300",
        grade: OneOf[STEEL_GRADES] = "S355",
        base: Literal["fixed", "pinned"] = "fixed",
        base_plates: bool = True,
    ):
        import math

        hc = I_SECTIONS[column]["h"]
        hb = I_SECTIONS[rafter]["h"]
        if span <= 2 * hc:
            raise ValueError(
                f"PitchedPortalFrame: span {span} mm too small for {column} columns"
            )
        t = math.radians(pitch)
        self.span, self.height, self.base, self.pitch = (
            float(span),
            float(height),
            base,
            float(pitch),
        )
        self.column_section, self.rafter_section, self.grade = column, rafter, grade
        self.rise = span / 2 * math.tan(t)

        self.columns = []
        for name, x in (("col_left", 0.0), ("col_right", float(span))):
            col = _named(
                RolledBeam(section=column, length=height + hb / 2, grade=grade), name
            )
            col.with_system_line(0.0, -hb / 2)
            ground_member(
                self, col, (x, 0.0, 0.0), (x, 0.0, height), depth=(1.0, 0.0, 0.0)
            )
            self.columns.append(col)
            if base_plates:
                plate = _named(
                    BasePlate(size=max(250, round(hc / 10) * 10 + 100)),
                    f"base_{name[4:]}",
                )
                self.connect(plate.interface("column"), col.interface("end_a"))

        apex = (span / 2, 0.0, height + self.rise)
        ext = (
            hc / 2 / math.cos(t)
        )  # system line from the flange face back to the column centre line
        cut = math.hypot(span / 2, self.rise) - ext
        self.rafters = []
        for name, sign, x0 in (
            ("rafter_left", 1.0, 0.0),
            ("rafter_right", -1.0, float(span)),
        ):
            start = (x0 + sign * hc / 2, 0.0, height + hc / 2 * math.tan(t))
            raf = _named(RolledBeam(section=rafter, length=cut, grade=grade), name)
            raf.with_system_line(ext, 0.0)
            ground_member(self, raf, start, apex)
            self.rafters.append(raf)
        self.rafter_members = ["rafter_left", "rafter_right"]

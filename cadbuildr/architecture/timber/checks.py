"""Screening checks for timber members — reports, not code compliance.

:func:`span_check` sizes a simply supported joist / rafter / beam under a
uniform area load: bending stress against the grade's design ``fb`` (see
:mod:`cadbuildr.architecture.timber.standards.grades` for how ``fb`` is derived) and
deflection against ``span / limit``. The closed-form deflection is
cross-checked with an analysis beam model of the same member (a
non-self-referential check: two independent computations must agree).

Not checked: shear, bearing, lateral-torsional stability, vibration,
notches, connections, duration-of-load / size / repetitive-member factors.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from cadbuildr.analysis import (
    AnalysisError,
    AnalysisModel,
    BeamElement,
    Node,
    SupportCondition,
    add_line_load,
    check_equilibrium,
    solve_static,
    subdivide_beams,
)

from .standards import KDEF, member_design_values, timber_grade, timber_material

SCOPE_NOTE = (
    "Screening only: bending, shear and deflection of a simply supported member under uniform load; "
    "no bearing, lateral stability, vibration or connection checks; adjustment factors as stated per grade."
)
STUD_SCOPE_NOTE = (
    "Screening only: compression parallel to grain with column buckling about the stud depth "
    "(sheathing assumed to brace the weak axis) combined with bending; no bearing on plates, "
    "no connection or racking checks; adjustment factors as stated per grade."
)


@dataclass
class SpanCheck:
    member: str
    grade: str
    span_mm: float
    spacing_mm: float
    combination: str
    w_design: float  # N/m
    moment: float  # N·m
    stress: float  # MPa
    fb: float  # MPa
    deflection_live: float  # mm
    deflection_total: float  # mm
    limit_live: float  # mm
    limit_total: float  # mm
    fe_deflection_live: float  # mm (analysis cross-check)
    notes: list[str] = field(default_factory=list)
    shear_stress: float = 0.0  # MPa
    fv: float = float("inf")  # MPa

    @property
    def bending_utilization(self) -> float:
        return self.stress / self.fb

    @property
    def shear_utilization(self) -> float:
        return self.shear_stress / self.fv

    @property
    def ok(self) -> bool:
        return (
            self.bending_utilization <= 1.0
            and self.shear_utilization <= 1.0
            and self.deflection_live <= self.limit_live
            and self.deflection_total <= self.limit_total
        )

    def to_text(self) -> str:
        def flag(ok: bool) -> str:
            return "" if ok else "  FAIL"

        lines = [
            f"Span check — {self.member} {self.grade}, span {self.span_mm:.0f} mm @ {self.spacing_mm:.0f} mm",
            f"Design load ({self.combination}): {self.w_design / 1e3:.2f} kN/m -> M = {self.moment / 1e3:.2f} kNm",
            f"Bending: {self.stress:.2f} / {self.fb:.2f} MPa = {self.bending_utilization:.2f}"
            + flag(self.bending_utilization <= 1.0),
            f"Shear: {self.shear_stress:.2f} / {self.fv:.2f} MPa = {self.shear_utilization:.2f}"
            + flag(self.shear_utilization <= 1.0),
            f"Deflection (live): {self.deflection_live:.1f} mm, limit {self.limit_live:.1f} mm"
            + flag(self.deflection_live <= self.limit_live)
            + f"  [FE cross-check {self.fe_deflection_live:.1f} mm]",
            f"Deflection (total): {self.deflection_total:.1f} mm, limit {self.limit_total:.1f} mm"
            + flag(self.deflection_total <= self.limit_total),
            *self.notes,
            SCOPE_NOTE,
            f"Overall: {'OK' if self.ok else 'NOT OK'}",
        ]
        return "\n".join(lines)


def _design_values(member: Any) -> dict:
    """Grade values for this member's section (NDS size factor / Table 4D)."""
    return member_design_values(
        member.grade, getattr(member, "thickness", None), getattr(member, "depth", None)
    )


def _fe_midspan(member: Any, span_m: float, w_n_m: float, segments: int = 2) -> float:
    # Element loads are exact; 2 segments only provide a midspan node.
    m = AnalysisModel()
    mat = timber_material(member.grade)
    m.add_material(mat)
    sec = member.section_properties().to_section_model("s")
    m.add_section(sec)
    m.add_node(Node("a", 0.0, 0.0, 0.0))
    m.add_node(Node("b", span_m, 0.0, 0.0))
    m.beam_elements.append(
        BeamElement("j", "a", "b", mat.name, "s", orientation=(0.0, 0.0, 1.0))
    )
    subdivide_beams(m, segments)
    m.supports += [
        SupportCondition.pinned("a", free="y"),
        SupportCondition(node_id="b", ux=False, ry=False),
    ]
    add_line_load(m, "L", [b.id for b in m.beam_elements], (0.0, 0.0, -w_n_m))
    r = solve_static(m, "L")
    check_equilibrium(m, r)
    mid = f"j__n{segments // 2}"
    return -r.displacements_by_node[mid][2] * 1e3


def span_check(
    member: Any,
    *,
    span: Optional[float] = None,
    spacing: float = 406.0,
    dead_kpa: float = 0.5,
    live_kpa: float = 1.9,
    live_limit: float = 360.0,
    total_limit: float = 240.0,
    service_class: int = 1,
    psi2: float = 0.3,
) -> SpanCheck:
    """Check a :class:`DimensionalLumber` / :class:`GlulamBeam` (or any part
    with ``section_properties()`` and ``grade``) as a simply supported member.

    ``span`` (mm) defaults to the member's length; ``spacing`` (mm) is the
    tributary width; loads are kPa (kN/m²). Combination: ``D + L`` (ASD) for
    NDS grades, ``1.35 G + 1.5 Q`` (EN 1990) for EN grades.

    Total deflection: EN grades use the final value with creep (EN 1995-1-1
    2.2.3), ``u_G(1 + kdef) + u_Q(1 + ψ2·kdef)``, ``kdef`` by
    ``service_class`` (0.6 / 0.8 / 2.0) and ``psi2`` (0.3, category A);
    NDS grades the instantaneous ``D + L`` deflection.
    """
    if service_class not in KDEF:
        raise ValueError(f"span_check: service_class must be one of {sorted(KDEF)}")
    grade = _design_values(member)
    sec = member.section_properties()
    span_mm = float(span if span is not None else member.length)
    if span_mm <= 0 or spacing <= 0:
        raise ValueError("span_check: span and spacing must be > 0")
    trib = spacing / 1000.0
    self_w = sec.area * 1e-6 * grade["density"] * 9.81  # N/m
    g = dead_kpa * 1e3 * trib + self_w
    q = live_kpa * 1e3 * trib
    if grade["standard"].startswith("NDS"):
        combo, w = "D + L (ASD)", g + q
    else:
        combo, w = "1.35 G + 1.5 Q", 1.35 * g + 1.5 * q
    L = span_mm / 1000.0
    moment = w * L * L / 8.0
    stress = moment * 1e3 / sec.wy  # N·mm / mm³ = MPa
    # Rectangular section: τ = 1.5 V / (kcr · b · h) (EC5 6.1.7; kcr = 1 for NDS 3.4)
    shear_stress = 1.5 * (w * L / 2.0) / (grade["kcr"] * sec.area)
    ei = grade["E"] * 1e6 * sec.iy * 1e-12  # N·m²

    def delta(w_line: float) -> float:
        return 5.0 * w_line * L**4 / (384.0 * ei) * 1e3  # mm

    d_live = delta(q)
    if grade["standard"].startswith("NDS"):
        d_total = delta(g + q)
    else:
        kdef = KDEF[service_class]
        d_total = delta(g) * (1 + kdef) + d_live * (1 + psi2 * kdef)
    fe_live = _fe_midspan(member, L, q)
    if abs(fe_live - d_live) > 0.01 * max(d_live, 1e-9):
        raise AnalysisError(
            f"span_check: FE deflection {fe_live:.3f} mm disagrees with closed form {d_live:.3f} mm"
        )
    return SpanCheck(
        member=getattr(member, "section_name", type(member).__name__),
        grade=member.grade,
        span_mm=span_mm,
        spacing_mm=float(spacing),
        combination=combo,
        w_design=w,
        moment=moment,
        stress=stress,
        fb=grade["fb"],
        deflection_live=d_live,
        deflection_total=d_total,
        limit_live=span_mm / live_limit,
        limit_total=span_mm / total_limit,
        fe_deflection_live=fe_live,
        shear_stress=shear_stress,
        fv=grade["fv"],
        notes=[
            f"fb basis: {grade['basis']} ({grade['standard']}).",
            f"Self weight {self_w:.0f} N/m included in G.",
        ],
    )


@dataclass
class StudCheck:
    member: str
    grade: str
    axial: float  # N (compression positive)
    moment: float  # N·m about the strong axis
    length_mm: float
    slenderness: float  # le / i
    compression_stress: float  # MPa
    bending_stress: float  # MPa
    buckling_factor: float  # kc (EC5) / CP (NDS)
    utilization: float
    method: str

    @property
    def ok(self) -> bool:
        return self.utilization <= 1.0

    def to_text(self) -> str:
        return "\n".join(
            [
                f"Stud check — {self.member} {self.grade}, le = {self.length_mm:.0f} mm, "
                f"lambda = {self.slenderness:.0f} ({self.method})",
                f"N = {self.axial / 1e3:.2f} kN -> sigma_c = {self.compression_stress:.2f} MPa, "
                f"M = {self.moment / 1e3:.3f} kNm -> sigma_m = {self.bending_stress:.2f} MPa",
                f"Buckling factor {self.buckling_factor:.3f}; utilization {self.utilization:.2f}"
                + ("" if self.ok else "  FAIL"),
                STUD_SCOPE_NOTE,
            ]
        )


def stud_check(
    member: Any,
    axial: float,
    moment: float,
    *,
    effective_length: Optional[float] = None,
) -> StudCheck:
    """Combined compression + strong-axis bending of a stud / post.

    ``axial`` N (compression positive), ``moment`` N·m, ``effective_length``
    mm (defaults to the member length, pinned-pinned). EN grades: EC5
    6.3.2 (``kc`` from ``λrel``) with ``σc/(kc·fc,d) + σm/fm,d <= 1``. NDS
    grades: column stability factor ``CP`` (3.7.1, c = 0.8) and the 3.9.2
    interaction ``(fc/Fc')² + fb/(Fb·(1 - fc/FcE)) <= 1``.
    """
    import math

    grade = _design_values(member)
    sec = member.section_properties()
    le = float(effective_length if effective_length is not None else member.length)
    if le <= 0:
        raise ValueError("stud_check: effective length must be > 0")
    n = max(float(axial), 0.0)
    sigma_c = n / sec.area
    sigma_m = abs(moment) * 1e3 / sec.wy
    i = math.sqrt(sec.iy / sec.area)
    slender = le / i
    if grade["standard"].startswith("NDS"):
        fce = 0.822 * grade["E05"] / (le / sec.depth) ** 2
        alpha = fce / grade["fc"]
        c = 0.8
        cp = (1 + alpha) / (2 * c) - math.sqrt(((1 + alpha) / (2 * c)) ** 2 - alpha / c)
        fc_adj = cp * grade["fc"]
        if sigma_c >= fce:
            util = float("inf")
        else:
            util = (sigma_c / fc_adj) ** 2 + sigma_m / (
                grade["fb"] * (1 - sigma_c / fce)
            )
        factor, method = cp, "NDS 3.7.1 / 3.9.2"
    else:
        lam_rel = slender / math.pi * math.sqrt(grade["fc_k"] / grade["E05"])
        if lam_rel <= 0.3:
            kc = 1.0
        else:
            k = 0.5 * (1 + grade["beta_c"] * (lam_rel - 0.3) + lam_rel**2)
            kc = 1.0 / (k + math.sqrt(k * k - lam_rel**2))
        util = sigma_c / (kc * grade["fc"]) + sigma_m / grade["fb"]
        factor, method = kc, "EC5 6.3.2"
    return StudCheck(
        member=getattr(member, "section_name", type(member).__name__),
        grade=member.grade,
        axial=n,
        moment=abs(moment),
        length_mm=le,
        slenderness=slender,
        compression_stress=sigma_c,
        bending_stress=sigma_m,
        buckling_factor=factor,
        utilization=util,
        method=method,
    )

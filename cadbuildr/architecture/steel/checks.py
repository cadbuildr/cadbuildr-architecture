"""Screening checks on solved steel models — reports, not code compliance.

:func:`elastic_section_check` is the EN 1993-1-1 §6.2.1(7) linear elastic
interaction at a cross-section, ``N/(A·fy) + My/(Wy·fy) + Mz/(Wz·fy) <= 1``
with ``γM0 = 1.0``. It ignores buckling (flexural, lateral-torsional,
local), shear interaction and connection design: every report says so.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from cadbuildr.analysis.core.section_properties import SectionProperties

SCOPE_NOTE = (
    "Screening only: elastic cross-section resistance (EN 1993-1-1 6.2.1(7), gamma_M0 = 1.0); "
    "no member buckling, lateral-torsional buckling, shear interaction or connection checks."
)


@dataclass(frozen=True)
class SectionCheck:
    member: str
    section: str
    grade: str
    n: float  # N, max |axial|
    my: float  # N·m, max |strong-axis moment|
    mz: float  # N·m, max |weak-axis moment|
    utilization: float

    @property
    def ok(self) -> bool:
        return self.utilization <= 1.0


def elastic_section_check(
    member: str,
    section: SectionProperties,
    grade: str,
    fy_mpa: float,
    forces: Iterable[tuple[float, ...]],
) -> SectionCheck:
    """Worst elastic utilization over the 12-component local end forces of
    the elements that make up one member (``StaticResult.element_forces_by_id``)."""
    n = my = mz = 0.0
    for f in forces:
        n = max(n, abs(f[0]), abs(f[6]))
        my = max(my, abs(f[4]), abs(f[10]))
        mz = max(mz, abs(f[5]), abs(f[11]))
    fy = fy_mpa  # N/mm²
    util = (n / section.area + my * 1e3 / section.wy + mz * 1e3 / section.wz) / fy
    return SectionCheck(member, section.name, grade, n, my, mz, util)


@dataclass
class CheckReport:
    title: str
    lines: list[str] = field(default_factory=list)
    checks: list[SectionCheck] = field(default_factory=list)
    serviceability: list[tuple[str, float, float]] = field(
        default_factory=list
    )  # (what, value, limit) mm

    @property
    def ok(self) -> bool:
        return all(c.ok for c in self.checks) and all(
            v <= lim for _, v, lim in self.serviceability
        )

    def to_text(self) -> str:
        out = [self.title, "=" * len(self.title), *self.lines, ""]
        if self.checks:
            out.append(
                f"{'member':<12} {'section':<14} {'N kN':>8} {'My kNm':>8} {'Mz kNm':>8} {'util':>6}"
            )
            for c in self.checks:
                out.append(
                    f"{c.member:<12} {c.section:<14} {c.n / 1e3:8.1f} {c.my / 1e3:8.1f} {c.mz / 1e3:8.1f} "
                    f"{c.utilization:6.2f}{'' if c.ok else '  FAIL'}"
                )
        for what, value, limit in self.serviceability:
            flag = "" if value <= limit else "  FAIL"
            out.append(f"{what}: {value:.1f} mm (limit {limit:.1f} mm){flag}")
        out += ["", SCOPE_NOTE, f"Overall: {'OK' if self.ok else 'NOT OK'}"]
        return "\n".join(out)

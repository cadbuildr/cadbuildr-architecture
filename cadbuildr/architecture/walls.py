"""Wall layer stacks with module snapping, and the joist /
rafter span tables a ``framing="wood"`` building is sized from.

A wall is a layer stack, not one thickness: ``WALL_STACKS["uk_cavity"]``
is 102.5 brick + 100 cavity + 100 block (302.5 mm) on the 225 mm brick
module. ``Building(wall_stack=...)`` takes its exterior wall thickness from
the stack, rounds the footprint up to the module (reported by ``check()``)
and draws the layers in the plan.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from .codes import INCH, CodeError, Finding, UnknownCodeValue, resolve_code
from .elements import ArchitectureError

BRICK = "#a5553a"
BLOCK = "#b9b6ae"
CAVITY = "#e8e4da"
TIMBER_STUD = "#c49a6c"
CMU = "#a9a59c"


@dataclass(frozen=True)
class Layer:
    name: str
    thickness: float  # mm
    color: str


@dataclass(frozen=True)
class WallStack:
    """Layers from the outside in, the plan module the wall lengths snap
    to (``None`` = no sourced module) and the source keys."""

    name: str
    layers: Tuple[Layer, ...]
    module: Optional[float]
    module_what: str
    source: str

    @property
    def thickness(self) -> float:
        return sum(l.thickness for l in self.layers)

    @property
    def color(self) -> str:
        return self.layers[0].color

    def snap(self, length: float) -> float:
        """``length`` rounded up to a whole number of modules."""
        if self.module is None:
            raise UnknownCodeValue(
                f"{self.name}: no sourced module to snap to ({self.module_what})"
            )
        return math.ceil(float(length) / self.module - 1e-9) * self.module


WALL_STACKS: Dict[str, WallStack] = {
    # UK cavity: 102.5 brick + 100 cavity + 100 block = 302.5 before
    # finishes [S90][S91]; brick 215 + 10 joint = 225 module [S87][S88]
    "uk_cavity": WallStack(
        "uk_cavity",
        (
            Layer("brick", 102.5, BRICK),
            Layer("cavity", 100.0, CAVITY),
            Layer("block", 100.0, BLOCK),
        ),
        225.0,
        "brick + joint",
        "[S87][S88][S90][S91]",
    ),
    # German masonry: one NF brick length (240) thick, DIN 4172 12.5 cm
    # module [S89]
    "de_masonry_240": WallStack(
        "de_masonry_240",
        (Layer("NF brick", 240.0, BRICK),),
        125.0,
        "DIN 4172 12.5 cm",
        "[S89]",
    ),
    # US CMU: 8 in nominal = 7-5/8 in actual, 8 in module [S93][S94]
    "us_cmu_8": WallStack(
        "us_cmu_8",
        (Layer("CMU", 7.625 * INCH, CMU),),
        8 * INCH,
        "8 in CMU module",
        "ASTM C90 (secondary) [S93][S94]",
    ),
    # UK timber frame: 38 x 89 C16 studs at <= 600 centres [S82][S83]
    "uk_timber_frame": WallStack(
        "uk_timber_frame",
        (Layer("38x89 C16 stud", 89.0, TIMBER_STUD),),
        600.0,
        "stud centres <= 600",
        "NHBC 6.2.4 [S82][S83]",
    ),
    # German Holzrahmenbau: 6 x 12 cm studs on the 62.5 cm grid [S85]
    "de_holzrahmen": WallStack(
        "de_holzrahmen",
        (Layer("6x12 stud", 120.0, TIMBER_STUD),),
        625.0,
        "62.5 cm grid",
        "[S85]",
    ),
    # US stud walls: 2x4 / 2x6 dressed 3-1/2 / 5-1/2 in [S80][S81]; the
    # IRC 16 / 24 in o.c. spacing is not verified (no module)
    "us_stud_2x4": WallStack(
        "us_stud_2x4",
        (Layer("2x4 stud", 3.5 * INCH, TIMBER_STUD),),
        None,
        "IRC R602.3(5) spacing not verified",
        "PS 20 [S80][S81]",
    ),
    "us_stud_2x6": WallStack(
        "us_stud_2x6",
        (Layer("2x6 stud", 5.5 * INCH, TIMBER_STUD),),
        None,
        "IRC R602.3(5) spacing not verified",
        "PS 20 [S80][S81]",
    ),
}
WALL_STACK_NAMES = tuple(WALL_STACKS)


def wall_stack(name) -> WallStack:
    if isinstance(name, WallStack):
        return name
    if name not in WALL_STACKS:
        raise ArchitectureError(
            f"wall_stack must be one of {WALL_STACK_NAMES} (or a WallStack), got {name!r}"
        )
    return WALL_STACKS[name]


# --------------------------------------------------------------------------- #
# Span tables
# --------------------------------------------------------------------------- #

FT = 12 * INCH


def _ft(ft: int, inch: int = 0) -> float:
    return ft * FT + inch * INCH


@dataclass(frozen=True)
class SpanTable:
    """Allowable spans (mm) by member size at one spacing and load case."""

    what: str
    spacing: float  # mm
    spans: Tuple[Tuple[str, float], ...]  # (size, allowable span), smallest first
    grade: str
    loads: str
    source: str


# IRC R502.3.1(2) floor joists, DF-L No.2, 40 psf live, 10 psf dead, L/360,
# 16 in o.c. (Sacramento sheet, 2022 CRC) [S123]
IRC_FLOOR_JOISTS = SpanTable(
    "floor joist", 16 * INCH,
    (("2x6", _ft(9, 9)), ("2x8", _ft(12, 9)), ("2x10", _ft(15, 7)), ("2x12", _ft(18, 1))),
    "DF-L No.2", "40 psf live / 10 psf dead, L/360", "IRC R502.3.1(2) [S123]",
)  # fmt: skip
# IRC R802.4.1(2) rafters, DF-L No.2, 20 psf live, 10 psf dead, L/240, 16 in [S123]
IRC_RAFTERS = SpanTable(
    "rafter", 16 * INCH,
    (("2x6", _ft(14, 1)), ("2x8", _ft(18, 5)), ("2x10", _ft(22, 6)), ("2x12", _ft(26, 0))),
    "DF-L No.2", "20 psf live / 10 psf dead, L/240", "IRC R802.4.1(2) [S123]",
)  # fmt: skip
# TRADA-based C16 domestic floor joists at 400 c/c [S124]
UK_FLOOR_JOISTS = SpanTable(
    "floor joist", 400.0,
    (("47x145", 3040.0), ("47x170", 3550.0), ("47x195", 4070.0), ("47x220", 4580.0)),
    "C16", "domestic floor (leaflet loads)", "TRADA C16 leaflet 7 [S124]",
)  # fmt: skip
SPAN_TABLES = {
    ("US", "floor"): IRC_FLOOR_JOISTS,
    ("US", "rafter"): IRC_RAFTERS,
    ("UK", "floor"): UK_FLOOR_JOISTS,
}
# wood.span_check loads for the US tables (psf -> kPa, derived)
PSF = 0.04788
US_LOADS = {"floor": (10 * PSF, 40 * PSF, 360.0), "rafter": (10 * PSF, 20 * PSF, 240.0)}


def span_table(code: Optional[str], member: str) -> SpanTable:
    c = resolve_code(code)
    reg = "US" if c in ("IBC", "IRC") else c
    if (reg, member) not in SPAN_TABLES:
        raise UnknownCodeValue(
            f"no {member} span table for {c} (TRADA rafter tables are "
            "paywalled; DE / FR not searched)"
        )
    return SPAN_TABLES[(reg, member)]


def pick_member(
    code: Optional[str], member: str, span: float
) -> Tuple[str, float, SpanTable]:
    """The smallest size in the code's table whose allowable span covers
    ``span`` mm: ``(size, allowable, table)``; ``CodeError`` past the table."""
    t = span_table(code, member)
    for size, allow in t.spans:
        if allow >= span - 1e-6:
            return size, allow, t
    raise CodeError(
        f"a {span:.0f} mm {member} span is past the {t.source} table "
        f"(largest {t.spans[-1][0]} spans {t.spans[-1][1]:.0f}): add a beam or wall"
    )


def wood_cross_check(
    code: Optional[str], member: str, size: str, span: float
) -> Optional[Finding]:
    """Cross-check a US table pick with ``cadbuildr.architecture.timber.span_check``
    (bending, shear, L/360 or L/240) at the table's loads. ``None`` where
    the table's loads are not published (UK)."""
    if span_table(code, member).spacing != 16 * INCH:
        return None
    try:
        from cadbuildr.architecture.timber import DimensionalLumber, span_check
    except ImportError:  # the optional [analysis] extra is not installed
        return Finding(
            f"{member} {size} wood.span_check utilisation", None,
            "not run: pip install cadbuildr-architecture[analysis]", None,
            "cadbuildr.architecture.timber span_check (NDS DF-L No.2), screening",
        )  # fmt: skip

    dead, live, lim = US_LOADS[member]
    lumber = DimensionalLumber(size=size, length=min(span, 7300.0), grade="DF-L No.2")
    r = span_check(
        lumber, span=span, spacing=16 * INCH, dead_kpa=dead, live_kpa=live,
        live_limit=lim,
    )  # fmt: skip
    u = max(
        r.bending_utilization, r.shear_utilization, r.deflection_live / r.limit_live
    )
    # screening only: the code table governs, a disagreement is reported
    # (n/a), never silently passed and never a code failure
    return Finding(
        f"{member} {size} wood.span_check utilisation",
        u,
        "<= 1.0" if r.ok else "<= 1.0: over, screening disagrees with the code table",
        True if r.ok else None,
        "cadbuildr.architecture.timber span_check (NDS DF-L No.2), screening",
    )


__all__ = [
    "IRC_FLOOR_JOISTS",
    "IRC_RAFTERS",
    "Layer",
    "SPAN_TABLES",
    "SpanTable",
    "UK_FLOOR_JOISTS",
    "WALL_STACKS",
    "WALL_STACK_NAMES",
    "WallStack",
    "pick_member",
    "span_table",
    "wall_stack",
    "wood_cross_check",
]

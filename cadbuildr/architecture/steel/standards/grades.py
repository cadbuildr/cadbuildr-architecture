"""Structural steel grades: nominal yield / ultimate strength and stiffness.

Values in MPa for the thinnest thickness band (EN 10025-2: t <= 40 mm; ASTM
minimums). ``E`` follows the design code family: 210 GPa for Eurocode,
200 GPa (29 000 ksi) for AISC.
"""

from __future__ import annotations

import difflib
from typing import Dict

from cadbuildr.analysis.core.materials import MaterialModel
from cadbuildr.foundation.materials import MATERIAL_LIBRARY


def _grade(key: str, standard: str) -> dict:
    p = MATERIAL_LIBRARY[key]  # strength and stiffness: the materials library
    return {
        "fy": p.yield_strength / 1e6,
        "fu": p.ultimate_strength / 1e6,
        "E": p.young_modulus / 1e6,
        "standard": standard,
    }


STEEL_DENSITY = MATERIAL_LIBRARY["s235"].density  # kg/m³

STEEL_GRADES: Dict[str, dict] = {
    "S235": _grade("s235", "EN 10025-2"),
    "S275": _grade("s275", "EN 10025-2"),
    "S355": _grade("s355", "EN 10025-2"),
    "A36": _grade("a36", "ASTM A36"),
    "A992": _grade("a992", "ASTM A992"),
    "A500C": _grade("a500c", "ASTM A500 Gr. C (rect.)"),
}


def steel_grade(grade: str) -> dict:
    if grade not in STEEL_GRADES:
        close = difflib.get_close_matches(grade, list(STEEL_GRADES), n=3)
        hint = f" — did you mean {', '.join(close)}?" if close else ""
        raise KeyError(f"unknown steel grade '{grade}'{hint}")
    return STEEL_GRADES[grade]


def steel_material(grade: str) -> MaterialModel:
    """SI :class:`MaterialModel` (Pa, kg/m³) named after the grade."""
    steel_grade(grade)
    return MaterialModel.from_library(grade)

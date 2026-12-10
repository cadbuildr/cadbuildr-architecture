"""Timber strength classes and panel products (MPa, kg/m³).

Each grade carries its stiffness ``E`` (mean, parallel to grain), ``E05``
(5 % / NDS ``Emin``, for stability), *design* strengths ``fb`` (bending),
``fv`` (shear), ``fc`` (compression parallel) and where they come from:

- EN 338 solid timber (C16 / C24 / C30) and EN 14080 glulam (GL24h /
  GL28h / GL32h): ``fb = kmod · fm,k / γM`` with ``kmod = 0.8`` (medium-term
  load, service class 1 / 2) and ``γM = 1.3`` (solid) / ``1.25`` (glulam),
  EN 1995-1-1 — no ``kh`` size factor, no system factor.
- NDS 2018 Supplement Table 4A (DF-L No.2, SPF No.2, 2"-4" thick):
  reference values converted from psi, ASD, with the Table 4A size factor
  ``CF`` applied by :func:`member_design_values` (e.g. ``Fb·0.9`` for a
  2x14); ``CD = CM = Ct = Cr = 1``. Timbers 5" and thicker (6x6, 6x8) use
  Table 4D (Posts & Timbers) values where tabulated here, else raise
  :class:`UnsupportedGradeError`.

Densities are means (approximate for the NDS species). Treat every check
built on these as a screening check.
"""

from __future__ import annotations

import difflib
from typing import Dict

from cadbuildr.analysis.core.materials import MaterialModel

PSI = 0.00689476  # MPa

_KMOD, _GM_SOLID, _GM_GLULAM = 0.8, 1.3, 1.25


def _en(fmk, e, rho, standard, gm, fvk, fc0k, e05, beta_c):
    d = _KMOD / gm
    return {
        "E": float(e),
        "E05": float(e05),
        "fm_k": float(fmk),
        "fc_k": float(fc0k),
        "fv_k": float(fvk),
        "fb": d * fmk,
        "fv": d * fvk,
        "fc": d * fc0k,
        "beta_c": beta_c,
        "kcr": 0.67,
        "density": float(rho),
        "standard": standard,
        "basis": f"kmod {_KMOD} x f_k / gamma_M {gm} (EN 1995-1-1)",
    }


def _nds(fb_psi, e_psi, rho, fv_psi, fc_psi, emin_psi):
    return {
        "E": e_psi * PSI,
        "E05": emin_psi * PSI,  # NDS Emin (stability)
        "fm_k": None,
        "fc_k": None,
        "fv_k": None,
        "fb": fb_psi * PSI,
        "fv": fv_psi * PSI,
        "fc": fc_psi * PSI,
        "beta_c": None,
        "kcr": 1.0,
        "density": float(rho),
        "standard": "NDS Supplement Table 4A",
        "basis": "reference values, ASD, adjustment factors = 1",
    }


# EN 338 / EN 14080 characteristic values (MPa): fm,k, E0,mean, ρmean, fv,k,
# fc,0,k, E0,05; NDS Table 4A (psi): Fb, E, ρ, Fv, Fc, Emin.
TIMBER_GRADES: Dict[str, dict] = {
    "C16": _en(16, 8000, 370, "EN 338", _GM_SOLID, 3.2, 17, 5400, 0.2),
    "C24": _en(24, 11000, 420, "EN 338", _GM_SOLID, 4.0, 21, 7400, 0.2),
    "C30": _en(30, 12000, 460, "EN 338", _GM_SOLID, 4.0, 24, 8000, 0.2),
    "GL24h": _en(24, 11500, 420, "EN 14080", _GM_GLULAM, 3.5, 24, 9600, 0.1),
    "GL28h": _en(28, 12600, 460, "EN 14080", _GM_GLULAM, 3.5, 28, 10500, 0.1),
    "GL32h": _en(32, 14200, 490, "EN 14080", _GM_GLULAM, 3.5, 32, 11800, 0.1),
    "DF-L No.2": _nds(900, 1_600_000, 530, 180, 1350, 580_000),
    "SPF No.2": _nds(875, 1_400_000, 450, 135, 1150, 510_000),
}

GLULAM_GRADES = [g for g in TIMBER_GRADES if g.startswith("GL")]
SOLID_GRADES = [g for g in TIMBER_GRADES if not g.startswith("GL")]

# Structural sheathing (mean stiffness in the panel plane, approximate).
PANEL_PRODUCTS: Dict[str, dict] = {
    "OSB/3": {"E": 3500.0, "density": 600.0, "standard": "EN 300"},
    "Plywood": {"E": 7000.0, "density": 500.0, "standard": "EN 636"},
}
SHEET_SIZES: Dict[str, tuple[float, float]] = {
    "1220x2440": (1220.0, 2440.0),
    "1250x2500": (1250.0, 2500.0),
    "1200x2400": (1200.0, 2400.0),
    "1220x2745": (1220.0, 2745.0),
}
SHEET_THICKNESSES = [9, 11, 12, 15, 18, 22]


def timber_grade(grade: str) -> dict:
    if grade not in TIMBER_GRADES:
        close = difflib.get_close_matches(grade, list(TIMBER_GRADES), n=3)
        hint = f" — did you mean {', '.join(close)}?" if close else ""
        raise KeyError(f"unknown timber grade '{grade}'{hint}")
    return TIMBER_GRADES[grade]


def timber_material(grade: str) -> MaterialModel:
    """SI :class:`MaterialModel` (E parallel to grain, Pa) named after the grade.

    The beam backend is isotropic: only ``E`` along the member matters for
    bending / axial; ``symmetry`` records that the real material is not."""
    g = timber_grade(grade)
    return MaterialModel(
        name=grade,
        young_modulus=g["E"] * 1e6,
        density=g["density"],
        poisson_ratio=0.3,
        symmetry="orthotropic",
    )


class UnsupportedGradeError(KeyError):
    """No design values tabulated for this grade / size combination."""


# NDS 2018 Supplement Table 4D, Posts & Timbers, No.2 (psi): Fb, Fv, Fc, E, Emin
_NDS_TIMBERS = {
    "DF-L No.2": (750, 170, 700, 1_300_000, 470_000),
}

# NDS Table 4A size factors CF by nominal width (in), for Fb (2"-3" thick,
# 4" thick) and Fc.
_CF_FB_2_3 = {4: 1.5, 5: 1.4, 6: 1.3, 8: 1.2, 10: 1.1, 12: 1.0, 14: 0.9}
_CF_FB_4 = {4: 1.5, 5: 1.4, 6: 1.3, 8: 1.3, 10: 1.2, 12: 1.1, 14: 1.0}
_CF_FC = {4: 1.15, 5: 1.1, 6: 1.1, 8: 1.05, 10: 1.0, 12: 1.0, 14: 0.9}


def _nominal_width(depth_in: float) -> int:
    for actual, nominal in (
        (3.5, 4),
        (4.5, 5),
        (5.5, 6),
        (7.25, 8),
        (9.25, 10),
        (11.25, 12),
    ):
        if depth_in <= actual + 1e-6:
            return nominal
    return 14


def nds_size_factors(thickness_in: float, depth_in: float) -> tuple[float, float]:
    """``(CF for Fb, CF for Fc)`` of NDS Table 4A dimension lumber."""
    if thickness_in < 1.5 - 1e-6 or thickness_in > 3.5 + 1e-6:
        raise UnsupportedGradeError(
            f'NDS Table 4A size factors cover 2"-4" nominal thickness, got {thickness_in:g} in actual'
        )
    w = _nominal_width(depth_in)
    fb = (_CF_FB_4 if thickness_in > 2.5 + 1e-6 else _CF_FB_2_3)[w]
    return fb, _CF_FC[w]


def member_design_values(
    grade: str, thickness_mm: float | None = None, depth_mm: float | None = None
) -> dict:
    """Design values of ``grade`` for a member of the given section:
    EN grades as tabulated; NDS grades with the Table 4A size factor, or
    Table 4D values for timbers 5" and thicker."""
    g = dict(timber_grade(grade))
    if not g["standard"].startswith("NDS") or thickness_mm is None or depth_mm is None:
        return g
    t_in, d_in = thickness_mm / 25.4, depth_mm / 25.4
    if t_in >= 4.5 - 1e-6:
        if grade not in _NDS_TIMBERS:
            raise UnsupportedGradeError(
                f"no NDS Table 4D (Posts & Timbers) values tabulated for {grade}; use one of "
                f"{', '.join(_NDS_TIMBERS)} or an EN grade"
            )
        fb, fv, fc, e, emin = _NDS_TIMBERS[grade]
        g.update(fb=fb * PSI, fv=fv * PSI, fc=fc * PSI, E=e * PSI, E05=emin * PSI)
        g["standard"] = "NDS Supplement Table 4D"
        g["basis"] = "reference values (Posts & Timbers), ASD, adjustment factors = 1"
        return g
    cf_b, cf_c = nds_size_factors(t_in, d_in)
    g["fb"] *= cf_b
    g["fc"] *= cf_c
    g[
        "basis"
    ] = f"reference values x CF ({cf_b:g} Fb, {cf_c:g} Fc), ASD, other factors = 1"
    return g


# EN 1995-1-1 Table 3.2: kdef for solid timber and glulam by service class.
KDEF = {1: 0.6, 2: 0.8, 3: 2.0}

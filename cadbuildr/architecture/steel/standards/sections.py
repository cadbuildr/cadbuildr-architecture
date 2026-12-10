"""Standard steel section tables (millimetres).

Dimensions only; properties are computed from the outline by
:mod:`cadbuildr.analysis.core.section_properties` so the CAD part and
the analysis use ONE source of truth.

- ``IPE`` / ``HEA`` / ``HEB``: EN 10365 hot-rolled I / H sections
  (``h`` depth, ``b`` flange width, ``tw`` web, ``tf`` flange, ``r`` root
  radius). With the root fillets, computed A / Iy / Iz match the EN tables
  within ~1 %.
- ``W_SHAPES``: AISC W shapes, converted from inches, root radius
  ``r = k_des - tf``; computed A and I match the AISC Manual within ~1 %.
- ``SHS`` / ``RHS``: EN 10219-2 cold-formed hollow sections (``b`` width,
  ``h`` depth, ``t`` wall) with the standard corner radii (``ro = 2t`` /
  ``2.5t`` / ``3t``, ``ri = ro - t``); A and I match the tables within ~0.5 %.
"""

from __future__ import annotations

import difflib
from typing import Dict

from cadbuildr.analysis.core.section_properties import (
    SectionProperties,
    i_section,
    en10219_rhs,
)

INCH = 25.4

# EN 10365 — (h, b, tw, tf, r) mm
_IPE = {
    100: (100, 55, 4.1, 5.7, 7),
    120: (120, 64, 4.4, 6.3, 7),
    140: (140, 73, 4.7, 6.9, 7),
    160: (160, 82, 5.0, 7.4, 9),
    180: (180, 91, 5.3, 8.0, 9),
    200: (200, 100, 5.6, 8.5, 12),
    220: (220, 110, 5.9, 9.2, 12),
    240: (240, 120, 6.2, 9.8, 15),
    270: (270, 135, 6.6, 10.2, 15),
    300: (300, 150, 7.1, 10.7, 15),
    330: (330, 160, 7.5, 11.5, 18),
    360: (360, 170, 8.0, 12.7, 18),
    400: (400, 180, 8.6, 13.5, 21),
}
_HEA = {
    100: (96, 100, 5.0, 8.0, 12),
    120: (114, 120, 5.0, 8.0, 12),
    140: (133, 140, 5.5, 8.5, 12),
    160: (152, 160, 6.0, 9.0, 15),
    180: (171, 180, 6.0, 9.5, 15),
    200: (190, 200, 6.5, 10.0, 18),
    220: (210, 220, 7.0, 11.0, 18),
    240: (230, 240, 7.5, 12.0, 21),
    260: (250, 260, 7.5, 12.5, 24),
    280: (270, 280, 8.0, 13.0, 24),
    300: (290, 300, 8.5, 14.0, 27),
}
_HEB = {
    100: (100, 100, 6.0, 10.0, 12),
    120: (120, 120, 6.5, 11.0, 12),
    140: (140, 140, 7.0, 12.0, 12),
    160: (160, 160, 8.0, 13.0, 15),
    180: (180, 180, 8.5, 14.0, 15),
    200: (200, 200, 9.0, 15.0, 18),
    220: (220, 220, 9.5, 16.0, 18),
    240: (240, 240, 10.0, 17.0, 21),
    260: (260, 260, 10.0, 17.5, 24),
    280: (280, 280, 10.5, 18.0, 24),
    300: (300, 300, 11.0, 19.0, 27),
}
_W = {
    # (d, bf, tw, tf, k_des) inches — AISC Steel Construction Manual, 16th ed., Table 1-1;
    # root radius r = k_des - tf.
    "W6x15": (5.99, 5.99, 0.230, 0.260, 0.510),
    "W8x18": (8.14, 5.25, 0.230, 0.330, 0.630),
    "W8x31": (8.00, 8.00, 0.285, 0.435, 0.829),
    "W10x22": (10.2, 5.75, 0.240, 0.360, 0.660),
    "W10x33": (9.73, 7.96, 0.290, 0.435, 0.935),
    "W12x26": (12.2, 6.49, 0.230, 0.380, 0.680),
    "W12x40": (11.9, 8.01, 0.295, 0.515, 0.921),
    "W14x30": (13.8, 6.73, 0.270, 0.385, 0.785),
    "W16x40": (16.0, 7.00, 0.305, 0.505, 0.907),
    "W18x50": (18.0, 7.50, 0.355, 0.570, 0.972),
    "W21x62": (21.0, 8.24, 0.400, 0.615, 1.12),
    "W24x76": (23.9, 8.99, 0.440, 0.680, 1.18),
}


def _row(h, b, tw, tf, r, standard):
    return {"h": h, "b": b, "tw": tw, "tf": tf, "r": r, "standard": standard}


I_SECTIONS: Dict[str, dict] = {
    **{f"IPE {k}": _row(*v, "EN 10365") for k, v in _IPE.items()},
    **{f"HEA {k}": _row(*v, "EN 10365") for k, v in _HEA.items()},
    **{f"HEB {k}": _row(*v, "EN 10365") for k, v in _HEB.items()},
    **{
        k: _row(
            *(round(x * INCH, 2) for x in v[:4]),
            round((v[4] - v[3]) * INCH, 2),
            "AISC 16",
        )
        for k, v in _W.items()
    },
}

# EN 10219 — (b, h, t) mm
_SHS = [
    (40, 40, 3),
    (50, 50, 4),
    (60, 60, 4),
    (80, 80, 5),
    (100, 100, 6),
    (120, 120, 6),
    (150, 150, 8),
    (200, 200, 10),
]
_RHS = [
    (80, 40, 4),
    (100, 50, 5),
    (120, 60, 5),
    (150, 100, 6),
    (200, 100, 8),
    (250, 150, 10),
]
HOLLOW_SECTIONS: Dict[str, dict] = {
    **{
        f"SHS {b}x{h}x{t}": {"b": b, "h": h, "t": t, "standard": "EN 10219"}
        for b, h, t in _SHS
    },
    # RHS designations list depth first (h x b), as tables do.
    **{
        f"RHS {h}x{b}x{t}": {"b": b, "h": h, "t": t, "standard": "EN 10219"}
        for h, b, t in _RHS
    },
}

PLATE_THICKNESSES = [5, 6, 8, 10, 12, 15, 20, 25, 30, 40, 50]
# Hole diameters (mm): ``hole`` = EN 1090-2 normal clearance (+1 mm M12/M14,
# +2 mm M16-M24, +3 mm M27 and up); ``oversize`` = EN 1090-2 oversize holes
# (+3 mm M12, +4 mm M14-M22, +6 mm M24, +8 mm M27 and up), used for
# anchor rods in base plates.
BOLT_SIZES = {
    "M12": {"d": 12, "hole": 13, "oversize": 15},
    "M16": {"d": 16, "hole": 18, "oversize": 20},
    "M20": {"d": 20, "hole": 22, "oversize": 24},
    "M24": {"d": 24, "hole": 26, "oversize": 30},
    "M30": {"d": 30, "hole": 33, "oversize": 38},
}


def _unknown(kind: str, name: str, table: dict) -> KeyError:
    close = difflib.get_close_matches(name, list(table), n=3)
    hint = f" — did you mean {', '.join(close)}?" if close else ""
    return KeyError(f"unknown {kind} '{name}'{hint}")


def steel_section(designation: str) -> SectionProperties:
    """Section properties (mm) of a tabulated I/H or hollow section."""
    if designation in I_SECTIONS:
        d = I_SECTIONS[designation]
        return i_section(d["h"], d["b"], d["tw"], d["tf"], d["r"], name=designation)
    if designation in HOLLOW_SECTIONS:
        d = HOLLOW_SECTIONS[designation]
        return en10219_rhs(d["b"], d["h"], d["t"], name=designation)
    raise _unknown("steel section", designation, {**I_SECTIONS, **HOLLOW_SECTIONS})

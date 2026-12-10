"""Tables every part reads: lumber, headers, stud spacing, code limits, sizes.

All values are millimetres unless the name says otherwise. Each table cites
its source; values that are typical practice rather than a code or product
standard are marked ``Estimated``.

Sources:

* **Lumber**: US DOC PS 20-20 *American Softwood Lumber Standard*, Table 3
  (dry dressed sizes: 2" nominal = 1-1/2", 4" = 3-1/2", 6" = 5-1/2",
  8" = 7-1/4", 10" = 9-1/4", 12" = 11-1/4"; 1" boards = 3/4"); metric
  names per CSA O141 *Softwood Lumber* (38 x 89, 38 x 140 ...).
  Estimated: eased-edge radius 1/8" (3.2 mm), PS 20 permits eased edges
  but gives no radius.
* **Headers**: 2018 IRC Table R602.7(1) (exterior bearing walls) and
  R602.7(2) (interior bearing walls), case "roof and ceiling", as
  transcribed in the Humboldt County NV header schedule
  (https://humboldtcountynv.gov/DocumentCenter/View/3391/Header-Table).
  Estimated: the schedule does not name its ground-snow-load column; the
  values are used for ground snow load <= 30 psf.
* **Stud spacing**: 2018 IRC Table R602.3(5).
* **Stairs**: 2018/2021 IRC R311.7; DIN 18065:2020-08 (residential buildings
  with up to two dwellings, values via baunetzwissen.de / sanier.de);
  UK Approved Document K (2013) Table 1.1 / §1.1 (private stair).
* **Guards**: IRC R312.1; UK Approved Document K §3.
* **Egress / rooms**: IRC R310.2 (emergency escape openings), R304 (room
  area), R305 (ceiling height), R311.2 (egress door).
* **Doors**: US: ANSI/WDMA I.S. 1A nominal door sizes (2'0"..3'0" x 6'8");
  DIN 18101:2014-08 Table (Nennmaß 885 x 2010 etc., leaf 860 x 1985).
* **Windows**: EN 14351-1 is the product standard (no sizes); the metric
  presets are on the DIN 4172 / ISO 2848 125 mm grid with the DIN 18101
  +10 mm opening allowance. Estimated: US "3050" sizes follow the common
  feet/inches catalogue convention, rough opening = unit + 1/2".
* **Sections**: AISC Shapes Database v16.0 (W, HSS); EN 10365:2017
  (HEA / HEB / IPE); EN 10219-2 (SHS).
* **Densities**: EN 1991-1-1 Table A.1 (concrete 24 kN/m³, steel 77 kN/m³);
  Estimated for timber products, gypsum board, masonry and insulation
  (typical published values).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .errors import UnknownCode, UnknownSize
from .units import FOOT, INCH, ft

__all__ = [
    "Lumber",
    "LUMBER",
    "LUMBER_NAMES",
    "lumber",
    "EASED_EDGE",
    "STUD_SPACINGS",
    "HEADER_SPANS_EXTERIOR",
    "HEADER_SPANS_INTERIOR",
    "BUILDING_WIDTHS_FT",
    "header_for",
    "max_stud_spacing",
    "StairCode",
    "STAIR_CODES",
    "stair_code",
    "GuardCode",
    "GUARD_CODES",
    "guard_code",
    "EGRESS",
    "ROOM_MIN",
    "EGRESS_DOOR",
    "DOOR_SIZES",
    "WINDOW_SIZES",
    "SteelSection",
    "SECTIONS",
    "DENSITY",
    "FOOTING_MIN",
    "SLAB_MIN_THICKNESS",
    "MIN_ROOF_PITCH",
]


# --------------------------------------------------------------------------- #
# Lumber (PS 20-20 Table 3; CSA O141 metric names)
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Lumber:
    """A dressed dimension-lumber section: ``thickness`` x ``depth`` (mm)."""

    nominal: str
    thickness: float
    depth: float

    @property
    def metric(self) -> str:
        return f"{self.thickness:g}x{self.depth:g}"

    @property
    def area(self) -> float:
        return self.thickness * self.depth


# Dry dressed: 1-1/2" -> 38 mm, 3-1/2" -> 89 mm (CSA O141 rounding).
_T = {1: 19.0, 2: 38.0, 3: 64.0, 4: 89.0, 6: 140.0}
_D = {2: 38.0, 3: 64.0, 4: 89.0, 6: 140.0, 8: 184.0, 10: 235.0, 12: 286.0}

LUMBER: Dict[str, Lumber] = {}
for _t, _d in [
    (1, 4),
    (1, 6),
    (1, 8),
    (1, 10),
    (1, 12),
    (2, 2),
    (2, 3),
    (2, 4),
    (2, 6),
    (2, 8),
    (2, 10),
    (2, 12),
    (4, 4),
    (4, 6),
    (6, 6),
]:
    LUMBER[f"{_t}x{_d}"] = Lumber(f"{_t}x{_d}", _T[_t], _D[_d])
LUMBER_NAMES: List[str] = list(LUMBER)

EASED_EDGE = 3.2  # mm, Estimated (1/8" eased edge)


def lumber(name: str) -> Lumber:
    """``lumber("2x4")`` or ``lumber("38x89")`` -> :class:`Lumber`."""
    key = str(name).strip().lower().replace(" ", "").replace("mm", "")
    if key in LUMBER:
        return LUMBER[key]
    for lum in LUMBER.values():
        if lum.metric == key:
            return lum
    raise UnknownSize(f"unknown lumber {name!r}; one of {LUMBER_NAMES} or e.g. '38x89'")


# --------------------------------------------------------------------------- #
# Stud spacing (IRC Table R602.3(5))
# --------------------------------------------------------------------------- #

STUD_SPACINGS: Dict[str, float] = {
    '16" o.c.': 406.4,  # 16 in
    '24" o.c.': 609.6,  # 24 in
    "400 mm": 400.0,
    "600 mm": 600.0,
    '12" o.c.': 304.8,
}

# (stud, supports) -> (max spacing mm, max laterally unsupported height mm).
# supports: "roof" (roof and ceiling only), "1 floor" (one floor + roof),
# "2 floors", "nonbearing".
_R602_3_5: Dict[Tuple[str, str], Optional[Tuple[float, float]]] = {
    ("2x4", "roof"): (24 * INCH, 10 * FOOT),
    ("2x4", "1 floor"): (16 * INCH, 10 * FOOT),
    ("2x4", "2 floors"): None,  # not permitted
    ("2x4", "nonbearing"): (24 * INCH, 14 * FOOT),
    ("2x6", "roof"): (24 * INCH, 10 * FOOT),
    ("2x6", "1 floor"): (24 * INCH, 10 * FOOT),
    ("2x6", "2 floors"): (16 * INCH, 10 * FOOT),
    ("2x6", "nonbearing"): (24 * INCH, 20 * FOOT),
}


def max_stud_spacing(stud: str, supports: str) -> Optional[Tuple[float, float]]:
    """IRC Table R602.3(5): (max spacing, max height) in mm for wood studs, or
    ``None`` when the table does not permit that stud for that load."""
    key = (lumber(stud).nominal, supports)
    if key not in _R602_3_5:
        raise UnknownCode(
            f"IRC R602.3(5) has no row for {stud} supporting {supports!r} "
            "(studs: 2x4, 2x6; supports: roof, 1 floor, 2 floors, nonbearing)"
        )
    return _R602_3_5[key]


# --------------------------------------------------------------------------- #
# Headers (2018 IRC Table R602.7(1) / (2), roof and ceiling)
# --------------------------------------------------------------------------- #

BUILDING_WIDTHS_FT = (12, 24, 36)

# size -> [(span ft, span in, jack studs) for building width 12, 24, 36 ft]
_EXT = {
    "2-2x4": [(4, 0, 1), (3, 1, 1), (2, 7, 1)],
    "2-2x6": [(6, 0, 1), (4, 7, 1), (3, 10, 1)],
    "2-2x8": [(7, 7, 1), (5, 9, 1), (4, 10, 2)],
    "2-2x10": [(9, 0, 1), (6, 10, 2), (7, 8, 2)],
    "2-2x12": [(10, 7, 2), (8, 1, 2), (6, 10, 2)],
    "3-2x8": [(9, 5, 1), (7, 3, 1), (6, 1, 1)],
    "3-2x10": [(11, 3, 1), (8, 7, 1), (7, 3, 2)],
    "3-2x12": [(13, 2, 1), (10, 1, 2), (8, 6, 2)],
    "4-2x8": [(10, 11, 1), (8, 4, 1), (7, 0, 1)],
    "4-2x10": [(12, 11, 1), (9, 11, 1), (8, 4, 1)],
    "4-2x12": [(15, 3, 1), (11, 8, 1), (9, 10, 2)],
}
_INT = {
    "2-2x4": [(4, 1, 1), (2, 10, 1), (2, 4, 1)],
    "2-2x6": [(6, 1, 1), (4, 4, 1), (3, 6, 1)],
    "2-2x8": [(7, 9, 1), (5, 5, 1), (4, 5, 2)],
    "2-2x10": [(9, 2, 1), (6, 6, 2), (5, 3, 2)],
    "2-2x12": [(10, 9, 1), (7, 7, 2), (6, 3, 2)],
    "3-2x8": [(9, 8, 1), (6, 10, 1), (5, 7, 1)],
    "3-2x10": [(11, 5, 1), (8, 1, 1), (6, 7, 1)],
    "3-2x12": [(13, 6, 1), (9, 6, 2), (7, 9, 2)],
    "4-2x8": [(11, 2, 1), (7, 11, 1), (6, 5, 2)],
    "4-2x10": [(13, 3, 1), (9, 4, 1), (7, 8, 1)],
    "4-2x12": [(15, 7, 1), (11, 0, 1), (9, 0, 1)],
}


def _table(raw):
    return {size: [(ft(f, i), nj) for f, i, nj in cols] for size, cols in raw.items()}


HEADER_SPANS_EXTERIOR: Dict[str, List[Tuple[float, int]]] = _table(_EXT)
HEADER_SPANS_INTERIOR: Dict[str, List[Tuple[float, int]]] = _table(_INT)


@dataclass(frozen=True)
class HeaderChoice:
    """A prescriptive header: ``plies`` x ``member`` spanning ``span`` with
    ``jacks`` jack studs at each end."""

    size: str
    plies: int
    member: str
    span: float
    jacks: int
    building_width_ft: int
    table: str


def header_for(
    opening: float,
    wall_depth: float,
    building_width: float = 24 * FOOT,
    exterior: bool = True,
    max_depth: Optional[float] = None,
    fill: bool = False,
) -> HeaderChoice:
    """The lightest IRC R602.7 header (roof and ceiling) spanning ``opening``
    (mm, the rough-opening width) whose plies fit in a ``wall_depth`` wall.

    ``max_depth``: deepest member that fits above the opening. ``fill``:
    take the deepest header that fits (a header that fills the space to the
    top plate, no cripples), lightest among equals.

    Uses the next building-width column up (12 / 24 / 36 ft, conservative).
    Raises :class:`HeaderSizingError` past the table (engineer the header).
    """
    from .errors import HeaderSizingError

    width_ft = building_width / FOOT
    col = next(
        (k for k, w in enumerate(BUILDING_WIDTHS_FT) if width_ft <= w + 1e-6), None
    )
    if col is None:
        raise HeaderSizingError(
            f"building width {width_ft:.1f} ft is past the IRC R602.7 table (36 ft); "
            "engineer the header"
        )
    table = HEADER_SPANS_EXTERIOR if exterior else HEADER_SPANS_INTERIOR
    fits = []
    for size, cols in table.items():
        plies, member = size.split("-", 1)
        n = int(plies)
        if n * 38.0 > wall_depth + 1e-6:
            continue
        span, nj = cols[col]
        lum = lumber(member)
        if max_depth is not None and lum.depth > max_depth + 1e-6:
            continue
        if span + 1e-6 >= opening:
            fits.append(
                (
                    n * lum.area,
                    lum.depth,
                    HeaderChoice(
                        size,
                        n,
                        member,
                        span,
                        nj,
                        BUILDING_WIDTHS_FT[col],
                        "IRC R602.7(1)" if exterior else "IRC R602.7(2)",
                    ),
                )
            )
    if not fits:
        raise HeaderSizingError(
            f"no IRC R602.7 header in a {wall_depth:g} mm wall spans a "
            f"{opening:.0f} mm opening (building width {BUILDING_WIDTHS_FT[col]} ft); "
            "narrow the opening, use a deeper wall or engineer an LVL / steel header"
        )
    if fill:
        fits.sort(key=lambda t: (-t[1], t[0]))
    else:
        fits.sort(key=lambda t: (t[0], t[1]))
    return fits[0][2]


# --------------------------------------------------------------------------- #
# Stairs
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class StairCode:
    """Stair limits of one code (mm)."""

    name: str
    max_riser: float
    min_riser: float
    min_tread: float  # going (horizontal, nosing to nosing)
    max_tread: Optional[float]
    min_headroom: float
    min_width: float
    step_rule: Optional[Tuple[float, float]]  # 2R + G band
    max_flight_rise: Optional[float]
    min_landing_depth: Optional[float]
    handrail_height: Tuple[float, float]
    handrail_min_risers: int
    nosing: Optional[Tuple[float, float]]  # required projection when tread < 11"
    max_pitch_deg: Optional[float]
    source: str


STAIR_CODES: Dict[str, StairCode] = {
    "IRC R311.7": StairCode(
        name="IRC R311.7",
        max_riser=196.0,  # 7-3/4"
        min_riser=0.0,
        min_tread=254.0,  # 10"
        max_tread=None,
        min_headroom=2032.0,  # 6'-8"
        min_width=914.0,  # 36"
        step_rule=None,
        max_flight_rise=3835.0,  # 151" (R311.7.3)
        min_landing_depth=914.0,  # 36" (R311.7.6)
        handrail_height=(864.0, 965.0),  # 34"-38" (R311.7.8.1)
        handrail_min_risers=4,  # R311.7.8: four or more risers
        nosing=(19.0, 32.0),  # 3/4"-1-1/4" (R311.7.5.3)
        max_pitch_deg=None,
        source="2018/2021 IRC R311.7",
    ),
    "DIN 18065": StairCode(
        name="DIN 18065",
        max_riser=200.0,
        min_riser=140.0,
        min_tread=230.0,
        max_tread=370.0,
        min_headroom=2000.0,
        min_width=800.0,
        step_rule=(590.0, 650.0),  # Schrittmaßregel 2s + a
        max_flight_rise=None,
        min_landing_depth=800.0,
        handrail_height=(800.0, 1100.0),
        handrail_min_risers=4,
        nosing=None,
        max_pitch_deg=None,
        source="DIN 18065:2020-08, residential (<= 2 dwellings)",
    ),
    "UK ADK": StairCode(
        name="UK ADK",
        max_riser=220.0,
        min_riser=150.0,
        min_tread=220.0,
        max_tread=None,
        min_headroom=2000.0,
        min_width=0.0,  # ADK sets no minimum width for a private stair
        step_rule=(550.0, 700.0),
        max_flight_rise=None,
        min_landing_depth=None,
        handrail_height=(900.0, 1000.0),
        handrail_min_risers=0,
        nosing=None,
        max_pitch_deg=42.0,
        source="UK Approved Document K (2013), private stair",
    ),
}
STAIR_CODE_NAMES = list(STAIR_CODES)


def stair_code(name: str) -> StairCode:
    if name not in STAIR_CODES:
        raise UnknownCode(f"unknown stair code {name!r}; one of {STAIR_CODE_NAMES}")
    return STAIR_CODES[name]


# --------------------------------------------------------------------------- #
# Guards (IRC R312.1, UK ADK)
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class GuardCode:
    name: str
    min_height: float
    min_height_stair: float  # guard on the open side of a stair, above nosings
    sphere: float  # openings must not pass a sphere of this diameter
    stair_triangle_sphere: Optional[float]
    required_above: float  # guard required when the drop exceeds this
    source: str


GUARD_CODES: Dict[str, GuardCode] = {
    "IRC R312": GuardCode(
        "IRC R312",
        914.0,
        864.0,
        102.0,
        152.0,
        762.0,
        'IRC R312.1.2 (36"), R312.1.3 (4" sphere), R312.1.1 (30")',
    ),
    "UK ADK": GuardCode(
        "UK ADK",
        900.0,
        900.0,
        100.0,
        None,
        600.0,
        "UK Approved Document K (2013) §3, single-family dwelling",
    ),
}
GUARD_CODE_NAMES = list(GUARD_CODES)


def guard_code(name: str) -> GuardCode:
    if name not in GUARD_CODES:
        raise UnknownCode(f"unknown guard code {name!r}; one of {GUARD_CODE_NAMES}")
    return GUARD_CODES[name]


# --------------------------------------------------------------------------- #
# Egress, rooms, egress door (IRC R310, R304, R305, R311.2)
# --------------------------------------------------------------------------- #

EGRESS = {
    "min_area": 0.53e6,  # 5.7 sq ft net clear opening, mm²
    "min_area_grade_floor": 0.465e6,  # 5.0 sq ft at grade floor
    "min_height": 610.0,  # 24"
    "min_width": 508.0,  # 20"
    "max_sill": 1118.0,  # 44" above floor
    "source": "IRC R310.2",
}

ROOM_MIN = {
    "habitable_area": 6.5e6,  # 70 sq ft (R304.1)
    "habitable_dimension": 2134.0,  # 7 ft (R304.2)
    "ceiling_height": 2134.0,  # 7 ft (R305.1)
    "source": "IRC R304, R305",
}

EGRESS_DOOR = {
    "min_clear_width": 813.0,  # 32" (R311.2)
    "min_clear_height": 1981.0,  # 78"
    "source": "IRC R311.2",
}

# --------------------------------------------------------------------------- #
# Doors: (leaf width, leaf height, rough-opening width, rough-opening height)
# --------------------------------------------------------------------------- #

# US: rough opening = leaf + 2" wide, + 2-1/2" high (Estimated: common
# pre-hung practice). DIN 18101: Nennmaß = wall opening, leaf = gefälzt size.
DOOR_SIZES: Dict[str, Tuple[float, float, float, float, str]] = {}
for _w_in in (24, 28, 30, 32, 36):
    _name = f"{_w_in // 12}'{_w_in % 12}\" x 6'8\""
    DOOR_SIZES[_name] = (_w_in * INCH, 80 * INCH, (_w_in + 2) * INCH, 82.5 * INCH, "us")
for _nenn, _leaf in [
    ((635, 2010), (610, 1985)),
    ((760, 2010), (735, 1985)),
    ((885, 2010), (860, 1985)),
    ((1010, 2010), (985, 1985)),
    ((1135, 2130), (1110, 2110)),
]:
    DOOR_SIZES[f"DIN {_nenn[0]}x{_nenn[1]}"] = (
        float(_leaf[0]),
        float(_leaf[1]),
        float(_nenn[0]),
        float(_nenn[1]),
        "din",
    )
DOOR_NAMES = list(DOOR_SIZES)

# Windows: unit width x height (mm) -> rough opening = unit + allowance.
WINDOW_SIZES: Dict[str, Tuple[float, float, str]] = {}
for _code in (
    "2030",
    "2040",
    "2440",
    "3030",
    "3040",
    "3050",
    "3060",
    "4040",
    "4050",
    "5040",
    "6040",
):
    _w = ft(int(_code[0]), int(_code[1]))
    _h = ft(int(_code[2]), int(_code[3]))
    WINDOW_SIZES[_code] = (_w, _h, "us")
for _w, _h in [
    (635, 635),
    (885, 1010),
    (885, 1260),
    (1010, 1260),
    (1135, 1385),
    (1260, 1385),
    (1760, 1385),
]:
    WINDOW_SIZES[f"{_w}x{_h}"] = (float(_w) - 10.0, float(_h) - 10.0, "en")
WINDOW_NAMES = list(WINDOW_SIZES)
WINDOW_RO_ALLOWANCE = {
    "us": 0.5 * INCH,
    "en": 10.0,
}  # Estimated (us), DIN 18101 style (en)

# --------------------------------------------------------------------------- #
# Steel sections
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class SteelSection:
    """``kind`` "I" (d, bf, tw, tf, r root radius) or "SHS" (b, t, r outer
    corner radius). ``area`` is the published value (mm²)."""

    name: str
    kind: str
    d: float
    bf: float
    tw: float
    tf: float
    r: float
    area: float
    source: str


def _w(name, d, bf, tw, tf, kdes, a):
    return SteelSection(
        name,
        "I",
        d * INCH,
        bf * INCH,
        tw * INCH,
        tf * INCH,
        (kdes - tf) * INCH,
        a * INCH * INCH,
        "AISC Shapes Database v16.0",
    )


SECTIONS: Dict[str, SteelSection] = {
    "W8x31": _w("W8x31", 8.00, 8.00, 0.285, 0.435, 0.829, 9.13),
    "W10x33": _w("W10x33", 9.73, 7.96, 0.290, 0.435, 0.935, 9.71),
    "W12x26": _w("W12x26", 12.2, 6.49, 0.230, 0.380, 0.680, 7.65),
    "HSS4x4x1/4": SteelSection(
        "HSS4x4x1/4",
        "SHS",
        4 * INCH,
        4 * INCH,
        0.233 * INCH,
        0.233 * INCH,
        2 * 0.233 * INCH,
        3.37 * INCH * INCH,
        "AISC Shapes Database v16.0",
    ),
    "HSS6x6x1/4": SteelSection(
        "HSS6x6x1/4",
        "SHS",
        6 * INCH,
        6 * INCH,
        0.233 * INCH,
        0.233 * INCH,
        2 * 0.233 * INCH,
        5.24 * INCH * INCH,
        "AISC Shapes Database v16.0",
    ),
    "HEA160": SteelSection(
        "HEA160", "I", 152, 160, 6.0, 9.0, 15, 3880, "EN 10365:2017"
    ),
    "HEA200": SteelSection(
        "HEA200", "I", 190, 200, 6.5, 10.0, 18, 5380, "EN 10365:2017"
    ),
    "HEB200": SteelSection(
        "HEB200", "I", 200, 200, 9.0, 15.0, 18, 7810, "EN 10365:2017"
    ),
    "IPE200": SteelSection(
        "IPE200", "I", 200, 100, 5.6, 8.5, 12, 2850, "EN 10365:2017"
    ),
    "IPE240": SteelSection(
        "IPE240", "I", 240, 120, 6.2, 9.8, 15, 3910, "EN 10365:2017"
    ),
    "SHS100x5": SteelSection(
        "SHS100x5", "SHS", 100, 100, 5.0, 5.0, 10.0, 1836, "EN 10219-2"
    ),
}
SECTION_NAMES = list(SECTIONS)

# --------------------------------------------------------------------------- #
# Materials, foundations, roofs
# --------------------------------------------------------------------------- #

DENSITY: Dict[str, float] = {  # kg/m³
    "concrete": 2400.0,  # EN 1991-1-1 Table A.1 (24 kN/m³, unreinforced)
    "steel": 7850.0,  # EN 1991-1-1 Table A.4 (77 kN/m³)
    "glass": 2500.0,  # EN 572-1
    "spf": 420.0,  # Estimated: SPF, NDS specific gravity G = 0.42
    "osb": 600.0,  # Estimated
    "plywood": 500.0,  # Estimated
    "gypsum": 680.0,  # Estimated (1/2" board ~ 8.6 kg/m²)
    "brick": 1800.0,  # Estimated (EN 771-1 clay unit, gross)
    "aac": 500.0,  # Estimated (EN 771-4, density class 500)
    "mineral_wool": 40.0,  # Estimated
    "plaster": 1300.0,  # Estimated (gypsum plaster)
    "siding": 600.0,  # Estimated (wood siding)
    "aluminium": 2700.0,  # Estimated
    "pvc": 1400.0,  # Estimated (uPVC window profile)
    "air": 0.0,
}

FOOTING_MIN = {
    "width": 12 * INCH,  # 305 mm, IRC Table R403.1(1), 1 storey light frame, 1500 psf
    "thickness": 6 * INCH,  # 152 mm, IRC R403.1.1
    "depth_below_grade": 12 * INCH,  # IRC R403.1.4
    "source": "IRC R403.1",
}
SLAB_MIN_THICKNESS = 3.5 * INCH  # 89 mm, IRC R506.1

MIN_ROOF_PITCH = {  # rise / run
    "asphalt shingles": 2.0 / 12.0,  # IRC R905.2.2
    "clay tile": 2.5 / 12.0,  # IRC R905.3.2
    "metal panels": 3.0 / 12.0,  # IRC R905.10.2 (lapped, nonsoldered seams, no sealant)
    "standing seam metal": 0.25 / 12.0,  # IRC R905.10.2
    "membrane": 0.25 / 12.0,  # IRC R905.12 (modified bitumen 1/4:12)
}

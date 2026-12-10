"""Building-code profiles: jurisdiction x use -> stair, door, guard, corridor
and ceiling rules. Millimetres throughout.

Every number comes from a published source listed in ``SOURCES.md``; the
``[Sn]`` key after it names the source. A figure no source gives is ``None`` here, and asking
for it raises ``UnknownCodeValue`` (or the check reports it as not modelled)
instead of being guessed.

Jurisdictions (``code=``): ``"IRC"`` (US one- and two-family dwellings),
``"IBC"`` (US, every other building, with its dwelling-unit exceptions),
``"UK"`` (Approved Documents K / M, NDSS), ``"DE"`` (DIN 18065 / 18101, MBO),
``"FR"`` (only the ceiling height is sourced). Aliases: ``US`` -> IBC,
``GB`` / ``EN-GB`` / ``ADK`` -> UK, ``DIN`` / ``DE-DE`` -> DE.
``DEFAULT_CODE`` is ``"IBC"``: the model code that covers houses (through its
R-3 / dwelling-unit exceptions) and blocks of flats alike.

Uses (``use=``): ``"house"`` (stairs and doors inside one dwelling),
``"flats"`` (the common parts of a block of flats), ``"public"`` (any other
building).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .elements import ArchitectureError

INCH = 25.4

CODES = ("IBC", "IRC", "UK", "DE", "FR")
USES = ("house", "flats", "public")
DEFAULT_CODE = "IBC"
ALIASES = {
    "US": "IBC",
    "USA": "IBC",
    "EN-US": "IBC",
    "GB": "UK",
    "EN-GB": "UK",
    "ADK": "UK",
    "ENGLAND": "UK",
    "DIN": "DE",
    "DE-DE": "DE",
    "GERMANY": "DE",
    "FR-FR": "FR",
    "FRANCE": "FR",
}


class CodeError(ArchitectureError):
    """A building that breaks the rules of the code profile it was built to."""


class UnknownCodeValue(CodeError):
    """No published source gives a figure for this rule: pass it
    yourself (from the code text you work to) instead of guessing it."""


def resolve_code(code: Optional[str]) -> str:
    """``"uk"`` / ``"GB"`` / ``"DIN"`` ... -> one of ``CODES``."""
    if code is None:
        return DEFAULT_CODE
    c = str(code).strip().upper()
    c = ALIASES.get(c, c)
    if c not in CODES:
        raise CodeError(
            f"unknown code {code!r}: use one of {CODES} (aliases {sorted(ALIASES)})"
        )
    return c


def resolve_use(use: str) -> str:
    if use not in USES:
        raise CodeError(f"use must be one of {USES}, got {use!r}")
    return use


# --------------------------------------------------------------------------- #
# Stairs
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class StairRule:
    """Limits for one jurisdiction x use.

    ``landing`` is ``(rule, mm)``: ``"max"`` = depth >= max(flight width, mm),
    ``"min"`` = depth >= min(flight width, mm) (the IBC wording).
    ``None`` fields are not limited by the source (or unknown: see ``unknown``).
    """

    code: str
    use: str
    max_riser: float
    min_riser: Optional[float]
    min_going: float
    max_going: Optional[float]
    stride: Optional[Tuple[float, float]]  # 2R + G band
    max_pitch: Optional[float]  # degrees
    min_width: float
    headroom: float
    max_risers_per_flight: Optional[int]
    max_flight_rise: Optional[float]
    landing: Tuple[str, float]
    handrail: Optional[Tuple[float, float]]  # height above the pitch line
    handrail_both_sides_from: Optional[float]  # flight width
    stair_guard: Optional[float]  # guard on an open side of a flight
    floor_guard: Optional[float]  # guard at a landing / floor edge (stair well)
    source: str
    unknown: Tuple[str, ...] = ()

    def landing_depth(self, width: float) -> float:
        kind, mm = self.landing
        return max(width, mm) if kind == "max" else min(width, mm)

    def width_for(self, occupant_load: Optional[float]) -> float:
        """Least flight width; IBC 1011.2: 44 in, 36 in under 50 occupants."""
        if self.code == "IBC" and self.use != "house":
            if occupant_load is not None and occupant_load < IBC_SMALL_LOAD:
                return 36 * INCH  # [S5]
        return self.min_width


IBC_SMALL_LOAD = 50  # occupants; IBC 1011.2 / 1020.2 [S5]
# IBC Table 1004.5: residential 200 ft2 gross per occupant [S5]
IBC_RESIDENTIAL_AREA_PER_OCCUPANT = 200 * (0.3048**2) * 1e6  # mm2 (derived)

STAIRS: Dict[Tuple[str, str], StairRule] = {
    # IRC R311.7 [S6]; flight rise <= 12 ft, landing >= width and >= 36 in,
    # handrail 34-38 in, guards 36 in at floors / 34 in on stairs (R312.1) [S6]
    ("IRC", "house"): StairRule(
        "IRC", "house", 196.0, None, 254.0, None, None, None, 914.0, 2032.0,
        None, 12 * 12 * INCH, ("max", 914.0), (864.0, 965.0), None, 864.0, 914.0,
        "IRC R311.7 / R312.1 [S6]",
    ),
    # IBC 1011.5.2 exception: inside R-2 dwelling units, R-3 [S5]
    ("IBC", "house"): StairRule(
        "IBC", "house", 197.0, None, 254.0, None, None, None, 914.0, 2032.0,
        None, 12 * 12 * INCH, ("min", 48 * INCH), (864.0, 965.0), None,
        1067.0, 1067.0, "IBC 1011 / 1014.2 / 1015.3, dwelling-unit exception [S5]",
    ),
    # IBC 1011 general: R 4-7 in, G >= 11 in, 44 in wide, 80 in headroom,
    # flight rise <= 12 ft, landing >= min(width, 48 in), guards 42 in [S5]
    ("IBC", "flats"): StairRule(
        "IBC", "flats", 178.0, 102.0, 279.0, None, None, None, 1118.0, 2032.0,
        None, 12 * 12 * INCH, ("min", 48 * INCH), (864.0, 965.0), None,
        1067.0, 1067.0, "IBC 1011 / 1014.2 / 1015.3 [S5]",
    ),
    # ADK private stair (one dwelling): R 150-220, G 220-300, 2R+G 550-700,
    # pitch <= 42 deg, headroom 2.0 m, landing >= flight width, handrail
    # 900-1000, guards 900 on stairs and landings [S2][S16]
    ("UK", "house"): StairRule(
        "UK", "house", 220.0, 150.0, 220.0, 300.0, (550.0, 700.0), 42.0, 0.0,
        2000.0, None, None, ("max", 0.0), (900.0, 1000.0), None, 900.0, 900.0,
        "Approved Document K, private stair [S2][S16]",
        unknown=("min_width",),
    ),
    # ADK general access (common parts of flats): R 150-170, G 250-400,
    # 12 risers per flight, width 1200, landing >= 1200, handrails both sides
    # from 1000 wide, guards 900 on flights / 1100 elsewhere [S2][S16]
    ("UK", "flats"): StairRule(
        "UK", "flats", 170.0, 150.0, 250.0, 400.0, (550.0, 700.0), None, 1200.0,
        2000.0, 12, None, ("max", 1200.0), (900.0, 1000.0), 1000.0, 900.0,
        1100.0, "Approved Document K, general access [S2][S16]",
    ),
    # DIN 18065, houses with <= 2 dwellings: R 140-200, G 230-370,
    # Schrittmass 590-650, width 80 cm, headroom 2.0 m [S9]; no riser cap
    # before a landing, landing >= usable width [S135]
    ("DE", "house"): StairRule(
        "DE", "house", 200.0, 140.0, 230.0, 370.0, (590.0, 650.0), None, 800.0,
        2000.0, None, None, ("max", 800.0), None, None, None, None,
        "DIN 18065, <= 2 dwellings [S9][S135]",
        unknown=("handrail", "guards"),
    ),
    # DIN 18065, other buildings: R 140-190, G 260-370, width 100 cm [S9];
    # a landing after at most 18 risers, landing >= usable width [S135]
    ("DE", "flats"): StairRule(
        "DE", "flats", 190.0, 140.0, 260.0, 370.0, (590.0, 650.0), None, 1000.0,
        2000.0, 18, None, ("max", 1000.0), None, None, None, None,
        "DIN 18065, other buildings [S9][S135]",
        unknown=("handrail", "guards"),
    ),
}  # fmt: skip
STAIRS[("IBC", "public")] = STAIRS[("IBC", "flats")]
STAIRS[("UK", "public")] = STAIRS[("UK", "flats")]
STAIRS[("DE", "public")] = STAIRS[("DE", "flats")]


def stair_rule(code: Optional[str] = None, use: str = "house") -> StairRule:
    c, u = resolve_code(code), resolve_use(use)
    if c == "FR":
        raise UnknownCodeValue(
            "French stair rules (CCH) are unknown here (not "
            "searched): pass code='DE' / 'UK' / 'IBC' or give the rule yourself"
        )
    if c == "IRC" and u != "house":
        raise CodeError(
            "the IRC covers one- and two-family dwellings only: use code='IBC' "
            f"for {u!r}"
        )
    return STAIRS[(c, u)]


@dataclass
class FlightPlan:
    """A storey's stair: risers split into flights joined by landings.

    ``flights`` is the riser count of each flight (one flight = straight,
    two = a dog-leg with a half landing). ``going`` is the shortest going
    the rule allows (compact core): ``max(G_min, stride_min - 2R,
    R / tan(max_pitch))``.
    """

    rule: StairRule
    rise: float
    risers: int
    riser: float
    going: float
    width: float
    flights: List[int]
    landing: float  # floor landing depth
    mid_landing: float  # half-landing depth (dog-leg)
    min_width: float = 0.0  # code minimum for this building (occupant load)

    @property
    def stride(self) -> float:
        return 2 * self.riser + self.going

    @property
    def pitch(self) -> float:
        return math.degrees(math.atan2(self.riser, self.going))

    @property
    def runs(self) -> List[float]:
        """Horizontal run of each flight (its last riser lands on the landing)."""
        return [(n - 1) * self.going for n in self.flights]

    @property
    def kind(self) -> str:
        return "straight" if len(self.flights) == 1 else "dog-leg"

    @property
    def core_width(self) -> float:
        """Plan width of the stair core (dog-leg flights side by side)."""
        return self.width * len(self.flights)

    @property
    def core_depth(self) -> float:
        """Least plan depth: floor landings + flights (+ the half landing)."""
        if len(self.flights) == 1:
            return 2 * self.landing + self.runs[0]
        return self.landing + max(self.runs) + self.mid_landing

    @property
    def handrail_height(self) -> Optional[float]:
        """Middle of the code's handrail band (``None`` = rule unknown)."""
        h = self.rule.handrail
        return None if h is None else (h[0] + h[1]) / 2

    @property
    def handrails_per_flight(self) -> int:
        if self.rule.handrail is None:
            return 0
        both = self.rule.handrail_both_sides_from
        return 2 if both is not None and self.width >= both - 1e-6 else 1


def stair_steps(
    rise: float,
    code: Optional[str] = None,
    use: str = "house",
    width: Optional[float] = None,
    occupant_load: Optional[float] = None,
) -> FlightPlan:
    """Flight plan for a storey ``rise`` under ``code`` x ``use``:
    n = ceil(rise / R_max), the shortest going that meets G_min, the 2R + G
    band and the pitch cap, then a landing whenever n passes the risers-per-
    flight cap or the rise passes the flight-rise cap. Raises ``CodeError``
    when no compliant stair exists (e.g. a riser under R_min)."""
    rule = stair_rule(code, use)
    H = float(rise)
    n = math.ceil(H / rule.max_riser - 1e-9)
    r = H / n
    if rule.min_riser is not None and r < rule.min_riser - 1e-6:
        raise CodeError(
            f"a {H:.0f} mm rise gives {n} risers of {r:.1f} mm, under the "
            f"{rule.min_riser:.0f} mm minimum of {rule.source}"
        )
    g = rule.min_going
    if rule.stride is not None:
        g = max(g, rule.stride[0] - 2 * r)
    if rule.max_pitch is not None:
        g = max(g, r / math.tan(math.radians(rule.max_pitch)))
    g = math.ceil(g - 1e-9)  # whole millimetres, never under the limit
    if rule.max_going is not None and g > rule.max_going + 1e-6:
        raise CodeError(f"going {g:.0f} mm over the {rule.max_going:.0f} mm maximum")
    if rule.stride is not None and 2 * r + g > rule.stride[1] + 1e-6:
        raise CodeError(
            f"2R + G = {2 * r + g:.0f} mm over the {rule.stride[1]:.0f} mm maximum"
        )
    k = 1
    if rule.max_risers_per_flight is not None:
        k = max(k, math.ceil(n / rule.max_risers_per_flight))
    if rule.max_flight_rise is not None:
        k = max(k, math.ceil(H / rule.max_flight_rise - 1e-9))
    if k > 2:
        raise CodeError(
            f"a {H:.0f} mm storey needs {k} flights under {rule.source}; only "
            "straight and dog-leg (2-flight) stairs are built so far"
        )
    flights = [n] if k == 1 else [n - n // 2, n // 2]
    wmin = rule.width_for(occupant_load)
    w = max(wmin, float(width or 0.0))
    if w <= 0:
        raise UnknownCodeValue(f"{rule.source} gives no stair width: pass width=")
    land = rule.landing_depth(w)
    return FlightPlan(rule, H, n, r, float(g), w, flights, land, land, wmin)


# --------------------------------------------------------------------------- #
# Doors
# --------------------------------------------------------------------------- #

# Leaf catalogues (width, height).
US_LEAVES = [(w * INCH, 80 * INCH) for w in (18, 24, 26, 28, 30, 36)]  # [S14]
DIN_LEAVES = [(w, 1985.0) for w in (610.0, 735.0, 860.0, 985.0, 1110.0)]  # [S13]
UK_LEAVES = [(762.0, 1981.0), (826.0, 1981.0)]  # [S14][S3]
# Effective clear width = leaf - CLEAR_LOSS: ADM vol 1 counts an 826 mm leaf
# (<= 44 mm thick) as 775 mm clear [S3] (derived: 826 - 775).
CLEAR_LOSS = 51.0


@dataclass(frozen=True)
class DoorRule:
    """Door sizing for one jurisdiction x use x role.

    ``min_clear`` / ``min_clear_height`` are the code minimum (``None`` = no
    sourced rule); ``leaf`` is the catalogue leaf used when the code sets no
    clear width; otherwise the smallest leaf in ``catalogue`` that clears it
    (or a leaf sized ``min_clear + CLEAR_LOSS`` when none does)."""

    min_clear: Optional[float]
    min_clear_height: Optional[float]
    catalogue: Tuple[Tuple[float, float], ...]
    leaf: Optional[Tuple[float, float]]
    source: str


US_EXTERIOR = (36 * INCH, 80 * INCH)  # [S14]
US_PASSAGE = (30 * INCH, 80 * INCH)  # interior passage door [S14]
DIN_INTERIOR = (860.0, 1985.0)  # commonest DIN 18101 leaf [S13]
# DIN 18101 sets no entrance size and no DE clear width was sourced (DIN 18040
# paywalled): the next DIN 18101 width up is the named entrance default.
DIN_ENTRANCE = (985.0, 1985.0)

_US, _DIN, _UK = tuple(US_LEAVES), tuple(DIN_LEAVES), tuple(UK_LEAVES)
DOORS: Dict[Tuple[str, str, str], DoorRule] = {
    # IBC 1010.1.1 egress door >= 32 in clear, >= 80 in high [S5]
    ("IBC", "house", "entrance"): DoorRule(813.0, 2032.0, _US, None, "IBC 1010.1.1 [S5]"),
    ("IBC", "house", "internal"): DoorRule(None, None, _US, US_PASSAGE, "US passage leaf [S14]"),
    ("IBC", "flats", "entrance"): DoorRule(813.0, 2032.0, _US, None, "IBC 1010.1.1 [S5]"),
    ("IBC", "flats", "internal"): DoorRule(813.0, 2032.0, _US, None, "IBC 1010.1.1 [S5]"),
    # no sourced IRC door width: the US exterior / passage leaves [S14]
    ("IRC", "house", "entrance"): DoorRule(None, None, _US, US_EXTERIOR, "US exterior leaf [S14]"),
    ("IRC", "house", "internal"): DoorRule(None, None, _US, US_PASSAGE, "US passage leaf [S14]"),
    # ADM M4(2)/M4(3) entrance >= 850 clear [S3]; internal doors by corridor
    # width (ADM vol 1, see uk_internal_clear) [S3]
    ("UK", "house", "entrance"): DoorRule(850.0, None, _UK, None, "ADM vol 1 M4(2) [S3]"),
    ("UK", "house", "internal"): DoorRule(None, None, _UK, None, "ADM vol 1 [S3]"),
    ("UK", "flats", "entrance"): DoorRule(850.0, None, _UK, None, "ADM vol 1 M4(2) [S3]"),
    ("UK", "flats", "internal"): DoorRule(850.0, None, _UK, None, "ADM vol 1 M4(2) [S3]"),
    # ADM vol 2 Table 2: external doors of public buildings 1000, straight-on 800 [S4]
    ("UK", "public", "entrance"): DoorRule(1000.0, None, _UK, None, "ADM vol 2 Table 2 [S4]"),
    ("UK", "public", "internal"): DoorRule(800.0, None, _UK, None, "ADM vol 2 Table 2 [S4]"),
    ("DE", "house", "entrance"): DoorRule(None, None, _DIN, DIN_ENTRANCE, "DIN 18101 [S13]"),
    ("DE", "house", "internal"): DoorRule(None, None, _DIN, DIN_INTERIOR, "DIN 18101 [S13]"),
}  # fmt: skip
for _role in ("entrance", "internal"):
    DOORS[("IBC", "public", _role)] = DOORS[("IBC", "flats", "entrance")]
    DOORS[("DE", "flats", _role)] = DOORS[("DE", "house", _role)]
    DOORS[("DE", "public", _role)] = DOORS[("DE", "house", _role)]

# ADM vol 1 (M4(1)/M4(2)) internal door clear width vs corridor width [S3]
UK_DOOR_VS_CORRIDOR = ((1200.0, 750.0), (1050.0, 775.0), (900.0, 800.0))


def uk_internal_clear(corridor: Optional[float]) -> float:
    """ADM vol 1: least internal door clear width for the corridor it opens
    off (750 off >= 1200, 775 off 1050, 800 off 900; head-on 750) [S3]."""
    if corridor is None:
        return 750.0  # head-on door, corridor >= 900 [S3]
    for cw, clear in UK_DOOR_VS_CORRIDOR:
        if corridor >= cw - 1e-6:
            return clear
    raise CodeError(f"a {corridor:.0f} mm corridor is under the ADM 900 mm minimum")


@dataclass(frozen=True)
class DoorSize:
    leaf_width: float
    leaf_height: float
    min_clear: Optional[float]
    min_clear_height: Optional[float]
    catalogue: bool
    source: str

    @property
    def clear_width(self) -> float:
        return self.leaf_width - CLEAR_LOSS


def door_rule(code: Optional[str], use: str, role: str) -> DoorRule:
    c, u = resolve_code(code), resolve_use(use)
    if role not in ("entrance", "internal"):
        raise CodeError(f"door role must be 'entrance' or 'internal', got {role!r}")
    if c == "FR":
        raise UnknownCodeValue(
            "French door widths are unknown here (not searched): "
            "pass Opening.door(..., width=, height=)"
        )
    if c == "IRC" and u != "house":
        raise CodeError("the IRC covers one- and two-family dwellings only")
    return DOORS[(c, u, role)]


def door_size(
    code: Optional[str] = None,
    use: str = "house",
    role: str = "entrance",
    corridor: Optional[float] = None,
) -> DoorSize:
    """The door leaf to use: the smallest catalogue leaf whose effective
    clear width (leaf - ``CLEAR_LOSS``) meets the code, else a leaf sized
    from the clear width (``catalogue=False``)."""
    rule = door_rule(code, use, role)
    need = rule.min_clear
    if resolve_code(code) == "UK" and role == "internal" and need is None:
        need = uk_internal_clear(corridor)
    if need is None:
        w, h = rule.leaf
        return DoorSize(w, h, None, None, True, rule.source)
    h_need = rule.min_clear_height or 0.0
    for w, h in rule.catalogue:
        if w - CLEAR_LOSS >= need - 1e-6 and h >= h_need - 1e-6:
            return DoorSize(w, h, need, rule.min_clear_height, True, rule.source)
    h = max(max(hh for _, hh in rule.catalogue), h_need)
    return DoorSize(
        need + CLEAR_LOSS, h, need, rule.min_clear_height, False, rule.source
    )


# --------------------------------------------------------------------------- #
# Corridors and ceilings
# --------------------------------------------------------------------------- #

# IBC Table 1020.2: 44 in, 36 in under 50 occupants / in a dwelling [S5];
# ADM vol 2: 1200 [S4]; ADM vol 1: 900 least (door table) [S3]. DE / FR unknown.
CORRIDORS = {
    ("IBC", "house"): 36 * INCH,
    ("IBC", "flats"): 44 * INCH,
    ("IBC", "public"): 44 * INCH,
    ("IRC", "house"): None,  # R311.6 36 in not re-verified
    ("UK", "house"): 900.0,
    ("UK", "flats"): 1200.0,
    ("UK", "public"): 1200.0,
}

# Least clear storey height: IRC R305 7 ft [S7]; IBC 1003.2 means
# of egress 7 ft 6 in [S5]; NDSS 2.3 m [S1]; MBO 2.40 m [S12]; décence 2.20 m [S11].
CEILINGS = {
    "IRC": 7 * 12 * INCH,
    "IBC": 90 * INCH,
    "UK": 2300.0,
    "DE": 2400.0,
    "FR": 2200.0,
}


# --------------------------------------------------------------------------- #
# Check report
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Finding:
    """One line of ``Building.check()``: ``ok`` is ``None`` when the rule is
    unknown (reported, not modelled)."""

    item: str
    value: Optional[float]
    limit: str
    ok: Optional[bool]
    source: str

    def __str__(self) -> str:
        mark = {True: "ok  ", False: "FAIL", None: "n/a "}[self.ok]
        v = "-" if self.value is None else f"{self.value:.1f}"
        return f"[{mark}] {self.item}: {v} ({self.limit}; {self.source})"


def _band(lo, hi) -> str:
    if lo is None:
        return f"<= {hi:g}"
    if hi is None:
        return f">= {lo:g}"
    return f"{lo:g}..{hi:g}"


def check_stair(plan: FlightPlan, headroom: Optional[float] = None) -> List[Finding]:
    r, s = plan.rule, plan.rule.source
    out = [
        Finding(
            "stair riser",
            plan.riser,
            _band(r.min_riser, r.max_riser),
            plan.riser <= r.max_riser + 1e-6
            and (r.min_riser is None or plan.riser >= r.min_riser - 1e-6),
            s,
        ),
        Finding(
            "stair going",
            plan.going,
            _band(r.min_going, r.max_going),
            plan.going >= r.min_going - 1e-6
            and (r.max_going is None or plan.going <= r.max_going + 1e-6),
            s,
        ),
        Finding(
            "stair width",
            plan.width,
            f">= {plan.min_width:g}" if plan.min_width else "no sourced minimum",
            plan.width >= plan.min_width - 1e-6 if plan.min_width else None,
            s,
        ),
        Finding(
            "stair landing",
            plan.landing,
            f">= {r.landing_depth(plan.width):g}",
            plan.landing >= r.landing_depth(plan.width) - 1e-6,
            s,
        ),
    ]
    if r.stride is not None:
        out.append(
            Finding(
                "stair 2R+G",
                plan.stride,
                _band(*r.stride),
                r.stride[0] - 1e-6 <= plan.stride <= r.stride[1] + 1e-6,
                s,
            )
        )
    if r.max_pitch is not None:
        out.append(
            Finding(
                "stair pitch",
                plan.pitch,
                f"<= {r.max_pitch:g} deg",
                plan.pitch <= r.max_pitch + 1e-6,
                s,
            )
        )
    if r.max_risers_per_flight is not None:
        m = max(plan.flights)
        out.append(
            Finding(
                "risers per flight",
                m,
                f"<= {r.max_risers_per_flight}",
                m <= r.max_risers_per_flight,
                s,
            )
        )
    if r.max_flight_rise is not None:
        fr = max(plan.flights) * plan.riser
        out.append(
            Finding(
                "flight rise",
                fr,
                f"<= {r.max_flight_rise:.0f}",
                fr <= r.max_flight_rise + 1e-6,
                s,
            )
        )
    if headroom is not None:
        out.append(
            Finding(
                "stair headroom",
                headroom,
                f">= {r.headroom:g}",
                headroom >= r.headroom - 1e-6,
                s,
            )
        )
    h = plan.handrail_height
    out.append(
        Finding(
            "handrail height",
            h,
            _band(*r.handrail) if r.handrail else "unknown (not sourced)",
            None if h is None else True,
            s,
        )
    )
    return out


__all__ = [
    "CEILINGS",
    "CLEAR_LOSS",
    "CODES",
    "CORRIDORS",
    "CodeError",
    "DEFAULT_CODE",
    "DIN_LEAVES",
    "DoorRule",
    "DoorSize",
    "Finding",
    "FlightPlan",
    "STAIRS",
    "StairRule",
    "UK_LEAVES",
    "US_LEAVES",
    "USES",
    "UnknownCodeValue",
    "check_stair",
    "door_rule",
    "door_size",
    "resolve_code",
    "resolve_use",
    "stair_rule",
    "stair_steps",
    "uk_internal_clear",
]

"""Lengths in, millimetres out: imperial and metric inputs both work.

Every library input that is a length goes through :func:`length`, so all of
these are the same 2032 mm::

    length(2032)          # a bare number is millimetres
    length("2032 mm")
    length("2.032 m")
    length("203.2cm")
    length("6'8\\"")       # feet and inches
    length("6 ft 8 in")
    length("80in")
    length('80"')
    length(ft(6, 8))       # helpers return millimetres

Fractions are accepted in inches (``"92-5/8\\""``, ``"3 1/2 in"``).
Areas print with :func:`m2` / :func:`sqft`; :func:`ft_in` formats a length
back to feet and inches. 1 in = 25.4 mm exactly (international inch, 1959).
"""

from __future__ import annotations

import math
import re
from fractions import Fraction
from typing import Any, Union

from .errors import InvalidDimension

__all__ = [
    "INCH",
    "FOOT",
    "SQFT",
    "ft",
    "inch",
    "length",
    "ft_in",
    "m2",
    "sqft",
    "pitch_ratio",
]

INCH = 25.4  # mm, exact
FOOT = 12.0 * INCH  # 304.8 mm
SQFT = FOOT * FOOT  # mm^2

Length = Union[int, float, str]

_METRIC = re.compile(r"^\s*([-+]?\d+(?:\.\d+)?)\s*(mm|cm|m)\s*$", re.I)
_NUM = r"(\d+(?:\.\d+)?(?:[\s-]+\d+/\d+)?|\d+/\d+)"
_FT_IN = re.compile(
    rf"^\s*(?:{_NUM}\s*(?:'|ft|feet|foot)\s*)?(?:{_NUM}\s*(?:\"|''|in|inch|inches)?\s*)?$",
    re.I,
)


def _frac(text: str) -> float:
    text = text.strip()
    parts = re.split(r"[\s-]+", text)
    return float(sum(Fraction(p) for p in parts if p))


def ft(feet: float = 0.0, inches: float = 0.0) -> float:
    """``ft(6, 8)`` -> 2032.0 mm."""
    return float(feet) * FOOT + float(inches) * INCH


def inch(inches: float) -> float:
    """``inch(3.5)`` -> 88.9 mm."""
    return float(inches) * INCH


def length(value: Any, name: str = "length") -> float:
    """A length in millimetres from a number (mm) or a string with units.

    Raises :class:`InvalidDimension` (naming ``name``) for anything else.
    """
    if isinstance(value, bool):
        raise InvalidDimension(f"{name}: {value!r} is not a length")
    if isinstance(value, (int, float)):
        v = float(value)
        if not math.isfinite(v):
            raise InvalidDimension(f"{name}: {value!r} is not a finite length")
        return v
    if not isinstance(value, str):
        raise InvalidDimension(
            f"{name}: expected a number (mm) or a string like '6\\'8\"' / '2.4 m', got {value!r}"
        )
    text = value.strip()
    m = _METRIC.match(text)
    if m:
        scale = {"mm": 1.0, "cm": 10.0, "m": 1000.0}[m.group(2).lower()]
        return float(m.group(1)) * scale
    try:
        return float(text)  # "2032" -> mm
    except ValueError:
        pass
    m = _FT_IN.match(text)
    has_unit = any(u in text.lower() for u in ("'", '"', "ft", "in", "feet", "foot"))
    if m and (m.group(1) or m.group(2)) and has_unit:
        feet = _frac(m.group(1)) if m.group(1) else 0.0
        inches = _frac(m.group(2)) if m.group(2) else 0.0
        if (
            m.group(1)
            and m.group(2) is None
            and not re.search(r"'|ft|feet|foot", text, re.I)
        ):
            raise InvalidDimension(f"{name}: cannot read {value!r}")
        return feet * FOOT + inches * INCH
    raise InvalidDimension(
        f"{name}: cannot read {value!r}; use mm (2032), '2.032 m', '6\\'8\"', '80 in'"
    )


def ft_in(mm: float, denominator: int = 8) -> str:
    """``ft_in(2032)`` -> ``6'-8"`` (to the nearest 1/``denominator`` inch)."""
    total = round(float(mm) / INCH * denominator) / denominator
    feet = int(total // 12)
    rest = total - feet * 12
    whole = int(rest)
    frac = Fraction(rest - whole).limit_denominator(denominator)
    inches = f"{whole}" + (f"-{frac.numerator}/{frac.denominator}" if frac else "")
    return f"{feet}'-{inches}\""


def m2(area_mm2: float) -> float:
    """mm² -> m²."""
    return float(area_mm2) / 1.0e6


def sqft(area_mm2: float) -> float:
    """mm² -> ft²."""
    return float(area_mm2) / SQFT


def pitch_ratio(pitch: Any) -> float:
    """Roof pitch as rise / run from ``"6:12"`` / ``"6/12"`` / ``"6 in 12"``,
    ``"30deg"`` / ``"30°"``, or a number (a ratio below 3, else degrees)."""
    if isinstance(pitch, bool):
        raise InvalidDimension(f"pitch: {pitch!r} is not a pitch")
    if isinstance(pitch, (int, float)):
        v = float(pitch)
        ratio = v if v < 3 else math.tan(math.radians(v))
    else:
        text = str(pitch).strip().lower()
        m = re.match(r"^(\d+(?:\.\d+)?)\s*(?::|/|in)\s*(\d+(?:\.\d+)?)$", text)
        d = re.match(r"^(\d+(?:\.\d+)?)\s*(?:deg|°|degrees)$", text)
        if m:
            ratio = float(m.group(1)) / float(m.group(2))
        elif d:
            ratio = math.tan(math.radians(float(d.group(1))))
        else:
            raise InvalidDimension(
                f"pitch: cannot read {pitch!r}; use '6:12', '30deg' or a rise/run ratio"
            )
    if not (0.0 < ratio < 3.0):
        raise InvalidDimension(
            f"pitch: {pitch!r} gives rise/run {ratio:.3f}, outside (0, 3)"
        )
    return ratio


_TEXT_KEYS = {
    "size",
    "openings",
    "spacing",
    "pitch",
    "x_spacings",
    "y_spacings",
    "levels",
    "holes",
}


def preset(**inputs: Any) -> dict:
    """A library configuration with imperial / metric strings turned into mm
    numbers (``preset(length="12'")`` -> ``{"length": 3657.6}``): number
    inputs reach a configurable as floats through the viewer and
    ``evaluate``, so presets store millimetres. Text inputs (size, openings,
    spacing, pitch...) are left as written."""
    out = {}
    for k, v in inputs.items():
        if isinstance(v, str) and k not in _TEXT_KEYS:
            try:
                v = round(length(v, k), 4)
            except InvalidDimension:
                pass
        out[k] = v
    return out

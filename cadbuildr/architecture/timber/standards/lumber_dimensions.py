from __future__ import annotations

from dataclasses import dataclass

INCH_TO_M = 0.0254


@dataclass(frozen=True)
class LumberDimension:
    nominal: str
    thickness_in: float
    depth_in: float

    @property
    def thickness_m(self) -> float:
        return self.thickness_in * INCH_TO_M

    @property
    def depth_m(self) -> float:
        return self.depth_in * INCH_TO_M

    @property
    def thickness_mm(self) -> float:
        return self.thickness_m * 1000.0

    @property
    def depth_mm(self) -> float:
        return self.depth_m * 1000.0

    @property
    def area_m2(self) -> float:
        return self.thickness_m * self.depth_m

    @property
    def iy_m4(self) -> float:
        # Strong axis (t·d³/12): bending in the depth direction, the analysis
        # ``iy`` convention for a member on edge.
        return (self.thickness_m * (self.depth_m**3)) / 12.0

    @property
    def iz_m4(self) -> float:
        # Weak axis (d·t³/12).
        return (self.depth_m * (self.thickness_m**3)) / 12.0

    def section_properties(self):
        """Section properties in mm (analysis ``SectionProperties``),
        thickness across (u), depth on edge (v)."""
        from cadbuildr.analysis.core.section_properties import rectangular_section

        return rectangular_section(self.thickness_mm, self.depth_mm, name=self.nominal)


def _metric(t_mm: float, d_mm: float) -> LumberDimension:
    return LumberDimension(
        f"{t_mm:g}x{d_mm:g}mm", thickness_in=t_mm / 25.4, depth_in=d_mm / 25.4
    )


# North American dressed sizes (in), then common European C24 sizes (mm).
_CATALOG: dict[str, LumberDimension] = {
    "1x4": LumberDimension("1x4", thickness_in=0.75, depth_in=3.5),
    "1x6": LumberDimension("1x6", thickness_in=0.75, depth_in=5.5),
    "2x3": LumberDimension("2x3", thickness_in=1.5, depth_in=2.5),
    "2x4": LumberDimension("2x4", thickness_in=1.5, depth_in=3.5),
    "2x6": LumberDimension("2x6", thickness_in=1.5, depth_in=5.5),
    "2x8": LumberDimension("2x8", thickness_in=1.5, depth_in=7.25),
    "2x10": LumberDimension("2x10", thickness_in=1.5, depth_in=9.25),
    "2x12": LumberDimension("2x12", thickness_in=1.5, depth_in=11.25),
    "2x14": LumberDimension("2x14", thickness_in=1.5, depth_in=13.25),
    "4x4": LumberDimension("4x4", thickness_in=3.5, depth_in=3.5),
    "4x6": LumberDimension("4x6", thickness_in=3.5, depth_in=5.5),
    "4x8": LumberDimension("4x8", thickness_in=3.5, depth_in=7.25),
    "6x6": LumberDimension("6x6", thickness_in=5.5, depth_in=5.5),
    "6x8": LumberDimension("6x8", thickness_in=5.5, depth_in=7.5),
    **{
        d.nominal: d
        for d in (
            _metric(45, 95),
            _metric(45, 145),
            _metric(45, 195),
            _metric(45, 220),
            _metric(45, 245),
            _metric(70, 70),
            _metric(95, 95),
        )
    },
}

# Public, ordered table (no aliases) for widgets: ``OneOf[LUMBER_SIZES]``.
LUMBER_SIZES: dict[str, LumberDimension] = _CATALOG

_ALIASES: dict[str, str] = {
    "38x89mm": "2x4",
    "38x140mm": "2x6",
    "38x184mm": "2x8",
    "38x235mm": "2x10",
    "38x286mm": "2x12",
    "89x89mm": "4x4",
    "140x140mm": "6x6",
}


def get_lumber_dimension(section_name: str) -> LumberDimension:
    normalized = section_name.strip().lower().replace(" ", "")
    key = normalized
    if key in _ALIASES:
        key = _ALIASES[key]
    if key in _CATALOG:
        return _CATALOG[key]
    # preserve common section variants that include tags, e.g. "2x10_joist"
    # (longest key first, so "2x14_beam" is not read as "2x1…").
    for catalog_key in sorted(_CATALOG, key=len, reverse=True):
        if normalized.startswith(catalog_key):
            return _CATALOG[catalog_key]
    raise KeyError(f"Unknown lumber section '{section_name}'")


def get_lumber_dimensions_catalog() -> dict[str, LumberDimension]:
    merged = dict(_CATALOG)
    for alias, key in _ALIASES.items():
        merged[alias] = _CATALOG[key]
    return merged

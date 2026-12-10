"""Structural timber for CADbuildr: lumber, glulam, sheathing, walls and checks.

Two layers:

- **CAD configurables** (``@part`` / ``@assembly``, millimetres, anchors):
  :class:`DimensionalLumber`, :class:`GlulamBeam`, :class:`SheathingSheet`,
  :class:`StudWall`. They need ``cadbuildr-foundation`` and are imported
  lazily, so the analysis layer works without it.
- **Analysis components** (SI, legacy API kept): :class:`Stud`,
  :class:`Joist`, :class:`Rafter`, :class:`Post`, :class:`WoodBeam`,
  :class:`SheathingPanel`, :class:`Holdown`, :class:`ShearWall`,
  :class:`FloorDiaphragm`, :class:`SimpleStudWall`, :class:`StickFramedHouse`.

Screening checks: :func:`span_check` (bending + deflection, FE cross-checked).
"""

from .assemblies.stick_framed_house import StickFramedHouse
from .assemblies.shear_wall import ShearWall
from .assemblies.floor_diaphragm import FloorDiaphragm
from .assemblies.simple_stud_wall import SimpleStudWall
from .checks import SpanCheck, StudCheck, span_check, stud_check
from .components.members import (
    Node,
    Stud,
    Joist,
    Rafter,
    Post,
    WoodBeam,
    BasicWoodElement,
)
from .components.sheathing import SheathingPanel
from .components.holdown import Holdown
from .standards import (
    LUMBER_SIZES,
    TIMBER_GRADES,
    LumberDimension,
    get_lumber_dimension,
    get_lumber_dimensions_catalog,
    timber_grade,
    timber_material,
)

LIBRARY_ID = "architecture.timber"
LIBRARY_NAME = "CADbuildr structural timber"
LIBRARY_TAB = "Timber"

# CAD configurables need cadbuildr-foundation: resolved on first access.
_LAZY = {
    "DimensionalLumber": ".parts",
    "GlulamBeam": ".parts",
    "SheathingSheet": ".parts",
    "StudWall": ".assemblies.stud_wall",
    "STUD_SPACINGS": ".assemblies.stud_wall",
    "Deck": ".assemblies.deck",
}


def __getattr__(name: str):
    if name in _LAZY:
        import importlib

        return getattr(importlib.import_module(_LAZY[name], __name__), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "BasicWoodElement",
    "DimensionalLumber",
    "FloorDiaphragm",
    "GlulamBeam",
    "Holdown",
    "Joist",
    "LUMBER_SIZES",
    "LumberDimension",
    "Node",
    "Post",
    "Rafter",
    "STUD_SPACINGS",
    "SheathingPanel",
    "SheathingSheet",
    "ShearWall",
    "SimpleStudWall",
    "SpanCheck",
    "StudCheck",
    "Deck",
    "StickFramedHouse",
    "Stud",
    "StudWall",
    "TIMBER_GRADES",
    "WoodBeam",
    "get_lumber_dimension",
    "get_lumber_dimensions_catalog",
    "span_check",
    "stud_check",
    "timber_grade",
    "timber_material",
]

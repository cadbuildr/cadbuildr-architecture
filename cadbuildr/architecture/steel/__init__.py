"""Structural steel for CADbuildr: sections, plates, frames and their analysis.

Two layers:

- **CAD configurables** (``@part`` / ``@assembly``, millimetres, anchors):
  :class:`RolledBeam` (IPE/HEA/HEB/W), :class:`HollowSection` (SHS/RHS),
  :class:`SteelPlate`, :class:`BasePlate`, :class:`PortalFrame` — each member
  follows the analysis member contract, so an assembly of them
  idealizes straight from the DAG (``PortalFrame.analysis_model()``).
- **Analysis components** (SI, legacy API kept): :class:`SteelBeam`,
  :class:`SteelColumn`, :class:`WBeam`, :class:`HSS`, :class:`Plate`,
  :class:`WeldedMomentConnection`, :class:`SteelFrame`,
  :class:`SimpleHBeamBridge` — dataclasses that write elements straight into
  an :class:`~cadbuildr.analysis.AnalysisModel`.
"""

from .assemblies.moment_frame import SteelFrame
from .assemblies.h_beam_bridge import BridgeGeometry, SimpleHBeamBridge
from .assemblies.portal_frame import PitchedPortalFrame, PortalFrame
from .connections import (
    BOLT_CLASSES,
    BoltGroup,
    ConnectionCheck,
    WeldLine,
    bolt_group_check,
    fillet_weld_check,
)
from .checks import CheckReport, SectionCheck, elastic_section_check
from .components.beams import SteelBeam, SteelColumn, WBeam, HSS
from .components.plate import Plate
from .components.connection import WeldedMomentConnection
from .components.h_beam_part import HBeamDimensions, SimpleHBeam, export_h_beam_stl
from .parts import BasePlate, HollowSection, RolledBeam, SteelPlate
from .standards import (
    HOLLOW_SECTIONS,
    I_SECTIONS,
    STEEL_GRADES,
    steel_material,
    steel_section,
)

LIBRARY_ID = "architecture.steel"
LIBRARY_NAME = "CADbuildr structural steel"
LIBRARY_TAB = "Steel"

__all__ = [
    "BOLT_CLASSES",
    "BasePlate",
    "BoltGroup",
    "ConnectionCheck",
    "PitchedPortalFrame",
    "WeldLine",
    "bolt_group_check",
    "fillet_weld_check",
    "BridgeGeometry",
    "CheckReport",
    "HBeamDimensions",
    "HOLLOW_SECTIONS",
    "HSS",
    "HollowSection",
    "I_SECTIONS",
    "Plate",
    "PortalFrame",
    "RolledBeam",
    "STEEL_GRADES",
    "SectionCheck",
    "SimpleHBeam",
    "SimpleHBeamBridge",
    "SteelBeam",
    "SteelColumn",
    "SteelFrame",
    "SteelPlate",
    "WBeam",
    "WeldedMomentConnection",
    "elastic_section_check",
    "export_h_beam_stl",
    "steel_material",
    "steel_section",
]

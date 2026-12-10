"""Wood domain assemblies."""

from .floor_diaphragm import FloorDiaphragm
from .shear_wall import ShearWall
from .simple_stud_wall import SimpleStudWall
from .stick_framed_house import StickFramedHouse

__all__ = [
    "FloorDiaphragm",
    "ShearWall",
    "SimpleStudWall",
    "StickFramedHouse",
]

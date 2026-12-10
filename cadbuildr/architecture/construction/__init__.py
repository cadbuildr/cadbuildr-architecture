"""Framed construction elements for cadbuildr.architecture.

This was the whole of cadbuildr-architecture 0.1.0 (the standalone repo). Since
0.2.0 it sits under the building-level API; most names are also re-exported
from cadbuildr.architecture.


Grids and levels (:mod:`.grid`), layered walls with a framed stud core and
hosted openings (:mod:`.walls`, :mod:`.framing`), doors and windows
(:mod:`.openings`), stairs (:mod:`.stairs`), slabs, footings, columns and
beams (:mod:`.structure`), floor decks (:mod:`.floors`), roofs
(:mod:`.roofs`), guards (:mod:`.guards`), rooms and floor plans
(:mod:`.rooms`) and a demo house (:mod:`.building`).

Everything is placed with ``ground`` / ``connect`` through the interfaces in
:mod:`.interfaces`; building-code checks (IRC R602, R311.7, R312, R310,
R304/R305, R403, R506, R802, R905; DIN 18065 / UK ADK options) run from
``__checks__`` and show in ``check()`` and ``show_dag(...)["checks"]``.
Every length input takes millimetres or a string with units
(``"6'8\\""``, ``"2.4 m"``): see :mod:`.units`.
"""

from . import interfaces  # noqa: F401,E402  (registers the mate rules)
from .building import DemoHouse  # noqa: E402
from .errors import (  # noqa: E402
    ArchitectureError,
    GridError,
    HeaderSizingError,
    InvalidDimension,
    LayoutError,
    OpeningError,
    RoofGeometryError,
    StairGeometryError,
    UnknownCode,
    UnknownSize,
)
from .floors import FloorDeck, Subfloor  # noqa: E402
from .framing import (
    FramedOpening,
    FramingMember,
    HeaderSpacer,
    StudFrame,
    stud_positions,
)  # noqa: E402
from .grid import Grid, GridDatum, Levels  # noqa: E402
from .guards import Guard, baluster_layout, guard_required  # noqa: E402
from .interfaces import (  # noqa: E402
    BeamEnd,
    FloorEdge,
    FloorSeat,
    FramingEnd,
    FramingSeat,
    GridNode,
    GridPoint,
    GuardFoot,
    HingeJamb,
    HingeLeaf,
    LayerInner,
    LayerOuter,
    OpeningUnit,
    PlateBearing,
    RoughOpening,
    SashRunner,
    SashTrack,
    StairFoot,
    StairHead,
    SupportBase,
    SupportTop,
    WallBase,
    WallEnd,
    WallFace,
    WallSeat,
    WallTop,
)
from .openings import (
    Door,
    DoorFrame,
    DoorLeaf,
    GlazingUnit,
    Sash,
    Window,
    WindowFrame,
    door_size,
    window_size,
)  # noqa: E402
from .roofs import (
    GableInfill,
    Rafter,
    Roof,
    RoofSheathing,
    rafter_profile,
)  # noqa: E402
from .rooms import FloorPlan, Room, gable_ceiling  # noqa: E402
from .stairs import (
    Handrail,
    Landing,
    Stair,
    StairFlight,
    StairLayout,
    Stringer,
    Tread,
    stair_layout,
)  # noqa: E402
from .standards import (  # noqa: E402
    DOOR_SIZES,
    GUARD_CODES,
    LUMBER,
    SECTIONS,
    STAIR_CODES,
    STUD_SPACINGS,
    WINDOW_SIZES,
    header_for,
    lumber,
    max_stud_spacing,
)
from .structure import (
    Beam,
    Column,
    PadFooting,
    PostAndBeamBay,
    Slab,
    StripFooting,
)  # noqa: E402
from .units import (
    FOOT,
    INCH,
    ft,
    ft_in,
    inch,
    length,
    pitch_ratio,
    preset,
)  # noqa: E402
from .walls import (
    WALL_TYPES,
    Opening,
    Wall,
    WallLayer,
    WallLayerSlab,
    wall_type,
)  # noqa: E402

__all__ = [name for name in dir() if not name.startswith("_")]

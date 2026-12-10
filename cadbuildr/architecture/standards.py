"""Named defaults for buildings, with their sources. Millimetres throughout.

``[Sn]`` keys point at the published sources in ``SOURCES.md``. Code limits (stairs, door clear
widths, corridors, ceilings) live per jurisdiction in ``codes.py``.

Nothing in the library uses a bare number for a building dimension: every
default below has a name and a reason, so a model can be checked against
the code or standard it claims.
"""

from __future__ import annotations

# --- walls and slabs ------------------------------------------------------- #
# insulated masonry / timber-frame external wall, typical EU new build
EXTERIOR_WALL = 300.0
INTERIOR_WALL = 100.0  # stud partition: 70 mm stud + 2 x 12.5 mm plasterboard, rounded
# reinforced-concrete floor slab, span ~5 m: L/25..L/30 one-way rule of thumb [S106]
FLOOR_SLAB = 200.0
STOREY_HEIGHT = 2700.0  # floor-to-floor; leaves 2.5 m clear under a 200 mm slab
ROOF_THICKNESS = 250.0  # rafter + insulation + covering, measured square to the slope
EAVES_OVERHANG = 400.0
# Rafter underside above the wall plate, at the outer wall face: a birdsmouth
# cut no deeper than 1/3 of a ~225 mm rafter leaves ~150 mm of heel over the
# plate. The gap under the slope is closed by the eaves band of the infill.
ROOF_HEEL = 150.0
# Window / door head to the eave soffit (lowest point of the roof underside):
# room for a lintel and head flashing, and the eave does not hide the head.
EAVE_HEAD_CLEARANCE = 150.0

# --- doors and windows ----------------------------------------------------- #
# A door opening is the wall hole; the frame (FRAME_WIDTH a side) and the
# leaf gaps sit inside it, so the hole is bigger than the leaf and the leaf
# bigger than the clear width the codes measure.
FRAME_WIDTH = 60.0  # visible frame face, each jamb and the head
DOOR_GAP = 3.0  # leaf to frame, each side: DIN 18101 2.5..6.5 mm [S13]
DOOR_UNDERCUT = 10.0  # leaf bottom above the floor (threshold gap)
# Default leaf when no code is given: US exterior 36 x 80 in [S14], clear
# 863 mm (leaf - codes.CLEAR_LOSS) >= the IBC 1010.1.1 32 in (813) egress
# minimum [S5]. A Building sizes its doors from its code= instead.
DOOR_LEAF_WIDTH = 36 * 25.4
DOOR_LEAF_HEIGHT = 80 * 25.4
DOOR_WIDTH = DOOR_LEAF_WIDTH + 2 * (FRAME_WIDTH + DOOR_GAP)  # wall hole
DOOR_HEIGHT = DOOR_LEAF_HEIGHT + DOOR_UNDERCUT + DOOR_GAP + FRAME_WIDTH
WINDOW_WIDTH = 1200.0
WINDOW_HEIGHT = 1200.0
# sill 900: above the 800 mm ADK opening-window guard [S2] and under the
# 44 in (1118) IRC R310 egress sill [S8]
WINDOW_SILL = 900.0
FRAME_DEPTH = 70.0  # window / door frame depth
GLASS = 24.0  # double glazing unit, 4-16-4
DOOR_LEAF = 40.0

# --- stairs ----------------------------------------------------------------- #
# Riser / going / landing / handrail limits are per jurisdiction x use in
# codes.py. STAIR_WIDTH is the design width, raised to the code
# minimum when the code asks for more (UK general access 1200 [S2]).
STAIR_WIDTH = 1000.0
STAIR_WAIST = 150.0  # concrete waist under the nosing line
# Viewer geometry for rails and guards (sizes are not code values; heights are).
HANDRAIL_SECTION = 40.0
HANDRAIL_INSET = 50.0  # rail centre in from the flight edge
GUARD_PANEL = 20.0  # solid (glass) guard infill: no sphere passes [S2][S6]
# Common corridor / landing passage: passes IBC Table 1020.2 44 in (1118)
# [S5] and ADM vol 2 1200 [S4].
CORRIDOR_WIDTH = 1200.0

# --- roofs ------------------------------------------------------------------- #
# Default gable pitch: the UK plain clay / concrete tile minimum, 35 deg
# [S112][S113] (also above IRC tile 2.5:12 and shingles 4:12 [S110]).
GABLE_PITCH = 35.0

# --- containers -------------------------------------------------------------- #
# ISO 668 series 1 freight containers, external dimensions [S20].
ISO_20FT = dict(length=6058.0, width=2438.0, height=2591.0)
ISO_40FT = dict(length=12192.0, width=2438.0, height=2591.0)
CONTAINER_WALL = 100.0  # 1.6 mm corrugated steel + 75 mm spray-foam + lining, rounded

# --- colours (viewer only) ----------------------------------------------------- #
CONCRETE = "#b9b6ae"
PLASTER = "#ece8df"
ROOF_TILE = "#9c4a3a"
METAL_ROOF = "#5d6670"
TIMBER = "#a4774b"
GLAZING = "#9cc7e0"
FRAME = "#3d4248"
CONTAINER_STEEL = "#c8562f"

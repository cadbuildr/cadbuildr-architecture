"""Two-storey gable house to UK rules.

10 x 8 m, 2.7 m floor-to-floor, ``code="UK", use="house"``. The roof is
pitched at 35 deg, the minimum for plain clay / concrete tiles [S112]. The
private stair follows Approved Document K [S2]: 13 risers of 207.7 mm
(<= 220) on a 231 mm going, the shortest that keeps the pitch at the 42 deg
maximum (2R + G = 646, inside 550..700), a handrail at 950 mm and a 900 mm
guard round the stair well upstairs. The front door is sized for the 850 mm
M4(2) clear width [S3]; the room doors are 826 mm leaves (775 mm clear, >=
750 off a 1200 corridor) [S3]. Prints the code check and writes both floor
plans as SVG to the temp folder.

Run: python gable_house.py  (or Play in the CADbuildr Prototype)
"""

import tempfile
from pathlib import Path

from cadbuildr.foundation import show
from cadbuildr.architecture import Building, Opening

ROOF_PITCH = 35.0  # deg, UK plain-tile minimum [S112]
# the stair takes the west 1.3 m; the main / second room party wall lands
# ~6.3 m along the south facade (north offsets run from the east end)
SOUTH = [Opening.door(2500, "south")] + [
    Opening.window(x, "south") for x in (4500, 8000)
]
NORTH = [Opening.window(x, "north") for x in (2000, 5000, 7000)]

house = Building(
    width=10000,
    depth=8000,
    storeys=2,
    roof="gable",
    pitch=ROOF_PITCH,
    rooms=[("Main room", 32.0), ("Second room", 22.0)],
    corridor=False,
    openings=SOUTH + NORTH,
    code="UK",
    use="house",
    name="gable_house",
)
print(*house.check(), sep="\n")
tmp = Path(tempfile.gettempdir())
for k in (0, 1):
    (tmp / f"gable_house_storey_{k}.svg").write_text(
        house.floor_plan_svg(k, title="Gable house")
    )
print(f"ridge {house.height:.0f} mm above the ground slab, plans in {tmp}")
show(house)

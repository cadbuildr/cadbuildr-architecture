"""Two-storey hipped house in UK cavity wall.

Asked 10 x 8 m; the ``uk_cavity`` stack (102.5 brick + 100 cavity + 100
block = 302.5 mm [S90][S91]) rounds the footprint up to the 225 mm brick
module [S87][S88]: 10125 x 8100. The hip roof is plain tile at 35 deg,
the UK minimum for plain tiles [S112]; ``check()`` reports the covering,
the module snap and the stair. The plan draws the brick / cavity / block
joints in the cut walls.

Run: python hip_house_cavity_wall.py  (or Play in the CADbuildr Prototype)
"""

import tempfile
from pathlib import Path

from cadbuildr.foundation import show
from cadbuildr.architecture import Building

house = Building(
    width=10000,
    depth=8000,
    storeys=2,
    roof="hip",
    covering="plain_tile",
    wall_stack="uk_cavity",
    code="UK",
    name="cavity_house",
)

if __name__ == "__main__":
    for f in house.check():
        print(f)
    out = Path(tempfile.gettempdir()) / "hip_house_cavity_wall_plan_0.svg"
    out.write_text(house.floor_plan_svg(0))
    print("plan:", out)
    show(house)

"""Single-storey house with a skillion (mono-pitch) roof.

12 x 8 m, 300 mm walls, roof rising 8 deg from the south eaves to the north,
living room, two bedrooms and a bathroom from a room program, a front door
and windows on the south facade, a north window in each bedroom and the
living room. Built to the IRC (``code="IRC"``, a US one-family house): the
front door is the US 36 x 80 in exterior leaf and the room doors the
30 x 80 in passage leaf [S14]; 2.5 m clear passes IRC R305 7 ft [S7].
Prints the code check.
Writes the 1:100 floor plan as SVG to the temp folder.

Run: python skillion_house.py  (or Play in the CADbuildr Prototype)
"""

import tempfile
from pathlib import Path

from cadbuildr.foundation import show
from cadbuildr.architecture import Building, Opening

# deg; standing-seam metal is allowed from 1/4:12 (1.2 deg), IRC R905 [S110][S111]
ROOF_PITCH = 8.0

house = Building(
    width=12000,
    depth=8000,
    storeys=1,
    roof="skillion",
    pitch=ROOF_PITCH,
    rooms=[("Living", 38.0), ("Bedroom 1", 14.0), ("Bedroom 2", 12.0), ("Bath", 7.0)],
    openings=[
        Opening.door(2200, "south"),
        Opening.window(4000, "south", width=1800),
        Opening.window(7600, "south"),
        Opening.window(9800, "south"),
        Opening.window(11000, "south", width=600, height=600, sill=1500),
        Opening.window(
            2400, "north"
        ),  # bedroom 2 (north offsets run from the east end)
        Opening.window(4600, "north"),  # bedroom 1
        Opening.window(8000, "north"),  # living
    ],
    code="IRC",
    name="skillion_house",
)
print(*house.check(), sep="\n")
out = Path(tempfile.gettempdir()) / "skillion_house_plan.svg"
out.write_text(house.floor_plan_svg(0, title="Skillion-roof house"))
print(f"roof high side {house.roof.high_side:.0f} mm above the walls, plan: {out}")
show(house)

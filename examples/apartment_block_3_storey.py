"""Three-storey apartment block to UK rules: a 1b2p and a 2b4p flat per floor.

20 x 10 m, 2.7 m floor-to-floor, flat roof, ``code="UK", use="flats"``.
``units=["1b2p", "2b4p"]`` are NDSS Table 1 dwelling types [S1]: each
expands into a living / kitchen, double bedrooms (>= 11.5 m2, the first
>= 2.75 m wide, the next >= 2.55 m), an accessible bathroom (1500 mm
turning circle, ADM [S3][S4]), built-in storage (1.5 / 2.0 m2) and a hall,
and ``check()`` reports each flat's GIA against the 50 / 70 m2 minimums.
The common stair follows Approved Document K general access [S2]: 16
risers of 168.75 mm in an 8 + 8 dog-leg, 1200 mm flights and landings,
handrails both sides and 1100 mm guards round the well. Every flat's front
door (850 mm clear, ADM M4(2) [S3]) opens off the corridor along the north
wall; the default openings put the street door in the landing passage and
a window in every living room and bedroom. Prints the code check and
writes the ground and first floor plans as SVG to the temp folder.

Run: python apartment_block_3_storey.py  (or Play in the CADbuildr Prototype)
"""

import tempfile
from pathlib import Path

from cadbuildr.foundation import show
from cadbuildr.architecture import Building

block = Building(
    width=20000,
    depth=10000,
    storeys=3,
    roof="flat",
    units=["1b2p", "2b4p"],
    code="UK",
    use="flats",
    name="apartment_block",
)
print(*block.check(), sep="\n")
for u in block.units:
    rooms = ", ".join(f"{r.name} {r.area_m2:.1f}" for r in u.rooms)
    print(f"{u.label} {u.unit.name}: {u.gia:.1f} m2 GIA ({rooms})")
tmp = Path(tempfile.gettempdir())
for k in (0, 1):
    (tmp / f"apartment_block_storey_{k}.svg").write_text(
        block.floor_plan_svg(k, title="3-storey apartment block")
    )
print(f"{block.storeys} storeys, {block.height:.0f} mm high, plans in {tmp}")
show(block)

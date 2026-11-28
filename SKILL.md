---
name: cadbuildr-architecture
description: Model buildings with cadbuildr.architecture. It covers building grids and levels, layered walls (real layer thicknesses) with an IRC R602 stud frame (studs at 16"/24" o.c., king/jack studs, R602.7 headers, sills, cripples), hosted doors (US pre-hung, DIN 18101) and windows (casement, awning, hopper, single-hung, sliding, fixed), stairs (straight/L/U by 2R+G, IRC R311.7 / DIN 18065 / UK ADK checks), slabs and footings, columns and beams on a grid, floor decks, gable/hip/shed roofs, guards (IRC R312), rooms and floor plans (R304/R305/R310 egress), and a demo house. Every element is placed with connect.
---

# cadbuildr-architecture

Use it for anything **building-scale**: walls, framing, doors, windows,
stairs, slabs, roofs, railings, rooms. Never draw a wall as a box, never
place studs or rafters by coordinates, and never guess a riser height. The
library lays out the members, sizes them from cited tables, and connects
them. `check()` lists every code issue. It needs `cadbuildr-foundation`.

```python
from cadbuildr.foundation import show
from cadbuildr.architecture import DemoHouse

house = DemoHouse()                       # slab, 6 walls, door, windows, loft, stair, roof
print(house.report()["rooms"])            # area / volume schedule
print([i for i in house.check() if i["severity"] == "error"])   # [] = code clean
show(house)
```

Lengths are mm **or strings with units** in Python calls: `"12'"`, `'6\'8"'`,
`'92-5/8"'`, `"2.4 m"`. Library configurations and `evaluate` inputs are mm
numbers (`preset(length="12'")` converts them).

## Walls: layers, framing, openings

```python
from cadbuildr.architecture import Wall, Opening, WallLayer, WALL_TYPES

w = Wall(length="16'", wall_type="Exterior 2x6", openings="door:2':3'0\" x 6'8\";window:9':4040@3'")
w.thickness            # 182.8 = siding 19 + OSB 11.1 + 2x6 140 + gypsum 12.7
w.stud_frame.counts()  # {'stud':.., 'king':.., 'jack':.., 'header':.., 'sill':.., 'cripple':..}
w.stud_frame.openings[0].header_size   # e.g. '2-2x10' from IRC R602.7(1)
w.units                # the hosted Door / Window (already connected to their openings)
w.layer_report()       # per-layer thickness, material, volume (holes deducted)

Wall(3000, 2400, opening_list=[Opening("window", 1000, "3050", sill=600, operation="casement", egress=True)])
Wall(3000, 2400, layers=[WallLayer("render", 20, "plaster", "cladding"), WallLayer("CMU", 194, "concrete", "structure")])
```

Wall types: `Exterior 2x4`, `Exterior 2x6`, `Interior 2x4`, `Masonry cavity (EN)`,
`CMU 8in`. Framing options are `spacing='16" o.c.' | '24" o.c.' | '400 mm' | '600 mm'`,
`supports="roof" | "1 floor" | "2 floors" | "nonbearing"` (the IRC R602.3(5)
check) and `header_style="fill" | "lightest"`. A window too tall for its
header raises `OpeningError`, and so does an opening that overlaps another or
runs past the end studs.

**Joins**: create junctions **before** placing a wall (they are anchors of the
sub-assembly):

```python
from cadbuildr.foundation import Assembly
a, b = Wall(6000), Wall(4000)
j = a.junction(6000 - b.thickness / 2)        # L corner on A's interior face ("exterior" side too)
asm = Assembly(); asm.ground(a)
asm.connect(b.interface("start"), j)          # B runs +Y from A's end, flush outside
```

Walls also expose `base` (onto `Slab.wall_seat`), `start` / `end` (`WallEnd`), `top`
(`WallTop`, for roofs / decks) and `opening_<k>`. Walk the exterior walls
counter-clockwise: interior is +Y of each wall.

## Doors and windows

```python
from cadbuildr.architecture import Door, Window
Door("3'0\" x 6'8\"", wall_thickness=182.8, exterior=True, handing="LH", open_angle=60, egress=True)
Door("DIN 885x2010", 175)                      # rebated leaf, Zargenfalzmaß 841
Window("3050", "casement", egress=True).net_clear_opening()   # (w, h, mm²) per IRC R310
Window("1010x1260", "casement", swing="in", wall_thickness=365)   # tilt-turn
Window("3050", "single-hung", open=0.5); Window("4040", "sliding", open=1); Window("2030", "awning", open=30)
```

Handing follows BHMA, seen from outside: LH / RH swing away from you,
LHR / RHR swing toward you. Egress checks fire only with `egress=True`.

## Stairs

```python
from cadbuildr.architecture import Stair, StairFlight, stair_layout
stair_layout(2720)                       # 14 risers x 194.3, going 254 (IRC)
stair_layout(2750, "DIN 18065")          # 2R+G in 590..650
Stair(3000, "L", turn="left"); Stair(4000, "U", turn="right", code="UK ADK")
f = StairFlight(2720, floor_thickness=254)   # opening_length defaults to what headroom needs
f.required_opening_length(); f.headroom()
```

`foot` (StairFoot) goes onto `Slab.floor_seat(...)` / a landing. `head`
(StairHead) goes onto an upper floor's `floor_edge(...)`: the connect closes a
loop, so a stair that misses its floor raises.

## Structure, floors, roofs, guards

```python
from cadbuildr.architecture import Slab, PadFooting, Column, Beam, PostAndBeamBay, FloorDeck, Roof, Guard
Slab(8000, 6000, thickness=102, edge_width=305, edge_depth=457)   # seats: wall_seat(), floor_seat()
PostAndBeamBay("6000,6000", "5000", column="W8x31", beam="W12x26")  # pads + columns + beams on a grid
Column("HSS4x4x1/4", 2700); Beam("3-2x10", span="12'", bearing=140)
FloorDeck(3514, 5200, "2x10")            # bearing(), floor_seat(), floor_edge() before placing
Roof("gable", 8000, 5940, "12:12", "2x8", '16" o.c.', seat=60)   # front / back onto wall tops
Roof("hip", 12000, 8000, "5:12"); Roof("shed", 6000, 4000, "3:12", covering="metal panels")
Guard("12'", '36"')                       # 4x4 posts, 2x2 balusters, gaps < 102 mm sphere
```

## Rooms

```python
from cadbuildr.architecture import Room, FloorPlan, gable_ceiling
r = Room.rect("Bedroom", 0, 0, "12'", "10'", use="bedroom", ceiling="8'", windows=[...])
r.area, r.volume, r.counted_area, r.issues()     # R304 / R305 / R310
```

## Gotchas

- Add junctions, slab seats, deck bearings and edges **before** placing the
  wall, slab or deck. An anchor added to a placed sub-assembly does not chain.
- Members are drawn in their assembly frame: inspect positions with
  `tf_in_component(anchor.frame, assembly)`.
- `ArchPart.volume` / `.box` / `.mass` / `__bom__()` are exact for the solids built.
- Code issues are checks, not errors: a non-compliant design builds and `check()` explains.

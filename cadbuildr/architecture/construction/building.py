"""A demo house: one storey, three rooms, a loft, a stair, a gable roof.

:class:`DemoHouse` assembles the library end to end, every element placed
with ``connect``:

* a :class:`~.grid.GridDatum` (axes A-C x 1-2) and a slab-on-grade with a
  thickened edge, grounded;
* four ``Exterior 2x6`` walls on slab seats, joined at the corners (the
  butt joins close loops, so a wrong length fails), two ``Interior 2x4``
  partitions joined at T junctions;
* an exterior egress door, living-room windows, an egress casement in the
  bedroom, a bath awning, interior doors - each hosted in its wall;
* a loft :class:`~.floors.FloorDeck` (2x10 @ 16") bearing on the partition
  and the end wall, a straight :class:`~.stairs.Stair` from the slab to the
  loft edge, loft-edge :class:`~.guards.Guard` segments either side of it;
* a 12:12 gable :class:`~.roofs.Roof` (2x8 @ 16") bearing on the front
  and back walls;
* a :class:`~.rooms.FloorPlan` (living, bedroom, bath, loft) with the area /
  volume schedule and the IRC room and egress checks in ``check()``.

House frame (mm): X along the front, Y to the back, Z up from the slab top;
the footprint is ``length`` x ``depth`` to the outside of the siding.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List

from cadbuildr.foundation import Assembly
from cadbuildr.foundation.library import Num
from cadbuildr.architecture._library import assembly  # ids architecture.<sub>:<Class>

from .errors import LayoutError
from .floors import FloorDeck
from .grid import Grid, GridDatum
from .guards import Guard
from .roofs import Roof
from .rooms import FloorPlan, Room, gable_ceiling
from .stairs import Stair
from .structure import Slab
from .walls import Opening, Wall, WALL_TYPES
from .units import length as mm, pitch_ratio, preset

__all__ = ["DemoHouse"]


@assembly(
    category="Architecture/Buildings",
    name="Demo house",
    configurations={
        "8 x 6 m, loft": preset(length=8000, depth=6000),
        "28' x 22', loft": preset(length="28'", depth="22'"),
    },
)
class DemoHouse(Assembly):
    """One-storey house with living room, bedroom, bath and a loft over them.

    Args:
        length: outside length along the front (X).
        depth: outside depth (Y).
        partition_x: centre line of the living / bedroom partition.
        bath_y: front face of the bedroom / bath partition.
        pitch: roof pitch.
    """

    def __init__(
        self,
        length: Num(min=7000, max=14000, unit="mm") = 8000,
        depth: Num(min=5500, max=9000, unit="mm") = 6000,
        partition_x: Num(min=3500, max=9000, unit="mm") = 4500,
        bath_y: Num(min=2800, max=5000, unit="mm") = 3400,
        pitch: str = "12:12",
    ):
        X, Y = mm(length, "length"), mm(depth, "depth")
        px, by = mm(partition_x, "partition_x"), mm(bath_y, "bath_y")
        ext, inn = "Exterior 2x6", "Interior 2x4"
        T = sum(l.thickness for l in WALL_TYPES[ext])
        Ti = sum(l.thickness for l in WALL_TYPES[inn])
        clad = 19.0 + 11.1  # siding + OSB: framing face depth of the exterior walls
        if px - Ti / 2 < T + 3000 or X - T - (px + Ti / 2) < 2500:
            raise LayoutError(
                "DemoHouse: partition leaves a room under 3 m (living) / 2.5 m (bedroom)"
            )
        H = 2467.0  # 92-5/8" studs + 3 plates
        # --- grid + slab -------------------------------------------------------
        datum = GridDatum(grid=Grid({"A": 0.0, "B": px, "C": X}, {"1": 0.0, "2": Y}))
        self.ground(datum)
        slab = Slab(X, Y, thickness=101.6, edge_width=304.8, edge_depth=457.2)
        from .interfaces import GridPoint
        from cadbuildr.foundation import make_anchor

        g = slab.add_anchor(
            make_anchor("grid", (0.0, 0.0, 0.0), z_axis=(0, 0, -1), x_axis=(1, 0, 0))
        )
        slab.add_interface(GridPoint(element="slab"), g)
        seats = {
            "A": slab.wall_seat(0.0, 0.0, 0.0, name="seat_A"),
            "B": slab.wall_seat(X, T, 90.0, name="seat_B"),
            "C": slab.wall_seat(X, Y, 180.0, name="seat_C"),
            "D": slab.wall_seat(0.0, Y - T, 270.0, name="seat_D"),
            "E": slab.wall_seat(px + Ti / 2, T, 90.0, name="seat_E"),
            "F": slab.wall_seat(px + Ti / 2, by, 0.0, name="seat_F"),
        }
        self.connect(slab.interface("grid"), datum.interface("A1"))
        # --- walls ---------------------------------------------------------------
        side = Y - 2 * T
        A = Wall(
            X,
            H,
            ext,
            building_width=Y,
            opening_list=[
                Opening("door", 1000.0, "3'0\" x 6'8\"", handing="LH", egress=True),
                Opening("window", 2400.0, "4040", sill=762.0),
                Opening(
                    "window",
                    px + 1100.0,
                    "3050",
                    sill=610.0,
                    operation="casement",
                    egress=True,
                ),
            ],
        )
        C = Wall(
            X,
            H,
            ext,
            building_width=Y,
            opening_list=[
                Opening("window", 1200.0, "2030", sill=1219.2, operation="awning"),
            ],
        )
        B = Wall(side, H, ext, building_width=Y, supports="nonbearing")
        D = Wall(
            side,
            H,
            ext,
            building_width=Y,
            supports="nonbearing",
            opening_list=[
                Opening("window", 2000.0, "3040", sill=762.0, operation="single-hung"),
            ],
        )
        E = Wall(
            side,
            H,
            inn,
            building_width=Y,
            supports="1 floor",
            exterior=False,
            opening_list=[
                Opening("door", 400.0, "2'8\" x 6'8\"", handing="RH"),
                Opening("door", by + Ti + 300.0 - T, "2'6\" x 6'8\"", handing="LH"),
            ],
        )
        F = Wall(X - T - (px + Ti / 2), H, inn, supports="nonbearing", exterior=False)
        # junctions (anchors of each wall: add before placing)
        jA_B, jA_D, jA_E = A.junction(X - T / 2), A.junction(T / 2), A.junction(px)
        jC_B, jC_D, jC_E = C.junction(T / 2), C.junction(X - T / 2), C.junction(X - px)
        jE_F = E.junction(by + Ti / 2 - T, side="exterior")
        jB_F = B.junction(by + Ti / 2 - T)
        for w, k in ((A, "A"), (B, "B"), (C, "C"), (D, "D"), (E, "E"), (F, "F")):
            self.connect(w.interface("base"), seats[k])
        self.connect(B.interface("start"), jA_B)  # loops: the corners must meet
        self.connect(B.interface("end"), jC_B)
        self.connect(D.interface("start"), jC_D)
        self.connect(D.interface("end"), jA_D)
        self.connect(E.interface("start"), jA_E)
        self.connect(E.interface("end"), jC_E)
        self.connect(F.interface("start"), jE_F)
        self.connect(F.interface("end"), jB_F)
        # --- loft deck on the partition E and the end wall B -------------------
        e_plate_x0 = px + Ti / 2 - 12.7 - 89.0  # E's top plate, living-room side
        b_plate_x1 = X - clad  # B's top plate, outside edge
        rise = 1.0 * pitch_ratio(pitch)
        y0d, y1d = 400.0, Y - 400.0  # clear of the rafters near the eaves
        deck = FloorDeck(b_plate_x1 - e_plate_x0, y1d - y0d, "2x10", '16" o.c.')
        # E's WallTop: at E's start (world x = E's +X face - its gypsum), running +Y
        bearing = deck.bearing(
            px + Ti / 2 - 12.7 - e_plate_x0, T - y0d, along=(0.0, 1.0), name="on_E"
        )
        z_floor = H + deck.depth
        # stair: centred under the ridge, head at the loft edge (E's living face)
        sw = 914.4
        sy0 = Y / 2 - sw / 2
        edge_x = px - Ti / 2  # gypsum face of E on the living side
        stair = Stair(
            z_floor,
            "straight",
            width=sw,
            handrail="both",
            floor_thickness=0.0,
            opening_length=1e6,
        )
        x_top = (stair.layout.risers - 1) * stair.layout.going
        edge = deck.floor_edge(
            edge_x - e_plate_x0,
            sy0 - y0d,
            toward=(-1.0, 0.0),
            elevation=round(z_floor, 3),
            name="stair_edge",
        )
        # loft-edge guards either side of the stair (seats on the deck first)
        guard_spans = [
            (ga, gb) for ga, gb in ((y0d, sy0), (sy0 + sw, y1d)) if gb - ga >= 400
        ]
        # the guard's Y (0..89) turns to world -X when it runs along +Y: start 89 in
        guard_seats = [
            deck.floor_seat(89.0, ga - y0d, along=(0.0, 1.0)) for ga, _ in guard_spans
        ]
        self.connect(bearing, E.interface("top"))
        foot = slab.floor_seat(edge_x - x_top, sy0, 0.0, name="stair_foot")
        self.connect(stair.interface("foot"), foot)
        self.connect(
            stair.interface("head"), edge
        )  # loop: the stair must reach the loft
        guards: List[Guard] = []
        for (ga, gb), seat in zip(guard_spans, guard_seats):
            gd = Guard(gb - ga, 914.4)
            self.connect(gd.interface("foot"), seat)
            guards.append(gd)
        # --- roof --------------------------------------------------------------
        roof = Roof(
            "gable",
            X,
            Y - 2 * clad,
            pitch,
            "2x8",
            '16" o.c.',
            eave=305,
            rake=305,
            seat=60,
            clad=clad,
        )
        self.connect(roof.interface("front"), A.interface("top"))
        self.connect(
            roof.interface("back"), C.interface("top")
        )  # loop: span = wall distance
        # --- rooms ---------------------------------------------------------------
        t = pitch_ratio(pitch)
        eave_y0, eave_y1 = (
            clad + 60.0,
            Y - clad - 60.0,
        )  # rafter underside crosses the plate top here
        vault = gable_ceiling(eave_y0, eave_y1, H, t, floor=0.0)
        plan = FloorPlan()
        living = plan.add(
            Room.rect(
                "Living",
                T,
                T,
                px - Ti / 2,
                Y - T,
                use="living",
                ceiling=vault,
                windows=[A.units[1], D.units[0]],
                doors=[A.units[0]],
            )
        )
        bedroom = plan.add(
            Room.rect(
                "Bedroom",
                px + Ti / 2,
                T,
                X - T,
                by,
                use="bedroom",
                ceiling=H,
                windows=[A.units[2]],
                doors=[E.units[0]],
            )
        )
        bath = plan.add(
            Room.rect(
                "Bath",
                px + Ti / 2,
                by + Ti,
                X - T,
                Y - T,
                use="bath",
                ceiling=H,
                windows=list(C.units),
                doors=[E.units[1]],
            )
        )
        loft = plan.add(
            Room.rect(
                "Loft",
                e_plate_x0,
                y0d,
                X - T,
                y1d,
                use="loft",
                elevation=z_floor,
                ceiling=gable_ceiling(eave_y0, eave_y1, H, t, floor=z_floor),
            )
        )
        object.__setattr__(
            self, "walls", {"A": A, "B": B, "C": C, "D": D, "E": E, "F": F}
        )
        object.__setattr__(self, "slab", slab)
        object.__setattr__(self, "deck", deck)
        object.__setattr__(self, "stair", stair)
        object.__setattr__(self, "guards", guards)
        object.__setattr__(self, "roof", roof)
        object.__setattr__(self, "plan", plan)
        object.__setattr__(self, "grid", datum.grid)
        object.__setattr__(self, "loft_elevation", z_floor)

    def report(self) -> Dict[str, Any]:
        """Room schedule, wall areas, lumber and concrete quantities."""
        lumber_m3 = 0.0
        for w in self.walls.values():
            if w.stud_frame is not None:
                lumber_m3 += w.stud_frame.lumber_volume / 1e9
        lumber_m3 += sum(r.volume for r in self.roof.rafters) / 1e9
        lumber_m3 += sum(j.volume for j in self.deck.joists) / 1e9
        return {
            **self.plan.schedule(),
            "loft_elevation_mm": round(self.loft_elevation, 1),
            "stair": {
                "risers": self.stair.layout.risers,
                "riser_mm": round(self.stair.layout.riser, 1),
                "going_mm": self.stair.layout.going,
            },
            "roof": {
                "rafters": self.roof.counts(),
                "ridge": self.roof.ridge_section,
                "rise_mm": round(self.roof.rise, 0),
            },
            "concrete_m3": round(self.slab.volume / 1e9, 3),
            "framing_lumber_m3": round(lumber_m3, 3),
            "walls": {
                k: {
                    "length_mm": round(w.length, 1),
                    "net_area_m2": round(w.area() / 1e6, 2),
                    "openings": len(w.units),
                }
                for k, w in self.walls.items()
            },
        }

    def __checks__(self):
        return self.plan.issues()

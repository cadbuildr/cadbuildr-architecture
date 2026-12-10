"""cadbuildr-architecture: walls, stairs, roofs, stacking and plans."""

import math
import xml.etree.ElementTree as ET

import pytest

from cadbuildr.architecture import (
    ArchitectureError,
    Building,
    Opening,
    Stair,
    Wall,
    layout_rooms,
    stair_steps,
)
from cadbuildr.architecture import standards as std


def test_stair_follows_the_code_profile():
    # default profile: IBC dwelling-unit exception, R <= 197, G >= 254 [S5]
    fp = stair_steps(2700)
    assert fp.risers == math.ceil(2700 / 197) and fp.riser <= 197
    assert fp.going >= 254
    s = Stair(rise=2700)
    assert s.run == pytest.approx((fp.risers - 1) * fp.going)


def test_wall_rejects_bad_openings():
    with pytest.raises(ArchitectureError, match="does not fit"):
        Wall(2000, openings=[Opening.window(1900)])
    with pytest.raises(ArchitectureError, match="overlaps"):
        Wall(5000, openings=[Opening.window(2000), Opening.window(2500)])


def test_rooms_fill_the_strip_in_proportion():
    xs, rooms = layout_rooms(0, 10100, 0, 5000, [("A", 30), ("B", 15)], 100)
    assert len(xs) == 1
    assert rooms[0].area_m2 == pytest.approx(2 * rooms[1].area_m2)


def test_storeys_stack_on_the_walls_below():
    b = Building(width=20000, depth=11000, storeys=3, roof="flat")
    assert len(b.plans) == 3
    assert [p.z for p in b.plans] == pytest.approx([200, 2900, 5600])
    assert b.plans[0].stair is not None and b.plans[1].void is not None
    assert b.plans[2].stair is None  # no flight above the top storey
    # flat roof: 200 deck at the low edge + the 1:40 design fall [S116]
    assert b.height == pytest.approx(3 * 2700 + b.roof.high_side)
    assert b.roof.high_side == pytest.approx(200 + (b.depth + 800) / 40)


def test_stair_that_does_not_fit_fails_loudly():
    with pytest.raises(ArchitectureError, match="stair needs"):
        Building(width=8000, depth=4000, storeys=2)


@pytest.mark.parametrize("roof", ["gable", "skillion", "flat"])
def test_roofs_build(roof):
    b = Building(width=10000, depth=8000, roof=roof, pitch=20)
    assert b.roof_height > 0


def test_floor_plan_svg_is_valid_and_dimensioned():
    b = Building(
        width=12000,
        depth=8000,
        roof="skillion",
        pitch=8,
        rooms=[("Living", 30), ("Bed", 12)],
    )
    svg = b.floor_plan_svg(0)
    root = ET.fromstring(svg)
    assert root.get("width") == f"{(12000 + 3000) / 100:.1f}mm"  # 1:100
    texts = [t.text for t in root.iter("{http://www.w3.org/2000/svg}text")]
    assert "12000" in texts and "8000" in texts
    assert "Living" in texts and any(t and t.endswith("m²") for t in texts)
    assert len(list(root.iter("{http://www.w3.org/2000/svg}path"))) >= 2  # door swings
    with pytest.raises(IndexError):
        b.floor_plan_svg(3)


def _door_sides(plan):
    """[(room on one side, room on the other)] for every interior door."""

    def room_at(x, y):
        for r in plan.rooms:
            if r.x0 - 1 <= x <= r.x1 + 1 and r.y0 - 1 <= y <= r.y1 + 1:
                return r.name
        return None

    out = []
    for wp in plan.walls:
        if wp.exterior:
            continue
        (sx, sy), (dx, dy), t = wp.start, wp.direction, wp.thickness
        nx, ny = -dy, dx
        for o in wp.openings:
            mx, my = sx + dx * o.offset, sy + dy * o.offset
            d = t / 2 + 50
            out.append(
                (room_at(mx + nx * d, my + ny * d), room_at(mx - nx * d, my - ny * d))
            )
    return out


def _apartment_block():
    return Building(
        width=20000,
        depth=11000,
        storeys=3,
        roof="flat",
        rooms=[("1-bed unit", 55.0), ("2-bed unit", 80.0)],
        openings=[Opening.door(800, "south")],
    )


def test_every_unit_has_its_own_entrance_off_the_circulation():
    b = _apartment_block()
    assert b.corridor
    units = {"1-bed unit", "2-bed unit"}
    for plan in b.plans:
        names = {r.name for r in plan.rooms}
        assert {"Stair", "Landing", "Corridor"} <= names
        sides = _door_sides(plan)
        for u in units:
            assert any(
                u in pair and ({"Corridor", "Landing"} & set(pair)) for pair in sides
            ), (plan.index, u, sides)
        assert not any(set(pair) <= units for pair in sides)  # no unit through another
        # the landing passage reaches both ends of the flight on every storey
        rooms = {r.name: r for r in plan.rooms}
        stair, landing = rooms["Stair"], rooms["Landing"]
        assert landing.x0 == pytest.approx(stair.x1)
        assert landing.y0 <= stair.y0 and landing.y1 >= stair.y1
        corridor = rooms["Corridor"]
        assert corridor.x0 == pytest.approx(landing.x1)  # passage opens into it


def test_house_without_core_keeps_rooms_in_a_row():
    b = Building(width=12000, depth=8000, roof="flat", rooms=[("A", 30), ("B", 12)])
    assert not b.corridor
    assert _door_sides(b.plans[0]) == [("A", "B")] or _door_sides(b.plans[0]) == [
        ("B", "A")
    ]


def _world_z_range(asm):
    import numpy as np
    from cadbuildr.foundation.interference import _walk

    pts = np.vstack([b.corners() for leaf in _walk(asm)[0] for b in leaf.world_boxes])
    return pts[:, 2].min(), pts[:, 2].max()


@pytest.mark.parametrize("roof", ["gable", "skillion", "flat"])
def test_building_stands_on_z0(roof):
    b = Building(width=10000, depth=8000, storeys=2, roof=roof, pitch=20)
    z0, z1 = _world_z_range(b)
    assert z0 == pytest.approx(0.0, abs=1e-6)
    assert z1 == pytest.approx(b.height, rel=0.02)


@pytest.mark.parametrize(
    "kw",
    [
        dict(width=10000, depth=8000, storeys=2, roof="gable", pitch=35),
        dict(width=12000, depth=8000, storeys=1, roof="skillion", pitch=8),
        dict(width=20000, depth=11000, storeys=3, roof="flat"),
    ],
)
def test_eave_soffit_clears_the_window_heads(kw):
    b = Building(**kw)
    assert b.top_head < b.wall_plate  # heads under the wall plate
    assert b.eave_soffit - b.top_head >= std.EAVE_HEAD_CLEARANCE


def test_roof_too_low_over_the_windows_fails_loudly():
    with pytest.raises(ArchitectureError, match="EAVE_HEAD_CLEARANCE"):
        Building(width=10000, depth=8000, roof="gable", pitch=60, overhang=1200)


def test_gable_has_two_slopes_and_closed_ends():
    from cadbuildr.architecture.elements import GableInfill, GableRoof

    r = GableRoof(10000, 8000, 300, 35)
    assert r.ridge_height > 4000 * math.tan(math.radians(35))
    assert r.eave_soffit == pytest.approx(
        std.ROOF_HEEL - std.EAVES_OVERHANG * math.tan(math.radians(35))
    )
    GableInfill(10000, 8000, 300, 35)  # builds (triangle ends + eaves bands)


def test_plan_labels_clear_the_door_swings():
    from cadbuildr.architecture.plan import _door_swings, _hits, room_label

    cabin = Building(
        width=std.ISO_20FT["length"],
        depth=std.ISO_20FT["width"],
        storey_height=std.ISO_20FT["height"] - 100,
        wall=std.CONTAINER_WALL,
        slab=100,
        roof="flat",
        overhang=0,
        rooms=[("Living", 8.0), ("Sleeping", 5.0), ("Shower", 2.0)],
        openings=[Opening.door(1100, "south")],
    )
    for b in (cabin, _apartment_block()):
        plan = b.plans[0]
        swings = _door_swings(plan)
        for r in plan.rooms:
            if r.name in ("", "Stair"):
                continue
            _, _, _, box = room_label(r, swings)
            assert not any(_hits(box, s) for s in swings), r.name
            assert r.x0 <= box[0] and box[2] <= r.x1, r.name


def test_partition_landing_in_a_window_fails_loudly():
    # the 1-bed / 2-bed party wall lands ~9.6 m along the south facade
    with pytest.raises(ArchitectureError, match="interior wall meets the south"):
        Building(
            width=20000,
            depth=11000,
            storeys=3,
            roof="flat",
            rooms=[("1-bed unit", 55.0), ("2-bed unit", 80.0)],
            openings=[Opening.window(9600, "south")],
        )

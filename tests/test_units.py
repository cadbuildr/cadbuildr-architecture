"""cadbuildr-architecture: NDSS unit types, room checks, accessible bathroom."""

import pytest

from cadbuildr.architecture import (
    AccessibleBathroom,
    ArchitectureError,
    Building,
    UnitType,
    bathroom_template,
)
from cadbuildr.architecture.codes import UnknownCodeValue
from cadbuildr.architecture.plan import _door_swings, _hits, room_label
from cadbuildr.architecture.units import unit_geometry


def test_unit_types_follow_ndss_table_1():
    # NDSS Table 1 [S1]: 1b2p 50 / 58, 2b4p 70 / 79, 3b5p 86 / 93 / 99
    assert UnitType("1b2p").min_gia == 50
    assert UnitType("1b2p", storeys=2).min_gia == 58
    assert UnitType("2b4p").min_gia == 70
    assert UnitType("3b5p", storeys=3).min_gia == 99
    assert UnitType("1b1p", shower=True).min_gia == 37
    assert UnitType("2b4p").storage == 2.0 and UnitType("1b1p").storage == 1.0
    # bedrooms: p - b doubles, the rest singles
    u = UnitType("3b5p")
    assert (u.doubles, u.singles) == (2, 1)
    kinds = [r.kind for r in u.program()]
    assert kinds.count("double") == 2 and kinds.count("single") == 1
    assert {"living", "bath", "store", "hall"} <= set(kinds)
    with pytest.raises(ArchitectureError, match="NDSS"):
        UnitType("2b6p")
    with pytest.raises(ArchitectureError, match="no 2-storey 1b1p"):
        UnitType("1b1p", storeys=2)


def test_accessible_bathroom_templates():
    us, uk = bathroom_template("IBC"), bathroom_template("UK")
    assert us.turning == pytest.approx(60 * 25.4)  # ADA 60 in [S10]
    assert uk.turning == 1500  # ADM [S3]
    assert us.room == pytest.approx((120 * 25.4, 60 * 25.4))
    assert uk.room == (2300, 1500)
    with pytest.raises(UnknownCodeValue, match="DIN 18040"):
        bathroom_template("DE")
    a = AccessibleBathroom("UK")
    assert (a.width, a.depth) == (2300, 1500) and a.seat_height == 480


def _block(**kw):
    args = dict(
        width=20000, depth=10000, storeys=3, roof="flat",
        units=["1b2p", "2b4p"], code="UK", use="flats",
    )  # fmt: skip
    args.update(kw)
    return Building(**args)


def test_apartment_block_units_meet_ndss():
    b = _block()
    assert [u.unit.name for u in b.units] == ["1b2p", "2b4p"]
    a, c = b.units
    assert 50 <= a.gia < 58 and 70 <= c.gia < 79
    for up in b.units:
        names = [r.name for r in up.rooms]
        assert names[0] == "Living/kitchen" and "Bath" in names and "Store" in names
        beds = [r for r in up.rooms if r.kind == "double"]
        assert len(beds) == up.unit.doubles
        widths = sorted((min(r.x1 - r.x0, r.y1 - r.y0) for r in beds), reverse=True)
        assert widths[0] >= 2750 - 1e-6
        assert all(w >= 2550 - 1e-6 for w in widths)
        assert all(r.area_m2 >= 11.5 for r in beds)
    found = [f for f in b.check() if "Flat" in f.item]
    assert found and all(f.ok is not False for f in found)
    assert any("GIA" in f.item and f.ok for f in found)
    # every unit-internal door is checked (ADM 775 clear off a 1050 hall)
    inside = [f for f in b.check() if f.item.startswith("door inside a unit")]
    assert inside and all(f.ok for f in inside)


def test_unit_rooms_get_windows_and_labels_clear_the_doors():
    b = _block()
    plan = b.plans[1]
    swings = _door_swings(plan)
    for r in plan.rooms:
        if r.kind in ("living", "double", "single"):
            # a window in the south facade over every habitable room
            assert any(
                o.kind == "window" and r.x0 <= o.offset - b.width / 2 <= r.x1
                for o in b.openings
            ), r.name
        if r.name and r.name != "Stair":
            _, _, _, box = room_label(r, swings)
            assert not any(_hits(box, s) for s in swings), r.name
    svg = b.floor_plan_svg(1)
    assert "Flat A · 1b2p" in svg and "<circle" in svg


def test_units_that_do_not_fit_fail_loudly():
    with pytest.raises(ArchitectureError, match="need .* of width"):
        _block(width=16000)
    with pytest.raises(ArchitectureError, match="rooms= or units="):
        _block(rooms=[("A", 20)])
    with pytest.raises(UnknownCodeValue, match="DIN 18040"):
        _block(code="DE")
    # a DE block builds once the bathroom size is given
    b = _block(code="DE", units=[UnitType("1b2p", bathroom=(2200, 1600))])
    assert b.units[0].gia >= 50


def test_unit_geometry_scales_with_depth():
    deep = unit_geometry(UnitType("2b4p"), 9000, "UK")
    shallow = unit_geometry(UnitType("2b4p"), 7000, "UK")
    assert shallow.living > deep.living  # same GIA, less depth -> wider
    assert all(w >= 2550 for w in deep.beds)

"""Code profiles: stairs, doors, guards, checks."""

import math

import pytest

from cadbuildr.architecture import (
    Building,
    CodeError,
    Door,
    Opening,
    Stair,
    UnknownCodeValue,
    codes,
    door_opening,
    door_size,
    stair_steps,
)
from cadbuildr.architecture import standards as std

UNITS = [("1-bed unit", 55.0), ("2-bed unit", 80.0)]


def _block(code, **kw):
    return Building(
        width=20000,
        depth=11000,
        storeys=3,
        roof="flat",
        rooms=UNITS,
        openings=[Opening.door(800, "south")],
        code=code,
        **kw,
    )


@pytest.mark.parametrize(
    "code,use,risers,riser,going,flights",
    [
        # UK general access -> 16-riser dog-leg at 168.75
        ("UK", "flats", 16, 168.75, 250, [8, 8]),
        # IBC 1011: 16 x 168.75 (<= 178) at the 279 (11 in) going, one flight
        ("IBC", "flats", 16, 168.75, 279, [16]),
        # DIN 18065 other buildings: R <= 190, G >= 260, 2R+G 590..650
        ("DE", "flats", 15, 180.0, 260, [15]),
        # IRC R311.7.5: R <= 196, G >= 254 (the old library profile)
        ("IRC", "house", 14, 2700 / 14, 254, [14]),
        # ADK private: R <= 220, pitch <= 42 deg forces G = 231
        ("UK", "house", 13, 2700 / 13, 231, [13]),
    ],
)
def test_stair_plan_per_profile(code, use, risers, riser, going, flights):
    fp = stair_steps(2700, code, use, width=std.STAIR_WIDTH)
    assert fp.risers == risers
    assert fp.riser == pytest.approx(riser)
    assert fp.going == pytest.approx(going)
    assert fp.flights == flights
    assert all(f.ok is not False for f in codes.check_stair(fp))


def test_the_old_irc_stair_fails_common_stairs():
    """D3: 14 x 192.9 / 254 passes IRC but fails IBC, ADK general and DIN blocks."""
    r, g = 2700 / 14, 254.0
    assert r <= codes.STAIRS[("IRC", "house")].max_riser
    for key in (("IBC", "flats"), ("UK", "flats"), ("DE", "flats")):
        rule = codes.STAIRS[key]
        assert r > rule.max_riser or g < rule.min_going, key


def test_uk_block_gets_a_dogleg_with_guards_and_two_rails():
    b = _block("UK", use="flats")
    fp = b.flight_plan
    assert fp.kind == "dog-leg" and fp.width == 1200 and fp.landing >= 1200
    assert fp.handrails_per_flight == 2  # both sides from 1000 wide [S2]
    assert all(len(s.rails) == 4 for s in b.stairs)
    assert b.guards and all(g.height == 1100 for g in b.guards)
    assert not [f for f in b.check() if f.ok is False]
    view = b.plans[0].stair
    assert len(view.flights) == 2 and view.landings


def test_ibc_block_widens_the_stair_only_over_50_occupants():
    b = _block("IBC")  # 220 m2 / 18.6 m2 per occupant = 12 occupants
    assert b.use == "flats"
    assert b.flight_plan.width == pytest.approx(1000)  # >= 36 in (914)
    assert b.flight_plan.min_width == pytest.approx(36 * 25.4)
    fp = stair_steps(2700, "IBC", "flats", occupant_load=60)
    assert fp.width == pytest.approx(1118)  # 44 in [S5]


def test_flight_rise_cap_splits_a_tall_ibc_storey():
    fp = stair_steps(4000, "IBC", "flats", width=1200)
    assert len(fp.flights) == 2  # 4000 > 12 ft (3658) per flight [S5]
    assert max(fp.flights) * fp.riser <= 3658


def test_headroom_is_checked():
    b = _block("UK", use="flats")
    head = next(f for f in b.check() if f.item == "stair headroom")
    assert head.ok and head.value == pytest.approx(2700 - 200)


def test_door_clear_width_is_the_leaf_minus_the_stop():
    """D1: a 900 mm hole was only 780 clear; doors now size from the code."""
    d = Door()  # default: US 36 x 80 in leaf
    assert d.leaf_width == pytest.approx(36 * 25.4)
    assert d.clear_width >= 813  # IBC 1010.1.1 [S5]
    old = Door(900, 2100)
    assert old.clear_width < 813
    assert door_opening(826, 1981)[0] == pytest.approx(826 + 2 * (60 + 3))


@pytest.mark.parametrize(
    "code,use,role,leaf,clear",
    [
        ("IBC", "house", "entrance", 36 * 25.4, 813),
        ("UK", "house", "entrance", 901, 850),  # no catalogue leaf: sized
        ("UK", "public", "entrance", 1051, 1000),
        ("UK", "house", "internal", 826, 750),
        ("DE", "house", "internal", 860, None),  # DIN 18101 [S13]
        ("DE", "house", "entrance", 985, None),
    ],
)
def test_door_sizes(code, use, role, leaf, clear):
    d = door_size(code, use, role, corridor=1200)
    assert d.leaf_width == pytest.approx(leaf)
    assert d.min_clear == clear
    if clear is not None:
        assert d.clear_width >= clear - 1e-6


def test_narrow_door_fails_the_code():
    with pytest.raises(CodeError, match="street door clear width"):
        Building(
            width=10000,
            depth=8000,
            code="UK",
            openings=[Opening.door(3000, "south", width=900, height=2100)],
        )
    b = Building(
        width=10000,
        depth=8000,
        code="UK",
        openings=[Opening.door(3000, "south", width=900, height=2100)],
        strict=False,
    )
    assert any(f.ok is False for f in b.check())


def test_code_aliases_and_unknowns():
    assert codes.resolve_code("gb") == "UK"
    assert codes.resolve_code("DIN") == "DE"
    assert codes.resolve_code("US") == "IBC"
    assert codes.resolve_code(None) == codes.DEFAULT_CODE == "IBC"
    with pytest.raises(CodeError, match="unknown code"):
        codes.resolve_code("XX")
    with pytest.raises(UnknownCodeValue):
        stair_steps(2700, "FR")
    with pytest.raises(UnknownCodeValue):
        stair_steps(2700, "UK", "house")  # ADK sets no private-stair width
    with pytest.raises(CodeError, match="IRC covers"):
        stair_steps(2700, "IRC", "flats")


def test_de_guards_are_reported_unknown_not_guessed():
    b = Building(
        width=10000,
        depth=8000,
        storeys=2,
        rooms=[("A", 30), ("B", 20)],
        corridor=False,
        code="DE",
        use="house",
    )
    guard = next(f for f in b.check() if f.item == "stair-well guard")
    assert guard.ok is None and not b.guards


def test_uk_house_upstairs_door_opens_off_the_top_landing():
    b = Building(
        width=10000,
        depth=8000,
        storeys=2,
        rooms=[("A", 30), ("B", 20)],
        corridor=False,
        code="UK",
        use="house",
    )
    hall = [w for w in b.plans[1].walls if not w.exterior][0]
    (door,) = hall.openings
    y = hall.start[1] + door.offset
    x0, y0, x1, y1 = b.plans[1].void
    assert y - door.width / 2 > y1  # north of the well


def test_stair_part_configurations_build():
    for kw in (
        dict(code="UK", use="flats"),
        dict(code="IBC", use="flats"),
        dict(code="DE", use="flats"),
    ):
        s = Stair(rise=2700, **kw)
        assert s.plan.riser <= codes.STAIRS[(kw["code"], kw["use"])].max_riser


def test_ceiling_height_check():
    with pytest.raises(CodeError, match="clear storey height"):
        Building(width=10000, depth=8000, storey_height=2550, roof="flat", code="DE")


def test_gable_default_pitch_is_the_plain_tile_minimum():
    b = Building(width=10000, depth=8000, roof="gable")
    assert b.roof.pitch == std.GABLE_PITCH == 35.0  # [S112]

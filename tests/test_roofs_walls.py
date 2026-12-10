"""cadbuildr-architecture: hip / mansard / butterfly / flat roofs, covering
minimum pitches, wall layer stacks and wood framing spans."""

import math

import pytest

from cadbuildr.architecture import (
    ArchitectureError,
    Building,
    CodeError,
    FlatRoof,
    WALL_STACKS,
    check_covering,
    covering_rule,
    pick_member,
)
from cadbuildr.architecture.codes import UnknownCodeValue
from cadbuildr.architecture.roofs import DESIGN_FALL, flat_roof_findings, slope_deg
from cadbuildr.architecture.walls import span_table


def _find(b, text):
    return [f for f in b.check() if text in f.item]


def test_covering_minimum_pitches_by_region():
    # IRC R905 [S110]: asphalt shingles 4:12, standing seam 1/4:12
    assert covering_rule("asphalt_shingles", "IRC").min_pitch == pytest.approx(
        slope_deg(4)
    )
    assert covering_rule("standing_seam", "IBC").min_pitch == pytest.approx(
        1.19, abs=0.01
    )
    # UK plain tile 35 deg [S112], BS 6229 membrane 1:80 [S116]
    assert covering_rule("plain_tile", "UK").min_pitch == 35.0
    assert covering_rule("membrane", "UK").min_pitch == pytest.approx(
        math.degrees(math.atan(1 / 80))
    )
    # no UK row: the US rule, labelled
    r = covering_rule("asphalt_shingles", "UK")
    assert "US rule used" in r.source
    # no row at all
    with pytest.raises(CodeError, match="no sourced minimum pitch"):
        covering_rule("trapezoidal_sheeting", "IRC")
    with pytest.raises(ArchitectureError, match="covering must be"):
        covering_rule("thatch")
    assert check_covering("plain_tile", 30, "UK").ok is False
    assert check_covering("plain_tile", 35, "UK").ok is True


def test_hip_roof_building_checks_covering():
    b = Building(width=10000, depth=8000, storeys=1, roof="hip", stair=False, code="UK")
    assert b.covering == "plain_tile"
    (f,) = _find(b, "hip roof pitch")
    assert f.ok and f.value == pytest.approx(35.0)
    # a 20 deg plain-tile roof fails the UK minimum (D9)
    with pytest.raises(CodeError):
        Building(width=10000, depth=8000, roof="hip", pitch=20, stair=False, code="UK")
    b = Building(width=10000, depth=8000, roof="hip", pitch=20, stair=False, code="UK",
                 covering="slate")  # fmt: skip
    assert _find(b, "hip roof pitch vs slate")[0].ok


def test_mansard_needs_upper_pitch_and_checks_both_slopes():
    with pytest.raises(ArchitectureError, match="upper_pitch"):
        Building(width=10000, depth=8000, roof="mansard", stair=False, code="UK")
    b = Building(
        width=10000, depth=8000, roof="mansard", upper_pitch=20, stair=False, code="UK"
    )
    assert b.pitch == 70  # lower slope default inside 60..70 [S120]
    upper, lower = _find(b, "mansard upper")[0], _find(b, "mansard lower")[0]
    assert upper.ok and lower.ok  # slate UK 20 deg
    with pytest.raises(ArchitectureError):
        Building(width=10000, depth=8000, roof="mansard", pitch=80, upper_pitch=20,
                 stair=False, code="UK")  # fmt: skip


def test_butterfly_roof_builds():
    b = Building(
        width=10000, depth=8000, roof="butterfly", pitch=10, stair=False, code="IRC"
    )
    assert b.covering == "standing_seam"
    assert _find(b, "butterfly roof pitch")[0].ok


def test_flat_roof_fall_and_parapet():
    r = FlatRoof(10000, 8000, wall=300, overhang=400)
    assert r.fall == DESIGN_FALL
    assert r.rise == pytest.approx((8000 + 800) / 40)
    with pytest.raises(ArchitectureError, match="never at 0"):
        FlatRoof(10000, 8000, fall=0)
    # a parapet pulls the deck inside the walls
    p = FlatRoof(10000, 8000, wall=300, parapet=1100)
    assert p.rise == pytest.approx((8000 - 600) / 40)
    fs = flat_roof_findings(p, "UK", "membrane")
    assert fs[0].ok  # 1:40 >= 1:80
    assert fs[1].ok and fs[1].limit.startswith(">= 1100")
    low = flat_roof_findings(FlatRoof(10000, 8000, parapet=600), "UK", "membrane")
    assert low[1].ok is False
    assert flat_roof_findings(p, "DE", "membrane")[1].ok is None  # not sourced
    # a 1:100 fall is under BS 6229's 1:80
    assert (
        flat_roof_findings(FlatRoof(10000, 8000, fall=1 / 100), "UK", "membrane")[0].ok
        is False
    )
    b = Building(
        width=10000, depth=8000, roof="flat", parapet=1100, stair=False, code="UK"
    )
    assert b.roof_kind == "flat" and _find(b, "parapet")


def test_wall_stacks_and_module_snapping():
    cav = WALL_STACKS["uk_cavity"]
    assert cav.thickness == pytest.approx(302.5)  # [S90][S91]
    assert cav.snap(10000) == 10125 and cav.snap(9900) == 9900  # 225 module
    with pytest.raises(UnknownCodeValue):
        WALL_STACKS["us_stud_2x4"].snap(1000)
    b = Building(width=10000, depth=8000, storeys=2, roof="hip", wall_stack="uk_cavity",
                 code="UK", strict=False)  # fmt: skip
    assert (b.width, b.depth) == (10125, 8100)
    assert b.wall_thickness == pytest.approx(302.5)
    assert len(_find(b, "module")) == 2
    # layer joints drawn in the cut exterior walls
    plain = Building(width=10125, depth=8100, storeys=2, roof="hip", wall=302.5,
                     code="UK", strict=False)  # fmt: skip
    assert b.floor_plan_svg(0).count('"white"') > plain.floor_plan_svg(0).count(
        '"white"'
    )
    with pytest.raises(ArchitectureError, match="wall_stack"):
        Building(wall_stack="straw")


def test_span_tables_pick_the_smallest_member():
    # IRC R502.3.1(2) DF-L No.2 at 16 in [S123]
    assert pick_member("IRC", "floor", 4000)[0] == "2x10"  # 2x8 spans 12'9"
    size, allow, _ = pick_member("IRC", "floor", 3800)
    assert size == "2x8" and allow == pytest.approx((12 * 12 + 9) * 25.4)
    assert pick_member("UK", "floor", 3500)[0] == "47x170"  # TRADA [S124]
    with pytest.raises(CodeError, match="past the"):
        pick_member("IRC", "floor", 6000)
    with pytest.raises(UnknownCodeValue):
        span_table("UK", "rafter")
    with pytest.raises(UnknownCodeValue):
        span_table("DE", "floor")


def test_wood_framing_schedule():
    pytest.importorskip("cadbuildr.architecture.timber")
    pytest.importorskip("openseespy")
    b = Building(width=10000, depth=5600, storeys=2, roof="gable", framing="wood",
                 stair=False, code="IRC")  # fmt: skip
    members = {m["member"]: m for m in b.framing_schedule}
    assert members["floor"]["size"] == "2x12"
    assert members["rafter"]["size"] == "2x6"
    cross = _find(b, "wood.span_check")
    assert cross and all(f.ok in (True, None) for f in cross)
    with pytest.raises(ArchitectureError, match="framing"):
        Building(framing="steel")

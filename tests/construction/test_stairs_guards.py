"""Stairs (layout, real stringers / treads, L and U assembly, code checks) and guards."""

import math

import numpy as np
import pytest

from cadbuildr.architecture.construction import (
    Guard,
    Stair,
    StairFlight,
    StairGeometryError,
    Stringer,
    Tread,
    UnknownCode,
    baluster_layout,
    guard_required,
    stair_layout,
)
from cadbuildr.architecture.construction._geom import polygon_area
from cadbuildr.architecture.construction.stairs import _stringer_points
from cadbuildr.foundation import show_dag
from cadbuildr.foundation.compute_functions import tf_in_component


def codes(obj):
    return {i["code"] for i in show_dag(obj)["checks"] if i["severity"] == "error"}


def pos(iface, asm):
    return np.array(tf_in_component(iface.anchor.frame, asm)[0])


def test_layout_irc_2r_plus_g():
    L = stair_layout(2720)  # 8'-11" floor to floor
    assert L.risers == 14
    assert L.riser == pytest.approx(2720 / 14)
    assert L.riser <= 196.0
    assert L.going == 254.0  # 630 - 2R = 241 -> clamped to the 10" minimum
    assert L.total_run == pytest.approx(13 * 254)


def test_layout_din_and_adk():
    d = stair_layout(2750, "DIN 18065")
    assert d.riser <= 200 and 590 <= d.step_rule <= 650 and 230 <= d.going <= 370
    uk = stair_layout(2600, "UK ADK")
    assert uk.riser <= 220 and uk.going >= 220 and 550 <= uk.step_rule <= 700
    with pytest.raises(UnknownCode):
        stair_layout(2600, "NBC")
    with pytest.raises(StairGeometryError):
        stair_layout(0)


def test_stringer_is_a_real_cut_stringer():
    L = stair_layout(2720)
    st = Stringer(L.risers, L.riser, L.going, "2x12", 38, 19)
    pts = st.profile
    # 13 seats: two points per tread plus foot, top plumb, bottom edge, level cut
    assert len(pts) == 2 * 13 + 3
    assert st.volume == pytest.approx(abs(polygon_area(pts)) * 38.0)
    th = math.atan2(L.riser, L.going)
    assert st.throat == pytest.approx(286 - L.riser * math.cos(th))
    assert st.throat >= 89  # 3-1/2" effective depth
    # every seat is level at k R - tread thickness, every riser cut plumb
    for k in range(1, 14):
        assert pts[2 * k - 1][1] == pytest.approx(k * L.riser - 38)
        assert pts[2 * k][1] == pytest.approx(k * L.riser - 38)


def test_tread_rounded_nosing():
    t = Tread(292, 914, 38, 25)
    r = 6.0
    # the round-over is a 4-segment arc: the corner loses r² minus 4 sector triangles
    loss = r * r * (1 - 2 * math.sin(math.pi / 8))
    assert t.volume == pytest.approx((292 * 38 - loss) * 914)
    assert t.size == pytest.approx((292, 914, 38))


def test_straight_flight_checks_clean_and_headroom():
    f = StairFlight(2720, 914.4, floor_thickness=254)
    assert codes(f) == set()
    # the default stairwell opening is exactly what 6'-8" headroom needs
    assert f.headroom() == pytest.approx(2032.0, abs=1.0)
    short = StairFlight(2720, 914.4, floor_thickness=254, opening_length=1500)
    assert "architecture.stair_headroom" in codes(short)


@pytest.mark.parametrize(
    "kwargs, code",
    [
        (dict(risers=12), "architecture.stair_riser"),
        (dict(going=230), "architecture.stair_tread"),
        (dict(width=800), "architecture.stair_width"),
        (dict(nosing=10), "architecture.stair_nosing"),
        (dict(handrail="none"), "architecture.stair_handrail"),
        (dict(handrail_height=1000), "architecture.handrail_height"),
    ],
)
def test_flight_code_violations(kwargs, code):
    f = StairFlight(2720, kwargs.pop("width", 914.4), **kwargs)
    assert code in codes(f)


def test_tall_flight_needs_a_landing():
    assert "architecture.stair_flight_rise" in codes(StairFlight(4200))
    # an L stair with a landing at mid height is fine
    assert codes(Stair(4000, "L")) == set()


@pytest.mark.parametrize(
    "kind, turn, head_xy",
    [
        ("L", "left", lambda L1, L2, W: (L1 + W, W + L2)),
        ("L", "right", lambda L1, L2, W: (L1, -L2)),
        ("U", "left", lambda L1, L2, W: (L1 - L2, 2 * W + 100)),
        ("U", "right", lambda L1, L2, W: (L1 - L2, -100)),
    ],
)
def test_l_and_u_stairs_reach_the_top(kind, turn, head_xy):
    s = Stair(3000, kind, turn=turn)
    f1, f2 = s.flights
    W = f1.width
    run1 = (f1.layout.risers - 1) * f1.layout.going
    run2 = (f2.layout.risers - 1) * f2.layout.going
    head = pos(s.interface("head"), s)
    assert head[2] == pytest.approx(3000.0)
    assert head[:2] == pytest.approx(head_xy(run1, run2, W))
    assert codes(s) == set()
    assert len(s.landings) == 1


def test_stair_split_errors():
    with pytest.raises(StairGeometryError):
        Stair(500, "L")  # 3 risers: an L needs 4
    with pytest.raises(StairGeometryError):
        Stair(3000, "L", split=1)


def test_baluster_layout_passes_the_sphere():
    n, gap = baluster_layout(1739.8, 38.0, 95.0)
    assert gap <= 95.0 and gap < 102.0
    assert n * 38 + (n + 1) * gap == pytest.approx(1739.8)


def test_guard_geometry_and_checks():
    g = Guard("12'", '36"')
    assert codes(g) == set()
    assert max(g.gaps) < 102.0
    assert len(g.posts) == 3  # two 6 ft bays
    low = Guard(3000, 800)
    assert "architecture.guard_height" in codes(low)
    gappy = Guard(3000, 914.4, max_gap=140)
    assert "architecture.guard_opening" in codes(gappy)
    uk = Guard(2400, 900, code="UK ADK")
    assert codes(uk) == set()
    assert guard_required('31"') and not guard_required(700)


def test_checks_collect_through_a_parent_assembly():
    """__checks__ of a nested flight reach the parent's check() and DAG checks."""
    from cadbuildr.foundation import Assembly

    asm = Assembly()
    asm.ground(StairFlight(2720, risers=12))
    found = [i for i in asm.check() if i["code"] == "architecture.stair_riser"]
    assert found and found[0]["severity"] == "error"
    assert "architecture.stair_riser" in codes(asm)

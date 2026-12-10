"""Doors and windows: sizes, leaf construction, swing, sash operation, egress."""

import math

import numpy as np
import pytest

from cadbuildr.architecture.construction import (
    Door,
    DoorLeaf,
    GlazingUnit,
    InvalidDimension,
    OpeningError,
    UnknownSize,
    Window,
)
from cadbuildr.architecture.construction.openings import (
    BORE_D,
    LOCK_BLOCK,
    SKIN,
    STILE,
    door_size,
    window_size,
)
from cadbuildr.foundation import show_dag
from cadbuildr.foundation.compute_functions import tf_in_component


def codes(obj):
    return {i["code"] for i in show_dag(obj)["checks"] if i["severity"] == "error"}


def rot(q, v):
    w, x, y, z = q
    r = np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    )
    return r @ np.asarray(v, dtype=float)


def test_door_sizes():
    assert door_size("2'8\" x 6'8\"")[:2] == (
        pytest.approx(812.8),
        pytest.approx(2032.0),
    )
    assert door_size("2'6\"x6'8\"")[:2] == (pytest.approx(762.0), pytest.approx(2032.0))
    with pytest.raises(UnknownSize):
        door_size("barn")


def test_hollow_core_leaf_volume():
    leaf = DoorLeaf("2'8\" x 6'8\"", 114.3, exterior=False, handing="LH")
    w, h, t = 812.8, 2032.0, 35.0
    cavity = (w - 2 * STILE) * (t - 2 * SKIN) * (h - 2 * STILE)
    block = LOCK_BLOCK[0] * (t - 2 * SKIN) * LOCK_BLOCK[1]
    bore = math.pi * (BORE_D / 2) ** 2 * t
    assert leaf.volume == pytest.approx(w * h * t - cavity + block - bore)
    assert leaf.core == "hollow"
    solid = DoorLeaf("3'0\" x 6'8\"", 182.8, exterior=True)
    assert solid.volume == pytest.approx(914.4 * 2032 * 44.5 - math.pi * 27**2 * 44.5)


def test_egress_door_clear_width():
    ok = Door("3'0\" x 6'8\"", 182.8, exterior=True, egress=True)
    w, h = ok.clear_opening()
    assert w >= 813 and h >= 1981
    assert codes(ok) == set()
    narrow = Door("2'8\" x 6'8\"", 114.3, egress=True)
    assert "architecture.egress_door_width" in codes(narrow)
    assert codes(Door("2'8\" x 6'8\"", 114.3)) == set()  # not an egress door: no check


@pytest.mark.parametrize(
    "handing, in_y", [("LH", 1), ("RH", 1), ("LHR", -1), ("RHR", -1)]
)
def test_door_swing_direction(handing, in_y):
    d = Door("2'8\" x 6'8\"", 114.3, handing=handing, open_angle=90)
    _, q = tf_in_component(d.leaf.frame, d)
    g = d.unit_frame.geometry
    # the latch edge leaves the hinge along +X (hinge left) or -X (hinge right) ...
    v = np.array([1.0 if g["hinge_left"] else -1.0, 0.0, 0.0])
    # ... and at 90° points into the room it swings toward
    assert rot(q, v)[1] == pytest.approx(in_y, abs=1e-6)


def test_din_door_rebated_leaf():
    d = Door("DIN 885x2010", 175, handing="LH")
    g = d.unit_frame.geometry
    assert g["row"] == 885 and g["roh"] == 2010
    assert g["open_w"] == pytest.approx(841)  # Zargenfalzmaß
    assert d.leaf.thickness == 40.0


def test_door_errors():
    with pytest.raises(InvalidDimension):
        Door(handing="XX")
    with pytest.raises(InvalidDimension):
        Door(open_angle=120)
    with pytest.raises(OpeningError):
        Door("3'0\" x 6'8\"", 30)  # leaf thicker than the wall


def test_igu_is_two_lites_on_a_spacer():
    g = GlazingUnit(700, 1200)
    ring = 700 * 1200 - (700 - 16) * (1200 - 16)
    assert g.volume == pytest.approx(2 * 700 * 1200 * 4 + ring * 16)
    assert g.cavity == pytest.approx((700 - 16) * (1200 - 16) * 16)
    assert g.size == pytest.approx((700, 24, 1200))


def test_window_sizes():
    w, h, row, roh, fam = window_size("3050")
    assert (row - w, roh - h, fam) == (pytest.approx(12.7), pytest.approx(12.7), "us")
    assert window_size("1010x1260")[2:4] == (1010.0, 1260.0)
    with pytest.raises(UnknownSize):
        window_size("big")


@pytest.mark.parametrize(
    "op, area_ok",
    [("casement", True), ("single-hung", False), ("sliding", False), ("fixed", False)],
)
def test_egress_by_operation(op, area_ok):
    w = Window("3050", op, egress=True)
    cw, ch, a = w.net_clear_opening()
    assert (a >= 0.53e6) is area_ok
    assert ("architecture.egress_area" in codes(w)) is (not area_ok)


def test_casement_clear_opening_value():
    w = Window("3050", "casement")
    cw, ch, a = w.net_clear_opening()
    assert cw == pytest.approx(914.4 - 120 - 25)
    assert ch == pytest.approx(1524 - 120)


@pytest.mark.parametrize(
    "op, opened", [("casement", 45), ("awning", 30), ("hopper", 20)]
)
def test_hinged_sash_opens_the_right_way(op, opened):
    w = Window("3050", op, open=opened, swing="out")
    sash = w.sashes[0]
    t, q = tf_in_component(sash.frame, w)
    # a point at the sash's free edge moves outward (-Y) for out-opening sashes, in (+Y) for a hopper
    lo, hi = sash.box
    free = (
        np.array([hi[0], lo[1], (lo[2] + hi[2]) / 2])
        if op == "casement"
        else np.array([(lo[0] + hi[0]) / 2, lo[1], lo[2] if op == "awning" else hi[2]])
    )
    moved = np.asarray(t) + rot(q, free)
    assert (moved[1] - free[1]) * (1 if op == "hopper" else -1) > 10.0


def test_sliding_and_hung_sashes_slide():
    sh = Window("3050", "single-hung", open=1.0)
    low = sh.sashes[1]
    t, _ = tf_in_component(low.frame, sh)
    assert t[2] > 500  # lower sash raised by its full travel
    sl = Window("4040", "sliding", open=0.5)
    t, _ = tf_in_component(sl.sashes[1].frame, sl)
    assert t[0] < -200  # slid toward -X


def test_window_errors():
    with pytest.raises(InvalidDimension):
        Window("3050", "pivot")
    with pytest.raises(InvalidDimension):
        Window("3050", "casement", open=120)
    with pytest.raises(OpeningError):
        Window("3050", "single-hung", wall_thickness=100, setback=30)

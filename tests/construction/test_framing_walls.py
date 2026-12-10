"""Stud framing and layered walls: layout, member geometry, hosting, joins."""

import math

import numpy as np
import pytest

from cadbuildr.architecture.construction import (
    FramingMember,
    InvalidDimension,
    Opening,
    OpeningError,
    StudFrame,
    UnknownSize,
    WALL_TYPES,
    Wall,
    WallLayer,
    ft,
    stud_positions,
)
from cadbuildr.architecture.construction.standards import EASED_EDGE
from cadbuildr.foundation import Assembly, component_extents, show_dag
from cadbuildr.foundation.compute_functions import tf_in_component

SECTION_2X4 = 38.0 * 89.0 - (4 - math.pi) * EASED_EDGE**2


def pos(node, asm):
    return np.array(
        tf_in_component(
            node.anchor.frame if hasattr(node, "anchor") else node.frame, asm
        )[0]
    )


def errors(obj):
    return [i for i in show_dag(obj)["checks"] if i["severity"] == "error"]


def test_member_volume_and_box_match_dressed_lumber():
    m = FramingMember("2x4", 2353, "vertical", "stud")
    assert m.volume == pytest.approx(SECTION_2X4 * 2353)
    assert m.size == pytest.approx((38.0, 89.0, 2353.0))
    ext = component_extents(m)  # foundation's own estimate agrees
    assert ext.size == pytest.approx((38.0, 89.0, 2353.0))
    flat = FramingMember("2x4", 1000, "flat")
    assert flat.size == pytest.approx((1000.0, 89.0, 38.0))
    edge = FramingMember("2x10", 1000, "edge")
    assert edge.size == pytest.approx((1000.0, 38.0, 235.0))
    with pytest.raises(InvalidDimension):
        FramingMember("2x4", 100, "diagonal")
    with pytest.raises(UnknownSize):
        FramingMember("2x5", 100)


def test_stud_positions_16_oc():
    xs = stud_positions(ft(12), 406.4)
    assert xs[0] == 0.0 and xs[-1] == pytest.approx(ft(12) - 38)
    # common studs centred on 16" marks
    assert [x + 19 for x in xs[1:-1]] == pytest.approx(
        [406.4 * k for k in range(1, len(xs) - 1)]
    )
    assert len(xs) == 10  # 0, 16, 32 ... 128 (8 marks), end stud


def test_plain_frame_counts_and_heights():
    f = StudFrame(length="12'", stud="2x4", spacing='16" o.c.')
    c = f.counts()
    assert c == {"bottom_plate": 1, "stud": 10, "top_plate": 2}
    # 92-5/8" precut studs between a single bottom and a double top plate
    studs = [m for m in f.members if m.role == "stud"]
    assert studs[0].length == pytest.approx(2467 - 3 * 38)
    tp = pos(f.top_plate.anchors[0], f)  # cap plate bearing anchor at its underside
    assert tp[2] == pytest.approx(2467 - 38)
    assert f.lumber_volume == pytest.approx(
        SECTION_2X4 * (10 * 2353 + 3 * ft(12)), rel=1e-9
    )
    assert errors(f) == []


def test_window_framing_kings_jacks_header_sill_cripples():
    f = StudFrame(
        length="12'", openings="window:4'0\":3'0\"x4'0\"@3'0\"", header_style="lightest"
    )
    o = f.openings[0]
    assert (o.header_size, o.jacks, o.kings) == ("2-2x4", 1, 1)
    roles = f.counts()
    assert (
        roles["king"] == 2
        and roles["jack"] == 2
        and roles["header"] == 2
        and roles["sill"] == 1
    )
    jacks = [m for m in f.members if m.role == "jack"]
    assert jacks[0].length == pytest.approx(o.top - 38)  # from plate top to the RO top
    hdr = [m for m in f.members if m.role == "header"]
    assert hdr[0].length == pytest.approx(o.width + 2 * 38)
    spacer = [m for m in f.members if type(m).__name__ == "HeaderSpacer"][0]
    assert spacer.dims[1] == pytest.approx(
        89 - 2 * 38
    )  # 13 mm plywood: 2 plies + spacer = wall depth
    cr = [m for m in f.members if m.role == "cripple"]
    assert {round(m.length, 1) for m in cr} == {
        round(ft(3) - 38 - 38, 1),
        round(2391 - (o.top + 89), 1),
    }
    assert errors(f) == []


def test_fill_header_and_door_cut():
    f = StudFrame(
        length="16'",
        stud="2x6",
        spacing='24" o.c.',
        openings="door:2'0\":3'0\"x6'10-1/2\",window:9'0\":4'0\"x4'0\"@3'0\"",
    )
    door, win = f.openings
    assert door.header_size.startswith("3-") or door.header_size.startswith("2-")
    # the bottom plate is cut across the door: volume drops by section x RO width
    plate = f.bottom_plate
    sec = 38 * 140 - (4 - math.pi) * EASED_EDGE**2
    assert plate.volume == pytest.approx(sec * (ft(16) - door.width))
    assert errors(f) == []


def test_frame_checks_stud_spacing_and_permission():
    bad = StudFrame(length="10'", stud="2x4", spacing='24" o.c.', supports="1 floor")
    codes = {i["code"] for i in errors(bad)}
    assert "architecture.stud_spacing" in codes
    nope = StudFrame(length="10'", stud="2x4", spacing='16" o.c.', supports="2 floors")
    assert "architecture.stud_not_permitted" in {i["code"] for i in errors(nope)}


@pytest.mark.parametrize(
    "spec, msg",
    [
        ("window:4':3'x5'@3'", "above the top-plate"),
        ("window:0:3'x3'@3'", "outside the wall"),
        ("window:2':3'x3'@3',window:3':3'x3'@3'", "overlaps"),
        ("hatch:2':3'x3'", "door or window"),
        ("window:2'", "expected kind"),
    ],
)
def test_bad_openings_raise(spec, msg):
    with pytest.raises(OpeningError, match=msg):
        StudFrame(length="12'", openings=spec)


def test_wall_layers_thickness_and_volumes():
    w = Wall(length="12'", wall_type="Exterior 2x4", openings="window:4':3050@2'")
    assert w.thickness == pytest.approx(19 + 11.1 + 89 + 12.7)
    win = w.units[0]
    ro = win.ro_width * win.ro_height
    rows = {r["layer"]: r for r in w.layer_report()}
    assert rows['gypsum 1/2"']["volume_m3"] == pytest.approx(
        (ft(12) * 2467 - ro) * 12.7 / 1e9, abs=1e-4
    )
    assert rows["wood siding"]["volume_m3"] == pytest.approx(
        (ft(12) * 2467 - ro) * 19 / 1e9, abs=1e-4
    )
    assert w.area() == pytest.approx(ft(12) * 2467 - ro)
    assert errors(w) == []


def test_hosted_window_sits_in_its_rough_opening():
    w = Wall(length="12'", wall_type="Exterior 2x4", openings="window:4':3050@2'")
    win = w.units[0]
    # the unit's RO corner lands on the wall's opening anchor (x, exterior face, sill)
    p = pos(win.interface("rough_opening"), w)
    assert p == pytest.approx([ft(4), 0.0, ft(2)])
    assert win.sill_height == pytest.approx(ft(2))
    # the hole in the siding matches the RO the unit asks for
    hole = w.layer_parts[0].volume
    assert hole == pytest.approx((ft(12) * 2467 - win.ro_width * win.ro_height) * 19.0)


def test_masonry_wall_has_cavity_and_no_framing():
    w = Wall(
        length=5000,
        height=2750,
        wall_type="Masonry cavity (EN)",
        openings="window:1500:1260x1385@900",
    )
    assert w.thickness == pytest.approx(445.0)
    assert w.stud_frame is None
    parts = [p for p in w.layer_parts if p is not None]
    assert len(parts) == 4  # brick, wool, AAC, plaster (the air cavity is empty)
    # the wool layer is placed 40 mm behind the brick (the cavity)
    wool = w.layer_parts[2]
    assert pos(wool.interface("outer"), w)[1] == pytest.approx(155.0)


def test_custom_layers_and_validation():
    layers = [
        WallLayer("render", 20, "plaster", "cladding"),
        WallLayer("CMU", 194, "concrete", "structure"),
    ]
    w = Wall(length=3000, height=2400, layers=layers)
    assert w.thickness == pytest.approx(214)
    with pytest.raises(InvalidDimension):
        Wall(
            length=3000,
            layers=[WallLayer("studs", 100, "spf", "structure", framing="2x4")],
        )
    with pytest.raises(UnknownSize):
        Wall(length=3000, wall_type="Straw bale")


def test_corner_and_tee_joins_close_loops():
    a = Wall(length=6000)
    b = Wall(length=4000)
    t = Wall(length=3000, wall_type="Interior 2x4", exterior=False)
    j_corner = a.junction(6000 - b.thickness / 2)
    j_tee = a.junction(2500)
    asm = Assembly()
    asm.ground(a)
    asm.connect(b.interface("start"), j_corner)
    asm.connect(t.interface("start"), j_tee)
    # B's exterior corner is flush with A's end, on A's interior face, running +Y
    assert pos(b.interface("base"), asm) == pytest.approx([6000.0, a.thickness, 0.0])
    assert pos(b.interface("end"), asm) == pytest.approx(
        [6000.0 - b.thickness / 2, a.thickness + 4000.0, 0.0]
    )
    # T junction: the interior wall's centreline at x = 2500
    assert pos(t.interface("start"), asm)[:2] == pytest.approx([2500.0, a.thickness])
    assert errors(asm) == []


def test_junction_errors():
    a = Wall(length=3000)
    with pytest.raises(OpeningError):
        a.junction(4000)
    with pytest.raises(OpeningError):
        a.junction(100, side="middle")


def test_opening_spec_errors():
    with pytest.raises(OpeningError):
        Opening("skylight", 0, "2030")
    with pytest.raises(OpeningError, match="past the wall"):
        Wall(length=2000, opening_list=[Opening("window", 1500, "3050", sill=600)])
    with pytest.raises(OpeningError, match="overlaps"):
        Wall(
            length=6000,
            opening_list=[
                Opening("window", 1000, "3050", sill=600),
                Opening("window", 1500, "3050", sill=600),
            ],
        )

"""Slabs, footings, columns, beams on the grid; gable / hip / shed roofs."""

import math

import numpy as np
import pytest

from cadbuildr.architecture.construction import (
    Beam,
    Column,
    Grid,
    GridDatum,
    GridError,
    InvalidDimension,
    Levels,
    PadFooting,
    PostAndBeamBay,
    Rafter,
    Roof,
    RoofGeometryError,
    Slab,
    StripFooting,
    UnknownSize,
    Wall,
    rafter_profile,
)
from cadbuildr.architecture.construction._geom import polygon_area
from cadbuildr.foundation import Assembly, show_dag
from cadbuildr.foundation.compute_functions import tf_in_component
from cadbuildr.foundation.interfaces import MateError


def codes(obj):
    return {i["code"] for i in show_dag(obj)["checks"] if i["severity"] == "error"}


def pos(node, asm):
    frame = node.anchor.frame if hasattr(node, "anchor") else node.frame
    return np.array(tf_in_component(frame, asm)[0])


def test_grid_and_levels():
    g = Grid.from_spacings(["12'", "14'"], [6000])
    assert list(g.x_axes) == ["A", "B", "C"] and list(g.y_axes) == ["1", "2"]
    assert g.point("C2") == pytest.approx((26 * 304.8, 6000.0))
    assert g.spacing("A1", "B1") == pytest.approx(12 * 304.8)
    with pytest.raises(GridError):
        g.point("D1")
    with pytest.raises(GridError):
        Grid({"A": 0, "B": 0}, {"1": 0})
    lv = Levels({"L0": 0, "Loft": "8'1\""})
    assert lv.height("L0", "Loft") == pytest.approx(97 * 25.4)
    d = GridDatum("4000,4000", "6000", "L0=0,L1=3000")
    assert pos(d.interface("B2@L1"), d) == pytest.approx([4000, 6000, 3000])


def test_slab_volume_and_checks():
    s = Slab(7925, 6096, 101.6, 304.8, 457.2)
    ring = 7925 * 6096 - (7925 - 609.6) * (6096 - 609.6)
    assert s.volume == pytest.approx(7925 * 6096 * 101.6 + ring * (457.2 - 101.6))
    assert s.check() == []
    thin = Slab(4000, 4000, 75, 300, 0)
    assert {i["code"] for i in thin.check()} == {"architecture.slab_thickness"}
    shallow = Slab(4000, 4000, 100, 250, 300)
    assert {i["code"] for i in shallow.check()} == {
        "architecture.footing_width",
        "architecture.footing_depth",
    }
    holed = Slab(4000, 4000, 100, 300, 0, holes="1000:1000:900:2000")
    assert holed.volume == pytest.approx((16e6 - 0.9 * 2.0e6) * 100)
    with pytest.raises(InvalidDimension):
        Slab(4000, 4000, holes="3500:0:900:900")


def test_footings():
    f = StripFooting(6000, 406.4, 203.2)
    assert f.volume == pytest.approx(6000 * 406.4 * 203.2) and f.check() == []
    assert {i["code"] for i in StripFooting(6000, 250, 120).check()} == {
        "architecture.footing_width",
        "architecture.footing_thickness",
    }
    p = PadFooting('24"', '12"', '16"', '12"')
    assert p.volume == pytest.approx(609.6**2 * 304.8 + 406.4**2 * 304.8)
    with pytest.raises(InvalidDimension):
        PadFooting(600, 300, pedestal=700, pedestal_height=200)


def test_columns_hollow_and_fillets():
    hss = Column("HSS4x4x1/4", 2700, base_plate=False)
    # hollow: the section area is the tube wall, not the full square
    assert hss.section_area == pytest.approx(3.37 * 645.16, rel=0.01)
    assert hss.volume == pytest.approx(hss.section_area * 2700, rel=1e-9)
    w = Column("W8x31", 3000)
    plate = (203.2 + 100) ** 2 * 20
    assert w.volume == pytest.approx(w.section_area * 2980 + plate)
    timber = Column("6x6", 2400, base_plate=False)
    assert timber.material == "spf" and timber.footprint == (140, 140)
    with pytest.raises(UnknownSize):
        Column("W99x1", 3000)


def test_beam_span_closes_on_its_columns():
    asm = Assembly()
    a, b = Column("HSS6x6x1/4", 3000, base_plate=False), Column(
        "HSS6x6x1/4", 3000, base_plate=False
    )
    asm.ground(a)
    asm.ground(b, at=(5000, 0, 0))
    good = Beam("W12x26", 5000, bearing=152.4)
    asm.connect(good.interface("end_0"), a.interface("top"))
    asm.connect(good.interface("end_1"), b.interface("top"))  # loop closes
    assert good.length == pytest.approx(5152.4)
    bad = Beam("W12x26", 4800, bearing=152.4)
    asm2 = Assembly()
    asm2.ground(a2 := Column("HSS6x6x1/4", 3000, base_plate=False))
    asm2.ground(b2 := Column("HSS6x6x1/4", 3000, base_plate=False), at=(5000, 0, 0))
    asm2.connect(bad.interface("end_0"), a2.interface("top"))
    with pytest.raises(MateError):
        asm2.connect(bad.interface("end_1"), b2.interface("top"))


def test_post_and_beam_bay_on_the_grid():
    bay = PostAndBeamBay("6000,6000", "5000")
    assert codes(bay) == set()
    assert len(bay.columns) == 6 and len(bay.beams) == 4
    # column B2 stands on its pad at the grid node
    col = bay.columns["B2"]
    assert pos(col.interface("base"), bay) == pytest.approx([6000, 5000, 0])
    timber = PostAndBeamBay("8',8'", "6'", column="6x6", beam="3-2x10", height="8'")
    assert codes(timber) == set()


def test_rafter_profile_birdsmouth_and_cuts():
    t, d, s, e = 0.5, 184.0, 89.0, 305.0
    pts = rafter_profile(2900, t, d, s, e)
    # seat is level at the plate top, heel cut plumb at the wall face
    assert (0.0, 0.0) in [tuple(round(v, 6) for v in p) for p in pts]
    assert (round(s, 6), 0.0) in [tuple(round(v, 6) for v in p) for p in pts]
    cos = 1 / math.sqrt(1 + t * t)
    strip = (2900 + e) * d / cos  # the rafter strip between tail and ridge plumb cuts
    notch = 0.5 * s * (s * t)  # birdsmouth triangle removed
    assert abs(polygon_area(pts)) == pytest.approx(strip - notch)
    r = Rafter("2x8", "6:12", 2900, s, e)
    assert r.volume == pytest.approx((strip - notch) * 38)
    assert r.notch == pytest.approx(s * t * cos)


def test_gable_roof_rise_ridge_and_counts():
    r = Roof("gable", "26'", "20'", "6:12", "2x8", '24" o.c.')
    S, b, s, t = 20 * 304.8, 38, 89, 0.5
    off = 184 / (1 / math.sqrt(1.25))
    assert r.rise == pytest.approx((S / 2 - b / 2 - s) * t + off)
    assert r.ridge_section == "2x10"  # 235 >= 206 plumb cut
    c = r.counts()
    assert (
        c["common"] == 28 and c["barge"] == 4
    )  # 14 positions at 24" o.c., both slopes
    assert codes(r) == set()


def test_roof_checks():
    assert "architecture.roof_pitch" in codes(Roof("gable", pitch="1:12"))
    steep = Roof("gable", 8000, 6000, "12:12", "2x12", '16" o.c.', seat=140)
    found = codes(steep)
    assert (
        "architecture.ridge_depth" in found
    )  # a 2x12 rafter at 12:12 needs a > 2x12 ridge
    warn = {i["code"] for i in show_dag(steep)["checks"] if i["severity"] == "warning"}
    assert "architecture.birdsmouth_depth" in warn


def test_hip_roof_has_hips_jacks_and_king_commons():
    r = Roof("hip", 12000, 8000, "5:12", "2x8")
    c = r.counts()
    assert c["hip"] == 4 and c["king common"] == 2 and c["jack"] > 0 and c["common"] > 0
    assert r.ridge.box[1][0] - r.ridge.box[0][0] == pytest.approx(12000 - 8000)
    hip = [x for x in r.rafters if x.role == "hip"][0]
    assert hip.section == "2x10"
    assert codes(r) == set()
    with pytest.raises(RoofGeometryError):
        Roof("hip", 6000, 8000)


def test_shed_roof_back_raise():
    r = Roof("shed", 6000, 4000, "3:12", "2x8", covering="metal panels")
    assert r.back_raise == pytest.approx((4000 - 89) * 0.25)
    assert codes(r) == set()


def test_roof_bears_on_walls_and_span_must_match():
    def frame(span):
        front, back = Wall(8000), Wall(8000)
        asm = Assembly()
        asm.ground(front)
        asm.ground(back, at=(8000, 6000, 0), rot_deg=180)
        roof = Roof("gable", 8000, span, "6:12")
        asm.connect(roof.interface("front"), front.interface("top"))
        asm.connect(roof.interface("back"), back.interface("top"))
        return asm, roof

    clad = 19 + 11.1
    asm, roof = frame(6000 - 2 * clad)
    assert pos(roof.interface("front"), asm) == pytest.approx([0, clad, 2467])
    with pytest.raises(MateError):
        frame(5800)

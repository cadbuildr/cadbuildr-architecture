"""Units, tables and sizing rules against published values."""

import math

import pytest

from cadbuildr.architecture.construction import (
    DOOR_SIZES,
    InvalidDimension,
    LUMBER,
    SECTIONS,
    UnknownCode,
    UnknownSize,
    WINDOW_SIZES,
    ft,
    ft_in,
    header_for,
    length,
    lumber,
    max_stud_spacing,
    pitch_ratio,
)
from cadbuildr.architecture.construction.errors import HeaderSizingError
from cadbuildr.architecture.construction.standards import (
    HEADER_SPANS_EXTERIOR,
    STUD_SPACINGS,
)


@pytest.mark.parametrize(
    "text, mm",
    [
        (2032, 2032.0),
        ("2032", 2032.0),
        ("2032 mm", 2032.0),
        ("2.032 m", 2032.0),
        ("203.2cm", 2032.0),
        ("6'8\"", 2032.0),
        ("6 ft 8 in", 2032.0),
        ("80in", 2032.0),
        ('80"', 2032.0),
        ("6'", 1828.8),
        ('92-5/8"', 92.625 * 25.4),
        ("3 1/2 in", 88.9),
        ("12'", 3657.6),
    ],
)
def test_length_imperial_and_metric(text, mm):
    assert length(text) == pytest.approx(mm)


@pytest.mark.parametrize(
    "bad", ["six feet", "12 parsecs", None, True, [1], float("nan")]
)
def test_length_rejects_bad_input(bad):
    with pytest.raises(InvalidDimension):
        length(bad)


def test_ft_helpers_round_trip():
    assert ft(6, 8) == pytest.approx(2032.0)
    assert ft_in(2032) == "6'-8\""
    assert ft_in(2352.675) == "7'-8-5/8\""


@pytest.mark.parametrize(
    "pitch, ratio",
    [
        ("6:12", 0.5),
        ("12/12", 1.0),
        ("4 in 12", 1 / 3),
        ("30deg", math.tan(math.radians(30))),
        (0.25, 0.25),
        (45, 1.0),
    ],
)
def test_pitch_ratio(pitch, ratio):
    assert pitch_ratio(pitch) == pytest.approx(ratio)


@pytest.mark.parametrize("bad", ["steep", "0:12", True])
def test_pitch_ratio_rejects(bad):
    with pytest.raises(InvalidDimension):
        pitch_ratio(bad)


def test_lumber_ps20_dressed_sizes():
    # PS 20-20 Table 3 dry dressed; CSA O141 metric names
    assert (lumber("2x4").thickness, lumber("2x4").depth) == (38.0, 89.0)
    assert lumber("38x89") is LUMBER["2x4"]
    assert lumber("2x6").depth == 140.0
    assert lumber("2x8").depth == 184.0
    assert lumber("2x10").depth == 235.0
    assert lumber("2x12").depth == 286.0
    assert lumber("1x6").thickness == 19.0
    # within 1 mm of the inch values (1-1/2", 3-1/2", 11-1/4")
    assert lumber("2x4").thickness == pytest.approx(1.5 * 25.4, abs=0.2)
    assert lumber("2x12").depth == pytest.approx(11.25 * 25.4, abs=0.3)
    with pytest.raises(UnknownSize):
        lumber("2x5")


def test_stud_spacings_and_r602_3_5():
    assert STUD_SPACINGS['16" o.c.'] == pytest.approx(406.4)
    assert STUD_SPACINGS['24" o.c.'] == pytest.approx(609.6)
    assert max_stud_spacing("2x4", "roof") == (
        pytest.approx(609.6),
        pytest.approx(3048.0),
    )
    assert max_stud_spacing("2x4", "1 floor")[0] == pytest.approx(406.4)
    assert max_stud_spacing("2x4", "2 floors") is None
    assert max_stud_spacing("2x6", "2 floors")[0] == pytest.approx(406.4)
    with pytest.raises(UnknownCode):
        max_stud_spacing("2x4", "3 floors")


def test_header_table_values():
    # 2018 IRC R602.7(1), roof and ceiling, 24 ft building: 2-2x8 spans 5'-9" with 1 jack
    span, nj = HEADER_SPANS_EXTERIOR["2-2x8"][1]
    assert span == pytest.approx(ft(5, 9))
    assert nj == 1
    assert HEADER_SPANS_EXTERIOR["4-2x12"][0][0] == pytest.approx(ft(15, 3))


def test_header_for_lightest_and_fill():
    # 3'-0" rough opening in a 2x4 wall, 24 ft building: 2-2x4 spans 3'-1"
    h = header_for(ft(3, 0), 89.0, ft(24))
    assert (h.size, h.jacks, h.building_width_ft) == ("2-2x4", 1, 24)
    # fill: the deepest table header that fits 240 mm
    h = header_for(ft(3, 0), 89.0, ft(24), max_depth=240.0, fill=True)
    assert h.size == "2-2x10"
    # 3 plies only fit a 2x6 wall
    h6 = header_for(ft(9, 0), 140.0, ft(24))
    assert h6.plies == 3 and h6.size in ("3-2x12",)
    with pytest.raises(HeaderSizingError):
        header_for(
            ft(9, 0), 89.0, ft(24)
        )  # 2-2x12 spans 8'-1": too short in a 2x4 wall
    with pytest.raises(HeaderSizingError):
        header_for(1000, 89.0, ft(40))


def test_door_and_window_tables():
    lw, lh, row, roh, fam = DOOR_SIZES["3'0\" x 6'8\""]
    assert (lw, lh) == (pytest.approx(914.4), pytest.approx(2032.0))
    assert row == pytest.approx(lw + 2 * 25.4) and roh == pytest.approx(lh + 2.5 * 25.4)
    # DIN 18101: Nennmaß 885 x 2010 -> rebated leaf 860 x 1985
    assert DOOR_SIZES["DIN 885x2010"][:4] == (860.0, 1985.0, 885.0, 2010.0)
    assert WINDOW_SIZES["3050"][:2] == (pytest.approx(914.4), pytest.approx(1524.0))
    assert WINDOW_SIZES["1010x1260"][:2] == (1000.0, 1250.0)


@pytest.mark.parametrize("name", list(SECTIONS))
def test_section_table_matches_published_area(name):
    from cadbuildr.architecture.construction import Column

    c = Column(name, 1000, base_plate=False)
    assert c.section_area == pytest.approx(SECTIONS[name].area, rel=0.01)

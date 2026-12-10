"""cadbuildr-architecture: elevations, sections, ISO 128 pens, sheets, permit sets."""

import re

import pytest

from cadbuildr.architecture import ArchitectureError, Building
from cadbuildr.architecture.codes import UnknownCodeValue
from cadbuildr.architecture.drawings import (
    ISO_128_SERIES,
    PENS,
    PenSet,
    TitleBlock,
    fit,
)


@pytest.fixture(scope="module")
def house():
    return Building(width=10000, depth=8000, storeys=2, roof="gable", code="UK",
                    rooms=[("Main", 32.0), ("Second", 22.0)], corridor=False)  # fmt: skip


def test_iso_128_pens():
    # ISO 128 series and line groups 0.5 (<= A2) / 0.7 (A1, A0) [S40][S41]
    assert PENS["0.5"].wide == 0.5 and PENS["0.5"].narrow == 0.25
    assert PENS["0.7"].narrow == 0.35
    for p in (PENS["0.5"], PENS["0.7"]):
        assert {p.wide, p.medium, p.narrow, p.extra} <= set(ISO_128_SERIES)
    with pytest.raises(ArchitectureError):
        PenSet.for_group(0.35)


def test_elevation_and_section(house):
    s = house.elevation_svg("south")
    # pens at 1:100: 0.25 mm narrow = 25 model mm
    assert 'stroke-width="25.00"' in s and 'stroke-width="50.00"' in s
    assert ">10000<" in s and ">2700<" in s  # overall and storey chains
    assert s.count("<polygon") >= 1 + 4  # roof + openings
    e = house.elevation_svg("east")
    assert ">8000<" in e
    sec = house.section_svg()
    assert ">300<" in sec and "+0.200" in sec  # cut walls, first floor level
    with pytest.raises(ArchitectureError, match="facade"):
        house.elevation_svg("up")
    m = Building(
        width=10000, depth=8000, roof="mansard", upper_pitch=20, stair=False, code="UK"
    )
    with pytest.raises(ArchitectureError, match="not drawn yet"):
        m.section_svg()


def test_fit_picks_scale_from_extent():
    assert fit((10000, 8000)) == ("A3", 50)
    assert fit((50000, 20000)) == ("A2", 100)
    assert fit((50000, 20000), "A4")[1] == 200  # a 50 m shed on A4 needs 1:200
    with pytest.raises(ArchitectureError):
        fit((900000, 900000))


def test_title_block_iso_7200():
    tb = TitleBlock(title="x")
    f = tb.check()[0]
    assert f.ok is False and "created_by" in f.limit
    full = TitleBlock(*["v"] * 8)
    assert full.check()[0].ok


def test_permit_sets(house):
    uk = house.permit_set(
        created_by="a", approved_by="b", legal_owner="c", date_of_issue="d"
    )
    assert [s.id for s in uk.sheets] == ["P01", "P02", "E01", "S01"]
    assert uk.check()[0].ok and "location plan" in uk.missing[0]
    svg = uk.sheets[0].svg()
    w = float(re.search(r'width="([\d.]+)mm"', svg).group(1))
    assert w in (420.0, 594.0, 297.0, 841.0)
    us = house.permit_set("IBC")
    assert [s.id for s in us.sheets][:2] == ["A-101", "A-102"]  # NCS [S45]
    assert any(s.id == "A-301" for s in us.sheets)
    fr = house.permit_set("FR")
    assert [s.id for s in fr.sheets] == ["PCMI3", "PCMI5"]  # Cerfa 13406 [S46]
    de = house.permit_set("DE")
    assert all(s.scale <= 100 for s in de.sheets)  # Bauzeichnungen 1:100 [S49]

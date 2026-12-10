"""Library configurables: manifest, DAG builds, named errors, tables."""

import pytest

from cadbuildr.foundation.dag_utils import show_dag
from cadbuildr.foundation.library import get_manifest
from cadbuildr.foundation.library.evaluate import evaluate
from cadbuildr.architecture.timber import (
    LUMBER_SIZES,
    DimensionalLumber,
    GlulamBeam,
    SheathingSheet,
    get_lumber_dimension,
    timber_grade,
    timber_material,
)


def test_manifest_lists_configurables() -> None:
    m = get_manifest("cadbuildr.architecture.timber")
    assert m["library"]["id"] == "architecture.timber"
    items = {i["cls"]: i for i in m["items"]}
    assert set(items) == {
        "DimensionalLumber",
        "GlulamBeam",
        "SheathingSheet",
        "StudWall",
        "Deck",
    }
    assert m["toolbar"]["tab"] == "Timber"
    assert {s["label"] for s in m["toolbar"]["sections"]} == {
        "Lumber",
        "Panels",
        "Walls",
        "Decks",
    }
    size = {i["name"]: i["widget"] for i in items["DimensionalLumber"]["inputs"]}[
        "size"
    ]
    assert size["options"] == list(LUMBER_SIZES)
    assert {"start", "end_a", "end_b", "top", "face_px"} <= set(
        items["DimensionalLumber"]["anchors"]
    )


@pytest.mark.parametrize(
    "item, inputs",
    [
        ("architecture.timber:DimensionalLumber", {"size": "2x10", "length": 3658}),
        ("architecture.timber:DimensionalLumber", {"size": "45x145mm", "grade": "C24"}),
        ("architecture.timber:GlulamBeam", {"width": 115, "depth": 360, "grade": "GL28h"}),
        ("architecture.timber:SheathingSheet", {"thickness": 18, "product": "Plywood"}),
        ("architecture.timber:StudWall", {"length": 2400, "spacing": 600, "sheathing": True}),
    ],
)
def test_eval_builds_a_dag(item, inputs) -> None:
    result = evaluate({"item": item, "inputs": inputs})
    assert result["ok"], result


@pytest.mark.parametrize("cls", [DimensionalLumber, GlulamBeam, SheathingSheet])
def test_parts_build_dags(cls) -> None:
    assert show_dag(cls())["DAG"]


def test_named_errors() -> None:
    with pytest.raises(KeyError, match="did you mean"):
        timber_grade("C25")
    with pytest.raises(ValueError, match="depth"):
        GlulamBeam(width=200, depth=150)
    with pytest.raises(ValueError, match="trim_width"):
        SheathingSheet(trim_width=2000)


def test_tables_and_units() -> None:
    d = get_lumber_dimension("2x14_beam")  # longest-prefix match, not "2x1…"
    assert d.nominal == "2x14"
    assert get_lumber_dimension("45x145mm").depth_mm == pytest.approx(145)
    # iy is the strong axis (on edge): t·d³/12
    assert d.iy_m4 > d.iz_m4
    props = d.section_properties()
    assert props.iy == pytest.approx(d.iy_m4 * 1e12)
    c24 = timber_grade("C24")
    assert c24["fb"] == pytest.approx(0.8 * 24 / 1.3)
    assert timber_material("SPF No.2").young_modulus == pytest.approx(
        1.4e6 * 6894.76, rel=1e-6
    )
    beam = DimensionalLumber(size="2x6", length=1000)
    assert beam.mass_kg == pytest.approx(38.1 * 139.7 * 1000 * 1e-9 * 450)

"""Library configurables: manifest, DAG builds, tables vs published values."""

import pytest

from cadbuildr.foundation.dag_utils import show_dag
from cadbuildr.foundation.library import get_manifest
from cadbuildr.foundation.library.evaluate import evaluate
from cadbuildr.architecture.steel import (
    HOLLOW_SECTIONS,
    I_SECTIONS,
    BasePlate,
    HollowSection,
    PortalFrame,
    RolledBeam,
    SteelBeam,
    SteelPlate,
    steel_material,
    steel_section,
)
from cadbuildr.analysis import AnalysisModel, IdealizationContext, Node


def test_manifest_lists_configurables_with_sections() -> None:
    m = get_manifest("cadbuildr.architecture.steel")
    assert m["library"]["id"] == "architecture.steel"
    items = {i["cls"]: i for i in m["items"]}
    assert set(items) == {
        "RolledBeam",
        "HollowSection",
        "SteelPlate",
        "BasePlate",
        "PortalFrame",
        "PitchedPortalFrame",
    }
    assert m["toolbar"]["tab"] == "Steel"
    labels = {s["label"] for s in m["toolbar"]["sections"]}
    assert labels == {"Sections", "Plates", "Connections", "Frames"}
    beam = items["RolledBeam"]
    widgets = {i["name"]: i["widget"] for i in beam["inputs"]}
    assert widgets["section"]["options"] == list(I_SECTIONS)
    assert widgets["length"]["unit"] == "mm"
    assert {"start", "end_a", "end_b", "top", "bottom"} <= set(beam["anchors"])
    assert any(i["description"] for i in beam["inputs"])
    bolts = [i for i in items["BasePlate"]["interfaces"] if i["type"] == "ScrewHole"]
    assert len(bolts) == 4 and {b["group"] for b in bolts} == {"anchor_bolts"}


@pytest.mark.parametrize(
    "item, inputs",
    [
        ("architecture.steel:RolledBeam", {"section": "HEB 240", "length": 2500}),
        ("architecture.steel:RolledBeam", {"section": "W12x26", "grade": "A992"}),
        ("architecture.steel:HollowSection", {"section": "RHS 200x100x8"}),
        ("architecture.steel:SteelPlate", {"thickness": 15}),
        ("architecture.steel:BasePlate", {"bolt": "M24", "size": 400}),
        ("architecture.steel:PortalFrame", {"span": 8000, "base": "pinned"}),
    ],
)
def test_eval_builds_a_dag(item, inputs) -> None:
    result = evaluate({"item": item, "inputs": inputs})
    assert result["ok"], result


@pytest.mark.parametrize("cls", [RolledBeam, HollowSection, SteelPlate, BasePlate])
def test_parts_build_dags(cls) -> None:
    dag = show_dag(cls())
    assert dag["DAG"]


def test_named_errors() -> None:
    with pytest.raises(KeyError, match="did you mean"):
        steel_section("IPE 201")
    with pytest.raises(ValueError, match="edge"):
        BasePlate(size=200, bolt="M24", edge=20)
    with pytest.raises(ValueError, match="span"):
        PortalFrame(span=150, column="HEB 200")


def test_w_shape_and_hss_properties_vs_published() -> None:
    # AISC Manual W8x31: A = 9.13 in², Ix = 110 in⁴ (no fillets here: a few % low)
    w = steel_section("W8x31")
    assert 0.95 < w.area / (9.13 * 25.4**2) <= 1.0
    assert 0.95 < w.iy / (110 * 25.4**4) <= 1.0
    # EN 10219 SHS 100x100x6: A = 21.4 cm² (rounded corners); sharp corners are above
    shs = steel_section("SHS 100x100x6")
    assert 1.0 < shs.area / 2140 < 1.08
    assert len(HOLLOW_SECTIONS) >= 14 and len(I_SECTIONS) >= 45


def test_member_mass_and_material() -> None:
    beam = RolledBeam(section="IPE 300", length=6000)
    assert beam.mass_kg == pytest.approx(42.2 * 6, rel=0.01)  # 42.2 kg/m tabulated
    assert steel_material("A992").young_modulus == pytest.approx(200e9)


def test_legacy_member_from_section_uses_table_and_grade() -> None:
    b = SteelBeam.from_section(
        "HEA 200",
        id="b1",
        start_node=Node("a", 0, 0, 0),
        end_node=Node("b", 4, 0, 0),
        grade="S275",
    )
    m = AnalysisModel()
    b.to_analysis_model(m, IdealizationContext())
    assert m.materials["S275"].young_modulus == pytest.approx(210e9)
    assert m.sections["HEA 200"].area == pytest.approx(
        steel_section("HEA 200").area * 1e-6
    )
    assert m.sections["HEA 200"].j < m.sections["HEA 200"].iz

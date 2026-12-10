"""Rooms, the demo house end to end, and the library manifest / evaluate contract."""

import math

import numpy as np
import pytest

from cadbuildr.architecture.construction import (
    DemoHouse,
    FloorPlan,
    LayoutError,
    Room,
    Window,
    gable_ceiling,
)
from cadbuildr.foundation import show_dag
from cadbuildr.foundation.compute_functions import tf_in_component
from cadbuildr.foundation.library import discover, evaluate, get_manifest
from cadbuildr.foundation.library.registry import call_configurable

ROOT = "cadbuildr.architecture.construction"


def pos(node, asm):
    frame = node.anchor.frame if hasattr(node, "anchor") else node.frame
    return np.array(tf_in_component(frame, asm)[0])


def test_room_area_volume_flat():
    r = Room.rect("Bed", 0, 0, "12'", "10'", use="bedroom", ceiling="8'")
    assert r.area == pytest.approx(12 * 10 * 304.8**2)
    assert r.volume == pytest.approx(r.area * 8 * 304.8)
    assert r.perimeter == pytest.approx(44 * 304.8)
    # a bedroom without an egress opening fails R310
    assert {i["code"] for i in r.issues()} == {"architecture.egress_missing"}
    r.windows.append(Window("3050", "casement"))
    r.windows[0].sill_height = 610.0
    assert r.issues() == []


def test_room_small_and_low():
    tiny = Room.rect("Den", 0, 0, 2000, 3000, use="living", ceiling=2000)
    found = {i["code"] for i in tiny.issues()}
    assert found == {
        "architecture.room_area",
        "architecture.room_dimension",
        "architecture.ceiling_height",
    }
    kitchen = Room.rect("Galley", 0, 0, 1800, 3000, use="kitchen", ceiling=2438)
    assert kitchen.issues() == []  # kitchens are exempt from R304.1 / R304.2


def test_vaulted_room_volume_matches_the_gable_prism():
    # 6 m wide, eaves at 2.4 m, 12:12: a pentagon prism
    f = gable_ceiling(0.0, 6000.0, 2400.0, 1.0)
    r = Room.rect("Hall", 0, 0, 4000, 6000, ceiling=f)
    exact = 4000 * (6000 * 2400 + 3000 * 3000)  # rectangle + triangle (rise 3 m)
    assert r.volume == pytest.approx(exact, rel=2e-3)
    # an attic room: only the part with >= 5 ft headroom counts (R304.3)
    attic = Room.rect(
        "Attic", 0, 0, 4000, 6000, use="loft", ceiling=gable_ceiling(0, 6000, 0.0, 1.0)
    )
    band = 6000 - 2 * 5 * 304.8
    assert attic.counted_area == pytest.approx(4000 * band, rel=0.02)


def test_floor_plan_schedule_and_names():
    plan = FloorPlan()
    plan.add(Room.rect("A", 0, 0, 3000, 3000))
    with pytest.raises(LayoutError):
        plan.add(Room.rect("A", 0, 0, 1000, 1000))
    s = plan.schedule()
    assert s["total_area_m2"] == pytest.approx(9.0)
    with pytest.raises(LayoutError):
        Room.rect("bad", 0, 0, 0, 10)


@pytest.fixture(scope="module")
def house():
    return DemoHouse()


def test_demo_house_builds_clean(house):
    dag = show_dag(house)
    errors = [i for i in dag["checks"] if i["severity"] == "error"]
    assert errors == []
    warnings = [i for i in dag["checks"] if i["severity"] == "warning"]
    assert warnings == []  # nothing placed by coordinates, no loose interface


def test_demo_house_layout(house):
    w = house.walls
    T = w["A"].thickness
    # the corners close: C's base at the back-right corner, D's at the back-left
    assert pos(w["C"].interface("base"), house) == pytest.approx([8000, 6000, 0])
    assert pos(w["D"].interface("base"), house) == pytest.approx([0, 6000 - T, 0])
    assert pos(w["B"].interface("end"), house)[1] == pytest.approx(6000 - T)
    # the stair reaches the loft floor at the loft edge
    head = pos(house.stair.interface("head"), house)
    assert head[2] == pytest.approx(house.loft_elevation)
    assert head[2] == pytest.approx(2467 + 235 + 18.3)
    # the roof sits on the front wall's top plate line
    assert pos(house.roof.interface("front"), house) == pytest.approx([0, 30.1, 2467])


def test_demo_house_report(house):
    rep = house.report()
    rooms = {r["room"]: r for r in rep["rooms"]}
    assert set(rooms) == {"Living", "Bedroom", "Bath", "Loft"}
    T, Ti = 182.8, 114.4
    assert rooms["Bedroom"]["area_m2"] == pytest.approx(
        (8000 - T - 4500 - Ti / 2) * (3400 - T) / 1e6, abs=0.01
    )
    assert rooms["Bath"]["volume_m3"] == pytest.approx(
        rooms["Bath"]["area_m2"] * 2.467, rel=1e-3
    )
    assert rooms["Loft"]["counted_area_m2"] >= 6.5
    assert rep["stair"]["risers"] == 14
    assert rep["roof"]["ridge"] == "2x12"
    assert rep["walls"]["A"]["openings"] == 3
    assert rep["concrete_m3"] > 7


def test_manifest_lists_every_item():
    items = discover(ROOT)
    ids = {i.id for i in items}
    for needed in (
        "architecture.construction:Wall",
        "architecture.construction:StudFrame",
        "architecture.construction:Door",
        "architecture.construction:Window",
        "architecture.construction:Stair",
        "architecture.construction:Roof",
        "architecture.construction:Guard",
        "architecture.construction:Slab",
        "architecture.construction:Column",
        "architecture.construction:Beam",
        "architecture.construction:DemoHouse",
    ):
        assert needed in ids
    m = get_manifest(ROOT)
    assert len(m["items"]) == len(items)


def _configurations():
    out = []
    for item in discover(ROOT):
        if item.kind == "operation" or item.cls == "DemoHouse":
            continue
        for name, inputs in item.presets.items():
            out.append(pytest.param(item.id, inputs, id=f"{item.cls}:{name}"))
    return out


@pytest.mark.parametrize("item_id, inputs", _configurations())
def test_every_configuration_builds(item_id, inputs):
    r = evaluate({"item": item_id, "inputs": inputs})
    assert r["ok"], r.get("error")


def test_evaluate_demo_house_by_id():
    # number inputs arrive as mm through evaluate (strings with units are a Python-call convenience)
    r = evaluate(
        {
            "item": "architecture.construction:DemoHouse",
            "inputs": {"length": 28 * 304.8, "depth": 22 * 304.8},
        }
    )
    assert r["ok"], r.get("error")
    assert [i for i in r["dag"]["checks"] if i["severity"] == "error"] == []

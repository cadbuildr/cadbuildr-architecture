"""Section tables vs published properties (AISC Manual, EN 10219) and holes."""

import pytest

from cadbuildr.architecture.steel import BasePlate, I_SECTIONS, steel_section
from cadbuildr.architecture.steel.connections import BoltGroup, bolt_group_check
from cadbuildr.architecture.steel.standards import BOLT_SIZES

IN2, IN4 = 25.4**2, 25.4**4


@pytest.mark.parametrize(
    "name, area_in2, ix_in4",
    [
        ("W8x31", 9.13, 110),
        ("W12x26", 7.65, 204),
        ("W14x30", 8.85, 291),
        ("W24x76", 22.4, 2100),
    ],
)
def test_w_shapes_with_k_des_fillets_match_aisc(name, area_in2, ix_in4) -> None:
    s = steel_section(name)
    assert s.area / IN2 == pytest.approx(area_in2, rel=0.01)
    assert s.iy / IN4 == pytest.approx(ix_in4, rel=0.01)
    assert I_SECTIONS[name]["r"] > 0


def test_hollow_sections_use_en10219_radii() -> None:
    s = steel_section("SHS 100x100x6")
    assert s.area == pytest.approx(2163, rel=0.005)  # EN 10219-2: 21.6 cm²
    assert s.iy / 1e4 == pytest.approx(311, rel=0.005)


def test_hole_clearances_en1090() -> None:
    assert BOLT_SIZES["M12"]["hole"] == 13
    assert [
        BOLT_SIZES[m]["hole"] - BOLT_SIZES[m]["d"] for m in ("M16", "M20", "M24", "M30")
    ] == [2, 2, 2, 3]
    plate = BasePlate(bolt="M24", size=400)
    assert plate.edge >= 1.2 * BOLT_SIZES["M24"]["oversize"]
    with pytest.raises(ValueError, match="1.2 x hole"):
        BasePlate(bolt="M24", edge=35)


def test_bearing_under_moment_takes_the_worse_orientation() -> None:
    # tight across the force (e2, gauge) but generous along it
    g = BoltGroup(rows=2, cols=2, pitch=120, gauge=60, e1=80, e2=30)
    concentric = bolt_group_check(g, 100e3, plate_t=6)
    with_moment = bolt_group_check(g, 100e3, moment=1.0, plate_t=6)
    assert with_moment.utilization > concentric.utilization

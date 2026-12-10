"""cadbuildr-architecture: steel portal-frame building blocks (``sheds``)."""

import pytest

pytest.importorskip("cadbuildr.architecture.steel")

from cadbuildr.foundation import Assembly  # noqa: E402

from cadbuildr.architecture import sheds  # noqa: E402
from cadbuildr.architecture.sheds import (  # noqa: E402
    PortalGeometry,
    SlabAndPads,
    grid_plan_svg,
    place_flybraces,
    place_frame_connections,
    place_gable_rails,
    place_portal_frame,
    place_purlins,
    place_roller_shutter,
    place_roof_bracing,
    place_side_rails,
    place_wall_bracing,
    portal_rules_of_thumb,
)

G = PortalGeometry(span=18000, eaves=6000, pitch=6)


def test_rules_of_thumb():
    assert all(f.ok for f in portal_rules_of_thumb(18000, 6000, 6, 6000, 1508))
    bad = {f.item: f.ok for f in portal_rules_of_thumb(10000, 6000, 12, 9000, 1900)}
    assert bad["portal span"] is False and bad["frame spacing"] is False
    assert bad["roof pitch"] is False and bad["purlin spacing"] is False


def test_grid_plan_draws_every_frame_line():
    svg = grid_plan_svg(18000, 4, 6000, 6, 1508)
    assert svg.startswith("<svg") and ">5<" in svg and ">6000<" in svg


def test_frame_purlins_and_rails():
    asm = Assembly()
    plate = place_portal_frame(asm, G, 0.0, label=0)
    assert plate.bolt == "M20" and len(plate.hole_positions) == 4
    p = place_purlins(asm, G, 0.0, 6000.0)
    assert p.spacing <= sheds.PURLIN_MAX_SPACING and p.per_slope >= 5
    assert p.count == 2 * p.per_slope + 1  # one shared ridge purlin
    r = place_side_rails(asm, G, 0.0, 6000.0)
    assert r.rows == 4 and r.count == 8
    assert r.levels(6000)[-1] == pytest.approx(6000 - r.depth / 2)


def test_connections_flybraces_and_bracing():
    asm = Assembly()
    fc = place_frame_connections(asm, G, 6000.0, label=1)
    # haunch 10 % of the span, as deep as the IPE 400 rafter [S152]
    assert (fc.haunch_length, fc.haunch_depth) == pytest.approx((1800, 400))
    # 2 eaves plates x 5 rows x 2 + apex 4 rows x 2
    assert len(fc.bolts) == 28
    p = place_purlins(asm, G, 0.0, 12000.0)
    assert place_flybraces(asm, G, 6000.0, p, fc.haunch_length, label=1) == 4
    assert place_roof_bracing(asm, G, 0.0, 6000.0) == 8
    assert place_wall_bracing(asm, G, 0.0, 6000.0, start=8) == 4


def test_slab_and_shutter_opening():
    slab = SlabAndPads([0.0, 18000.0], [0.0, 6000.0], -1000, 19000, -1000, 7000, 20.0)
    assert slab.top == pytest.approx(-20 - sheds.GROUT)
    asm = Assembly()
    op = place_roller_shutter(asm, G, 0.0, 9000.0)
    assert op.x1 - op.x0 == pytest.approx(4000 + 2 * sheds.SHUTTER_SIDE_ROOM)
    assert op.head > sheds.ROLLER_DOOR[1] + sheds.SHUTTER_HOOD_EST[1]
    r = place_side_rails(Assembly(), G, 0.0, 6000.0)
    # rails under the shutter head are split round the opening
    assert place_gable_rails(asm, G, r, -295.0, -1.0, opening=op) == 7


def test_named_sources():
    assert sheds.CONNECTION_BOLT == "M24" and sheds.END_PLATE >= 24  # P397 §10
    assert sheds.HEX["M24"] == (36, 15, 21.5)  # ISO 4014 / 4032
    assert sheds.SLAB >= 150  # [S153]
    assert sheds.FLYBRACE[0] >= 40  # P397 minimum 40 x 40

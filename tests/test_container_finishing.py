"""cadbuildr-architecture: the blocks that finish container boxes (stacking,
lining, glazing, fit-out placement, piers, grade, monopitch roof) and the
sheet / fit-out catalogue parts."""

import math
import pytest

pytest.importorskip("cadbuildr.architecture.steel")

from cadbuildr.architecture import cladding, fitout  # noqa: E402
from cadbuildr.foundation import Assembly  # noqa: E402

from cadbuildr.architecture.containers import (  # noqa: E402
    ISO_668,
    LINING,
    ROOF_PITCH,
    ContainerError,
    ContainerOpening as O,
    build_shell,
    fill_openings,
    furnish,
    grade_pad,
    line_shell,
    mono_roof,
    pier_foundation,
    stack_origin,
)

BOX = ISO_668["1CC"]


def test_sheet_profiles_and_sheet():
    p = cladding.FALK_1000_32  # cover 1000, 32 high, 6 ribs at 166.7 [S138]
    assert (p.cover, p.height) == (1000, 32)
    assert p.pitch == pytest.approx(1000 / 6)
    assert "crest" in p.estimated
    assert cladding.LYSAGHT_SPANDEK.pitch == 175  # 700 / 4 [S139]
    s = cladding.TrapezoidalSheet(width=1000, length=2000)
    assert s.ribs == 6
    pts = cladding.profile_points(p, 1000.0)
    xs = [x for x, _ in pts]
    assert min(xs) == 0 and max(xs) == pytest.approx(1000)
    assert max(z for _, z in pts) == pytest.approx(32)
    with pytest.raises(Exception, match="rib webs"):
        cladding.SheetProfile("bad", 1000, 30, 100, 60, 50, 0.5, "x")
    with pytest.raises(Exception, match="sheet profile"):
        cladding.sheet_profile("nope")


def test_catalogue_sizes():
    # METOD 80 + 800 + EKBACKEN 28 = 908 worktop [S143]
    assert fitout.WORKTOP_HEIGHT == 908
    assert fitout.KitchenRun(units=3).length == 1800
    assert (fitout.WC_PROJECTION, fitout.WC_WIDTH, fitout.WC_HEIGHT) == (650, 365, 790)
    assert fitout.Bed().length == 2090 and fitout.Sofa().width == 1800
    assert fitout.DiningTable().length == 1250
    # footing >= max(width / 3, 6 in) [S149]
    assert fitout.FOOTING_THICK == pytest.approx(965 / 3)
    pf = fitout.PierFooting(piers=2, spacing=162)
    assert pf.pier_ys == [-81, 81]


def test_exterior_stair_meets_the_irc():
    st = fitout.ExteriorStair(rise=3014, code="IRC", reach=150)
    assert all(f.ok for f in st.check())
    assert st.plan.risers == 16 and st.plan.going == 254  # R311.7 [S6]
    assert 864 <= st.guard_flight <= 965 and st.guard_landing >= 914
    assert fitout.TREAD_DEPTH >= st.plan.going  # nosing overlap [S148]
    with pytest.raises(Exception):
        fitout.ExteriorStair(rise=5000)  # one flight only (12 ft cap)


def test_stack_origin_is_side_by_side_and_casting_on_casting():
    # two 1CC boxes along Y, two levels: the upper box on the lower one's
    # castings (same S x P [S20]), the stack on a plinth
    assert stack_origin(BOX, 0, 0, 2) == (0.0, -1219.0, 0.0)
    assert stack_origin(BOX, 1, 1, 2, plinth=300) == (0.0, 1219.0, 300 + 2591)
    with pytest.raises(ContainerError, match="not in"):
        stack_origin(BOX, 2, 0, 2)


def test_piers_grade_and_roof_over_a_row():
    asm = Assembly()
    n = pier_foundation(asm, BOX, 2, fitout.PIER_ABOVE_GRADE_EST)
    assert n == 6  # 2 ends x (south, shared, north) casting lines
    grade_pad(asm, BOX, 2, south_extra=1000)
    roof = mono_roof(asm, BOX, 2, z_top=2 * 2591)
    assert roof["pitch"] == ROOF_PITCH == 5 and roof["high"] > roof["low"]
    rise = roof["high"] - roof["low"]
    run = 2 * 2438 + 300 + 100
    assert math.degrees(math.atan2(rise, run)) == pytest.approx(5, abs=0.01)


def test_lining_glazing_and_furnishing_a_shell():
    asm = Assembly()
    plan = build_shell(asm, BOX, openings=[O.door(1500), O.window(4200),
                                           O.passage(3029, wall="north")])  # fmt: skip
    n0 = len(asm.components)
    inner = line_shell(asm, plan)
    assert inner == pytest.approx(20 + 2 + LINING)  # corrugation + sheet + lining
    assert LINING == pytest.approx(63.5)  # 51 foam + 12.5 board [S151]
    fill_openings(asm, plan)  # a door and a window; the passage stays open
    assert len(asm.components) == n0 + 3
    xi = BOX.length / 2 - inner
    furnish(asm, plan, [(fitout.Bed(), "E", 0.0), (fitout.DiningTable(), "table", (0, 0)),
                        ("partition", -xi + 2100.0, (-500.0, 400.0))], inner)  # fmt: skip
    assert len(asm.components) == n0 + 6
    with pytest.raises(ContainerError, match="wall must be"):
        furnish(asm, plan, [(fitout.Bed(), "up", 0.0)], inner)
    with pytest.raises(ContainerError, match="kind"):
        build_shell(Assembly(), BOX, openings=[O("south", 2000, 900, 900, 0, "hatch")])

"""cadbuildr-architecture: ISO container shells, stacking."""

import pytest

pytest.importorskip("cadbuildr.architecture.steel")

from cadbuildr.architecture.containers import (  # noqa: E402
    CASTING,
    ISO_668,
    ContainerError,
    ContainerOpening as O,
    ContainerShell,
    Corrugation,
    pick_frame_section,
    stack_origin,
)


def test_iso_668_sizes_and_castings():
    # ISO 668 Table 2 / Annex A [S20]: 1CC 6058 x 2438 x 2591, S x P 5853 x 2259
    s = ISO_668["1CC"]
    assert (s.length, s.width, s.height) == (6058, 2438, 2591)
    assert (s.s, s.p) == (5853, 2259)
    assert ISO_668["1AAA"].height == 2896 and ISO_668["1EEE"].length == 13716
    assert ISO_668["1D"].s == 2787
    # the ISO 1161 top-aperture centres reproduce S x P within 2 mm [S27]
    assert s.length - 2 * 101.5 == pytest.approx(s.s, abs=2)
    assert s.width - 2 * 89 == pytest.approx(s.p, abs=1)
    assert CASTING == (178, 162, 118)  # [S28]
    with pytest.raises(ContainerError, match="ISO 668"):
        ContainerShell("2CC")


def test_shell_checks_internal_size_and_doors():
    c = ContainerShell("1AAA")
    by = {f.item: f for f in c.check()}
    assert by["internal width"].ok  # >= 2330 [S20]
    assert by["door opening width"].value == pytest.approx(2286)
    assert by["door opening height"].ok  # >= 2566 HC [S20]


def test_openings_capped_at_half_a_wall_and_framed():
    c = ContainerShell("1CC", openings=[O.door(1500), O.window(4200)])
    fr = c.plan.frames
    assert len(fr) == 2
    for f in fr:
        assert 2 * f["area"] >= f["removed"]  # steel >= steel removed [S35]
    south = [f for f in c.check() if f.item == "south wall openings"][0]
    assert south.ok and south.value <= 50
    with pytest.raises(ContainerError, match="50%"):
        ContainerShell(
            "1CC", openings=[O.window(1500, width=1600), O.window(4300, width=1600)]
        )
    with pytest.raises(ContainerError, match="corner post"):
        ContainerShell("1CC", openings=[O.window(200)])
    with pytest.raises(ContainerError, match="rail"):
        ContainerShell("1CC", openings=[O.window(3000, sill=1600)])
    with pytest.raises(ContainerError, match="doors"):
        ContainerShell("1CC", openings=[O.window(1200, "east", width=800)])
    with pytest.raises(ContainerError, match="overlap"):
        ContainerShell("1CC", openings=[O.window(2000), O.window(2600)])


def test_frame_section_and_corrugation():
    sec, area = pick_frame_section(2000)
    assert 2 * area >= 2000
    with pytest.raises(ContainerError, match="pitch"):
        Corrugation(pitch=200)
    assert Corrugation().developed == pytest.approx(1.10, abs=0.01)


def test_containers_stack_casting_on_casting():
    s = ISO_668["1CC"]
    origins = [stack_origin(s, b, lv, 2) for lv in range(2) for b in range(2)]
    assert {o[2] for o in origins} == {0, 2591}
    assert {o[1] for o in origins} == {-1219, 1219}
    with pytest.raises(ContainerError, match="not in"):
        stack_origin(s, 1, 0, 1)

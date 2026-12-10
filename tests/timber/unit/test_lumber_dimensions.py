from cadbuildr.architecture.timber import get_lumber_dimension


def test_lumber_dimensions_support_imperial_and_metric_aliases() -> None:
    d_imperial = get_lumber_dimension("2x4")
    d_metric = get_lumber_dimension("38x89mm")

    assert d_imperial.nominal == "2x4"
    assert d_metric.nominal == "2x4"
    assert d_imperial.thickness_in == 1.5
    assert d_imperial.depth_in == 3.5
    assert d_imperial.area_m2 > 0.0

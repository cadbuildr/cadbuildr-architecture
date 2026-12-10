"""0.2.0 layout: the optional analysis engine, item ids."""

import subprocess
import sys


def test_top_level_import_does_not_need_the_analysis_engine():
    code = (
        "import sys, cadbuildr.architecture as a\n"
        "a.Building; a.StudFrame; a.construction.Door\n"
        "assert 'cadbuildr.analysis' not in sys.modules, 'analysis imported'\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test_construction_names_keep_their_own_ids():
    from cadbuildr.architecture import Door as BuildingDoor
    from cadbuildr.architecture.construction import Door as FramedDoor

    assert BuildingDoor is not FramedDoor
    assert FramedDoor.__library_item__.id == "architecture.construction:Door"
    assert BuildingDoor.__library_item__.id == "architecture:Door"

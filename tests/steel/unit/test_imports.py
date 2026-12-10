from cadbuildr.analysis.core.geometry import Node
from cadbuildr.architecture.steel import SteelBeam, SteelColumn, SteelFrame


def test_metal_package_imports() -> None:
    assert SteelFrame is not None


def test_member_classes_exist() -> None:
    beam = SteelBeam(
        id="b1",
        start_node=Node(id="n1", x=0.0, y=0.0, z=0.0),
        end_node=Node(id="n2", x=1.0, y=0.0, z=0.0),
    )
    column = SteelColumn(
        id="c1",
        start_node=Node(id="n3", x=0.0, y=0.0, z=0.0),
        end_node=Node(id="n4", x=0.0, y=0.0, z=3.0),
    )
    assert beam.id == "b1"
    assert column.id == "c1"

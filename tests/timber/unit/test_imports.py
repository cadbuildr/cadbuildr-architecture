from cadbuildr.architecture.timber import Node, SheathingPanel, StickFramedHouse, Stud


def test_wood_package_imports() -> None:
    assert StickFramedHouse is not None


def test_component_classes_exist() -> None:
    stud = Stud(id="s1", start_node=Node(id="n1", x=0.0, y=0.0, z=0.0), end_node=Node(id="n2", x=0.0, y=0.0, z=2.5))
    panel = SheathingPanel(id="p1", node_ids=("n1", "n3", "n4", "n2"))
    assert stud.id == "s1"
    assert panel.id == "p1"

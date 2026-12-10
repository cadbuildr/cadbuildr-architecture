import importlib.util

import pytest

from cadbuildr.analysis.backends import solve_static
from cadbuildr.analysis.core import (
    AnalysisModel,
    BeamElement,
    LoadCase,
    MaterialModel,
    NodalLoad,
    Node,
    SectionModel,
    SupportCondition,
)
from cadbuildr.architecture.steel import HBeamDimensions


@pytest.mark.skipif(
    importlib.util.find_spec("gmsh") is None, reason="gmsh is not installed"
)
def test_h_beam_gmsh_mesh_and_basic_deformation() -> None:
    import gmsh

    dims = HBeamDimensions(
        length=1.5,
        total_height=0.3,
        flange_width=0.2,
        web_thickness=0.012,
        flange_thickness=0.02,
    )

    gmsh.initialize()
    try:
        gmsh.model.add("simple_h_beam")
        occ = gmsh.model.occ

        occ.addBox(
            0.0,
            -dims.flange_width / 2.0,
            dims.total_height / 2.0 - dims.flange_thickness,
            dims.length,
            dims.flange_width,
            dims.flange_thickness,
        )
        occ.addBox(
            0.0,
            -dims.flange_width / 2.0,
            -dims.total_height / 2.0,
            dims.length,
            dims.flange_width,
            dims.flange_thickness,
        )
        occ.addBox(
            0.0,
            -dims.web_thickness / 2.0,
            -dims.total_height / 2.0 + dims.flange_thickness,
            dims.length,
            dims.web_thickness,
            dims.total_height - 2.0 * dims.flange_thickness,
        )
        occ.synchronize()

        gmsh.option.setNumber("Mesh.CharacteristicLengthMin", 0.04)
        gmsh.option.setNumber("Mesh.CharacteristicLengthMax", 0.08)
        gmsh.model.mesh.generate(3)
        node_tags, _, _ = gmsh.model.mesh.getNodes()
        assert len(node_tags) > 0

        model = AnalysisModel()
        model.add_node(Node(id="n1", x=0.0, y=0.0, z=0.0))
        model.add_node(Node(id="n2", x=dims.length, y=0.0, z=0.0))
        model.add_material(
            MaterialModel(name="steel", young_modulus=200e9, density=7850.0)
        )
        model.add_section(
            SectionModel(
                name="h_beam_equivalent",
                area=0.006,
                iy=2.2e-5,
                iz=8.0e-6,
                j=4.0e-6,
            )
        )
        model.beam_elements.append(
            BeamElement(
                id="e1",
                start_node_id="n1",
                end_node_id="n2",
                material="steel",
                section="h_beam_equivalent",
            )
        )
        model.supports.append(SupportCondition(node_id="n1"))
        model.add_load_case(
            LoadCase(name="tip_load", nodal_loads=[NodalLoad(node_id="n2", fz=-1000.0)])
        )

        result = solve_static(model, "tip_load")
        assert "n2" in result.displacements_by_node
        assert result.displacements_by_node["n2"][2] < 0.0
    finally:
        gmsh.finalize()

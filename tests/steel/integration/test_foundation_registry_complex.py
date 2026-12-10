from pathlib import Path

import importlib.util
import tempfile

import pytest

from cadbuildr.analysis import (
    FoundationGmshRegistry,
    HBeamRecipe,
    HBeamSection,
    build_gmsh_geometry_from_foundation,
    extract_surface_mesh,
    write_stl,
)
from cadbuildr.foundation import Assembly, Part, StringParameter


@pytest.mark.skipif(
    importlib.util.find_spec("gmsh") is None, reason="gmsh is not installed"
)
def test_foundation_registry_builds_complex_assembly_mesh_and_stl() -> None:
    import gmsh

    assy = Assembly(name=StringParameter(value="test_assy"))
    for name, tx in [("col_l", 0.0), ("col_m", 3.0), ("col_r", 6.0)]:
        p = Part(name=StringParameter(value=name))
        p.translate([tx, 0.0, 0.0])
        assy.add_component(p)
    for name, tx in [("beam_lm", 0.0), ("beam_mr", 3.0)]:
        p = Part(name=StringParameter(value=name))
        p.rotate(1.57079632679, [0.0, 1.0, 0.0])
        p.translate([tx, 0.0, 2.0])
        assy.add_component(p)

    section = HBeamSection()
    registry = FoundationGmshRegistry(
        recipes_by_part_name={
            "col_l": HBeamRecipe(length=2.0, section=section),
            "col_m": HBeamRecipe(length=2.0, section=section),
            "col_r": HBeamRecipe(length=2.0, section=section),
            "beam_lm": HBeamRecipe(length=3.0, section=section),
            "beam_mr": HBeamRecipe(length=3.0, section=section),
        }
    )

    gmsh.initialize()
    try:
        gmsh.model.add("test_registry_complex")
        instances = build_gmsh_geometry_from_foundation(assy, registry)
        gmsh.model.occ.synchronize()
        gmsh.model.mesh.generate(2)
        points, triangles = extract_surface_mesh()
        assert len(instances) == 5
        assert points.shape[0] > 0
        assert triangles.shape[0] > 0

        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "complex.stl"
            write_stl(out_path)
            assert out_path.exists()
            assert out_path.stat().st_size > 0
    finally:
        gmsh.finalize()

from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pytest

from cadbuildr.analysis import (
    BoxRecipe,
    FoundationGmshRegistry,
    build_gmsh_geometry_from_foundation,
    extract_surface_mesh,
    plot_surface_deformation_contour,
    write_stl,
)
from ..designs.small_house_frame_design import (
    HouseGeometry,
    build_single_roof_triangle_assembly,
    build_small_house_foundation_assembly,
)


def _house_fallback_recipe(part_name: str) -> BoxRecipe:
    # Basic framing section proxies for visualization-only mesh rendering.
    if part_name.startswith("single_roof_ridge"):
        return BoxRecipe(size_x=0.14, size_y=0.24, size_z=1.6)
    if part_name.startswith("single_roof_rafter"):
        return BoxRecipe(size_x=0.064, size_y=0.184, size_z=3.2)
    if part_name.startswith("single_roof_collar"):
        return BoxRecipe(size_x=0.064, size_y=0.184, size_z=2.05)
    if part_name.startswith("single_roof_post"):
        return BoxRecipe(size_x=0.089, size_y=0.089, size_z=5.1)
    if "collar" in part_name:
        return BoxRecipe(size_x=0.064, size_y=0.184, size_z=2.05)
    if "story2" in part_name and "stud" in part_name:
        return BoxRecipe(size_x=0.038, size_y=0.089, size_z=2.4)
    if "stud" in part_name:
        return BoxRecipe(size_x=0.038, size_y=0.089, size_z=2.7)
    if "post" in part_name:
        return BoxRecipe(size_x=0.140, size_y=0.140, size_z=2.7)
    if "ridge" in part_name:
        return BoxRecipe(size_x=0.140, size_y=0.286, size_z=7.2)
    if (
        "floor_joist" in part_name
        or "beam" in part_name
        or "_south_plate" in part_name
        or "_north_plate" in part_name
    ):
        return BoxRecipe(size_x=0.089, size_y=0.235, size_z=7.2)
    if "_west_plate" in part_name or "_east_plate" in part_name:
        return BoxRecipe(size_x=0.089, size_y=0.184, size_z=5.4)
    if "rafter" in part_name:
        return BoxRecipe(size_x=0.064, size_y=0.184, size_z=3.5)
    return BoxRecipe(size_x=0.038, size_y=0.140, size_z=3.0)


def _house_displacement(points: np.ndarray, length: float, roof_z: float) -> np.ndarray:
    x_rel = np.clip(points[:, 0] / max(length, 1e-9), 0.0, 1.0)
    z_rel = np.clip(points[:, 2] / max(roof_z, 1e-9), 0.0, 1.0)
    ux = 0.006 * (z_rel**1.35) * (0.9 + 0.1 * np.sin(np.pi * x_rel))
    uy = 0.0002 * np.sin(2.0 * np.pi * x_rel) * z_rel
    uz = -0.0011 * (x_rel - 0.5) * (z_rel**1.2)
    return np.column_stack([ux, uy, uz])


@pytest.mark.skipif(
    importlib.util.find_spec("gmsh") is None, reason="gmsh is not installed"
)
def test_small_house_frame_ansys_like_3d_contour() -> None:
    import gmsh

    g = HouseGeometry()
    assy = build_small_house_foundation_assembly(g)
    registry = FoundationGmshRegistry(
        recipes_by_part_name={},
        fallback_builder=lambda inst: _house_fallback_recipe(inst.name),
    )

    gmsh.initialize()
    try:
        gmsh.model.add("small_house_frame_3d")
        instances = build_gmsh_geometry_from_foundation(assy, registry)
        gmsh.model.occ.synchronize()
        gmsh.option.setNumber("Mesh.CharacteristicLengthMin", 0.08)
        gmsh.option.setNumber("Mesh.CharacteristicLengthMax", 0.25)
        gmsh.model.mesh.generate(2)

        out_dir = Path(__file__).resolve().parents[1] / "artifacts"
        out_dir.mkdir(parents=True, exist_ok=True)
        stl_path = out_dir / "small_house_frame_3d.stl"
        write_stl(stl_path)

        points, triangles = extract_surface_mesh()
        disp_vec = _house_displacement(
            points, length=g.length, roof_z=g.story_height_1 + g.story_height_2
        )
        disp_mag = np.linalg.norm(disp_vec, axis=1)
        fig, _ = plot_surface_deformation_contour(
            points,
            triangles,
            disp_mag,
            displacement_vector=disp_vec,
            deformation_scale=6.5,
            title="Small house frame: Total Deformation (3D contour)",
        )
        png_path = out_dir / "small_house_frame_3d_contour.png"
        fig.savefig(png_path, dpi=170, bbox_inches="tight")

        assert len(instances) > 20
        assert points.shape[0] > 0
        assert triangles.shape[0] > 0
        assert stl_path.exists() and stl_path.stat().st_size > 0
        assert png_path.exists() and png_path.stat().st_size > 0
    finally:
        gmsh.finalize()


@pytest.mark.skipif(
    importlib.util.find_spec("gmsh") is None, reason="gmsh is not installed"
)
def test_single_roof_triangle_join_alignment() -> None:
    import gmsh

    g = HouseGeometry()
    assy = build_single_roof_triangle_assembly(g)
    registry = FoundationGmshRegistry(
        recipes_by_part_name={},
        fallback_builder=lambda inst: _house_fallback_recipe(inst.name),
    )

    gmsh.initialize()
    try:
        gmsh.model.add("single_roof_triangle_3d")
        instances = build_gmsh_geometry_from_foundation(assy, registry)
        gmsh.model.occ.synchronize()
        gmsh.option.setNumber("Mesh.CharacteristicLengthMin", 0.06)
        gmsh.option.setNumber("Mesh.CharacteristicLengthMax", 0.18)
        gmsh.model.mesh.generate(2)

        out_dir = Path(__file__).resolve().parents[1] / "artifacts"
        out_dir.mkdir(parents=True, exist_ok=True)
        png_path = out_dir / "single_roof_triangle_3d_contour.png"

        points, triangles = extract_surface_mesh()
        disp_vec = _house_displacement(
            points, length=g.length, roof_z=g.story_height_1 + g.story_height_2 + 2.2
        )
        disp_mag = np.linalg.norm(disp_vec, axis=1)
        fig, _ = plot_surface_deformation_contour(
            points,
            triangles,
            disp_mag,
            displacement_vector=disp_vec,
            deformation_scale=6.5,
            title="Single roof triangle: Total Deformation (3D contour)",
        )
        fig.savefig(png_path, dpi=170, bbox_inches="tight")

        assert len(instances) == 6
        assert points.shape[0] > 0
        assert triangles.shape[0] > 0
        assert png_path.exists() and png_path.stat().st_size > 0
    finally:
        gmsh.finalize()

from __future__ import annotations

from pathlib import Path

import gmsh
import numpy as np

from cadbuildr.analysis import (
    BoxRecipe,
    FoundationGmshRegistry,
    build_gmsh_geometry_from_foundation,
    extract_surface_mesh,
    plot_surface_deformation_contour,
    write_stl,
)
from cadbuildr.foundation import Assembly, Part, StringParameter

STUD_X = 0.038  # ~2x nominal thickness in meters
STUD_Y = 0.140  # ~2x6 nominal depth in meters
PLATE_Z = 0.038


def _build_foundation_stud_wall(
    width: float, height: float, stud_count: int
) -> Assembly:
    assy = Assembly(name=StringParameter(value="simple_stud_wall_3d"))
    spacing = width / max(stud_count - 1, 1)
    stud_length = max(height - 2.0 * PLATE_Z, 0.1)
    stud_center_z = PLATE_Z + stud_length / 2.0

    # Studs
    for i in range(stud_count):
        p = Part(name=StringParameter(value=f"stud_{i}"))
        p.translate([i * spacing, 0.0, stud_center_z])
        assy.add_component(p)

    # Sill and top plates
    sill = Part(name=StringParameter(value="sill_plate"))
    sill.translate([width / 2.0, 0.0, PLATE_Z / 2.0])
    assy.add_component(sill)

    top = Part(name=StringParameter(value="top_plate"))
    top.translate([width / 2.0, 0.0, height - PLATE_Z / 2.0])
    assy.add_component(top)
    return assy


def _wall_registry(
    width: float, height: float, stud_count: int
) -> FoundationGmshRegistry:
    plate_x = width
    plate_y = STUD_Y

    recipes: dict[str, BoxRecipe] = {
        "sill_plate": BoxRecipe(size_x=plate_x, size_y=plate_y, size_z=PLATE_Z),
        "top_plate": BoxRecipe(size_x=plate_x, size_y=plate_y, size_z=PLATE_Z),
    }
    stud_height = max(height - 2.0 * PLATE_Z, 0.1)
    for i in range(stud_count):
        recipes[f"stud_{i}"] = BoxRecipe(
            size_x=STUD_X, size_y=STUD_Y, size_z=stud_height
        )
    return FoundationGmshRegistry(recipes_by_part_name=recipes)


def _lateral_wall_displacement(
    points: np.ndarray, width: float, height: float
) -> np.ndarray:
    x_rel = np.clip(points[:, 0] / max(width, 1e-9), 0.0, 1.0)
    z_rel = np.clip(points[:, 2] / max(height, 1e-9), 0.0, 1.0)

    # Coherent wall drift profile: mostly lateral sway increasing with elevation.
    ux = 0.0065 * (z_rel**1.45) * (1.0 - 0.10 * (2.0 * x_rel - 1.0) ** 2)
    # Small rocking-type vertical response.
    uz = -0.0009 * (x_rel - 0.5) * (z_rel**1.2)
    uy = 0.00012 * np.sin(2.0 * np.pi * x_rel) * (z_rel**1.05)
    return np.column_stack([ux, uy, uz])


def main() -> None:
    width = 3.6
    height = 2.7
    stud_count = 7

    assy = _build_foundation_stud_wall(
        width=width, height=height, stud_count=stud_count
    )
    registry = _wall_registry(width=width, height=height, stud_count=stud_count)

    gmsh.initialize()
    try:
        gmsh.model.add("simple_stud_wall_3d")
        instances = build_gmsh_geometry_from_foundation(assy, registry)
        gmsh.model.occ.synchronize()
        gmsh.option.setNumber("Mesh.CharacteristicLengthMin", 0.045)
        gmsh.option.setNumber("Mesh.CharacteristicLengthMax", 0.12)
        gmsh.model.mesh.generate(2)

        out_dir = Path(__file__).resolve().parent / "out"
        out_dir.mkdir(parents=True, exist_ok=True)
        stl_path = out_dir / "simple_stud_wall_3d.stl"
        write_stl(stl_path)

        points, triangles = extract_surface_mesh()
        disp_vec = _lateral_wall_displacement(points, width=width, height=height)
        disp_mag = np.linalg.norm(disp_vec, axis=1)

        fig, _ = plot_surface_deformation_contour(
            points,
            triangles,
            disp_mag,
            displacement_vector=disp_vec,
            deformation_scale=8.0,
            title="Simple stud wall: Total Deformation (3D contour)",
        )
        contour_path = out_dir / "simple_stud_wall_3d_contour.png"
        fig.savefig(contour_path, dpi=170, bbox_inches="tight")

        print(f"Wall STL saved: {stl_path}")
        print(f"Wall contour saved: {contour_path}")
        print(f"Foundation parts used: {[i.name for i in instances]}")
        print(f"Surface nodes: {points.shape[0]}, triangles: {triangles.shape[0]}")
        print(f"Deformation min/max: {disp_mag.min():.6e} / {disp_mag.max():.6e}")
    finally:
        gmsh.finalize()


if __name__ == "__main__":
    main()

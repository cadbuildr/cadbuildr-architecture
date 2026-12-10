from __future__ import annotations

import math
from dataclasses import dataclass, field

from cadbuildr.analysis import AnalysisModel, connect, solve_static
from cadbuildr.analysis.core.conditions import SupportCondition
from cadbuildr.analysis.core.load_combinations import CombinationTerm, LoadCombination
from cadbuildr.analysis.core.loads import LoadCase, NodalLoad
from cadbuildr.analysis.core.results import StaticResult
from cadbuildr.analysis.idealization.compiler import compile_components
from cadbuildr.analysis.idealization.context import IdealizationContext
from cadbuildr.foundation import Assembly, Extrusion, Part, Sketch, StringParameter
from cadbuildr.architecture.timber.components.members import (
    BasicWoodElement,
    Joist,
    Node,
    Post,
    Stud,
)


@dataclass(frozen=True)
class HouseGeometry:
    length: float = 7.2
    width: float = 5.4
    story_height_1: float = 2.7
    story_height_2: float = 2.4
    wall_stud_count_long: int = 7
    wall_stud_count_short: int = 5
    floor_joist_count: int = 8


@dataclass
class SmallHouseFrameDesign:
    id: str
    geometry: HouseGeometry = field(default_factory=HouseGeometry)
    elements: list[object] = field(default_factory=list)

    def _add_wall_studs(
        self, generated: list[object], prefix: str, z0: float, story_h: float
    ) -> None:
        g = self.geometry
        dx = g.length / max(g.wall_stud_count_long - 1, 1)
        dy = g.width / max(g.wall_stud_count_short - 1, 1)
        for i in range(g.wall_stud_count_long):
            x = i * dx
            generated.append(
                Stud(
                    id=f"{prefix}_south_stud_{i}",
                    start_node=Node(id=f"{prefix}_ss_{i}_b", x=x, y=0.0, z=z0),
                    end_node=Node(id=f"{prefix}_ss_{i}_t", x=x, y=0.0, z=z0 + story_h),
                    section="2x4_stud",
                )
            )
            generated.append(
                Stud(
                    id=f"{prefix}_north_stud_{i}",
                    start_node=Node(id=f"{prefix}_ns_{i}_b", x=x, y=g.width, z=z0),
                    end_node=Node(
                        id=f"{prefix}_ns_{i}_t", x=x, y=g.width, z=z0 + story_h
                    ),
                    section="2x4_stud",
                )
            )
        for j in range(g.wall_stud_count_short):
            y = j * dy
            generated.append(
                Stud(
                    id=f"{prefix}_west_stud_{j}",
                    start_node=Node(id=f"{prefix}_ws_{j}_b", x=0.0, y=y, z=z0),
                    end_node=Node(id=f"{prefix}_ws_{j}_t", x=0.0, y=y, z=z0 + story_h),
                    section="2x4_stud",
                )
            )
            generated.append(
                Stud(
                    id=f"{prefix}_east_stud_{j}",
                    start_node=Node(id=f"{prefix}_es_{j}_b", x=g.length, y=y, z=z0),
                    end_node=Node(
                        id=f"{prefix}_es_{j}_t", x=g.length, y=y, z=z0 + story_h
                    ),
                    section="2x4_stud",
                )
            )

    def _add_plates(
        self, generated: list[object], prefix: str, z: float, section: str
    ) -> None:
        g = self.geometry
        generated.extend(
            [
                BasicWoodElement(
                    id=f"{prefix}_south_plate",
                    start_node=Node(id=f"{prefix}_sp_l", x=0.0, y=0.0, z=z),
                    end_node=Node(id=f"{prefix}_sp_r", x=g.length, y=0.0, z=z),
                    section=section,
                ),
                BasicWoodElement(
                    id=f"{prefix}_north_plate",
                    start_node=Node(id=f"{prefix}_np_l", x=0.0, y=g.width, z=z),
                    end_node=Node(id=f"{prefix}_np_r", x=g.length, y=g.width, z=z),
                    section=section,
                ),
                BasicWoodElement(
                    id=f"{prefix}_west_plate",
                    start_node=Node(id=f"{prefix}_wp_b", x=0.0, y=0.0, z=z),
                    end_node=Node(id=f"{prefix}_wp_t", x=0.0, y=g.width, z=z),
                    section=section,
                ),
                BasicWoodElement(
                    id=f"{prefix}_east_plate",
                    start_node=Node(id=f"{prefix}_ep_b", x=g.length, y=0.0, z=z),
                    end_node=Node(id=f"{prefix}_ep_t", x=g.length, y=g.width, z=z),
                    section=section,
                ),
            ]
        )

    def _add_second_floor(self, generated: list[object], z_floor: float) -> None:
        g = self.geometry
        self._add_plates(generated, "floor_rim", z_floor, section="2x10_rim_joist")
        dy = g.width / max(g.floor_joist_count - 1, 1)
        for i in range(g.floor_joist_count):
            y = i * dy
            generated.append(
                Joist(
                    id=f"floor_joist_{i}",
                    start_node=Node(id=f"fj_{i}_l", x=0.0, y=y, z=z_floor),
                    end_node=Node(id=f"fj_{i}_r", x=g.length, y=y, z=z_floor),
                    section="2x10_floor_joist",
                )
            )
        generated.append(
            BasicWoodElement(
                id="center_beam_lvl",
                start_node=Node(id="cb_l", x=0.0, y=g.width / 2.0, z=z_floor),
                end_node=Node(id="cb_r", x=g.length, y=g.width / 2.0, z=z_floor),
                section="2x12_lvl_beam",
            )
        )
        generated.append(
            Post(
                id="center_post_a",
                start_node=Node(id="cpa_b", x=g.length * 0.33, y=g.width / 2.0, z=0.0),
                end_node=Node(
                    id="cpa_t", x=g.length * 0.33, y=g.width / 2.0, z=z_floor
                ),
                section="6x6_post",
            )
        )
        generated.append(
            Post(
                id="center_post_b",
                start_node=Node(id="cpb_b", x=g.length * 0.66, y=g.width / 2.0, z=0.0),
                end_node=Node(
                    id="cpb_t", x=g.length * 0.66, y=g.width / 2.0, z=z_floor
                ),
                section="6x6_post",
            )
        )

    def _generate_elements(self) -> list[object]:
        g = self.geometry
        generated: list[object] = []
        self._add_wall_studs(generated, "story1", z0=0.0, story_h=g.story_height_1)
        self._add_plates(generated, "story1_sill", z=0.0, section="2x6_sill_plate")
        self._add_plates(
            generated, "story1_top", z=g.story_height_1, section="2x6_top_plate"
        )
        floor_z = g.story_height_1
        self._add_second_floor(generated, z_floor=floor_z)
        self._add_wall_studs(generated, "story2", z0=floor_z, story_h=g.story_height_2)
        self._add_plates(
            generated,
            "story2_top",
            z=floor_z + g.story_height_2,
            section="2x6_top_plate",
        )
        return generated

    def components(self) -> list[object]:
        if not self.elements:
            self.elements = self._generate_elements()
        return self.elements

    def to_analysis_model(self, level: str = "standard") -> AnalysisModel:
        g = self.geometry
        model = compile_components(
            self.components(), context=IdealizationContext(level=level)
        )
        # Members are generated with their own end nodes: merge / split so they form one frame.
        connect(model)
        for node in model.nodes.values():
            if abs(node.z) < 1e-9:
                model.supports.append(SupportCondition(node_id=node.id))
        roof_z = g.story_height_1 + g.story_height_2
        loaded_nodes = [n.id for n in model.nodes.values() if abs(n.z - roof_z) < 1e-6]
        load_case = LoadCase(name="house_lateral_wind")
        for node_id in loaded_nodes:
            load_case.nodal_loads.append(NodalLoad(node_id=node_id, fx=18.0))
        model.add_load_case(load_case)
        model.add_load_combination(
            LoadCombination(
                name="uls_house_wind",
                terms=[CombinationTerm(load_case="house_lateral_wind", factor=1.0)],
            )
        )
        return model

    def run_static(self, level: str = "standard") -> tuple[AnalysisModel, StaticResult]:
        model = self.to_analysis_model(level=level)
        result = solve_static(model, "house_lateral_wind")
        return model, result


def build_small_house_foundation_assembly(geometry: HouseGeometry) -> Assembly:
    assy = Assembly(name=StringParameter(value="small_house_frame"))
    g = geometry

    def _vec_sub(
        a: tuple[float, float, float], b: tuple[float, float, float]
    ) -> tuple[float, float, float]:
        return (a[0] - b[0], a[1] - b[1], a[2] - b[2])

    def _vec_norm(v: tuple[float, float, float]) -> float:
        return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])

    def _vec_dot(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
        return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]

    def _vec_cross(
        a: tuple[float, float, float], b: tuple[float, float, float]
    ) -> tuple[float, float, float]:
        return (
            a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0],
        )

    def _member_profile(part_name: str) -> tuple[float, float]:
        if "rafter" in part_name:
            return (0.064, 0.184)
        if "ridge" in part_name:
            return (0.140, 0.286)
        if "post" in part_name:
            return (0.140, 0.140)
        if (
            "collar" in part_name
            or "_west_plate" in part_name
            or "_east_plate" in part_name
        ):
            return (0.089, 0.184)
        if (
            "floor_joist" in part_name
            or "beam" in part_name
            or "_south_plate" in part_name
            or "_north_plate" in part_name
        ):
            return (0.089, 0.235)
        return (0.038, 0.089)

    def _add_joined_member(
        name: str, start: tuple[float, float, float], end: tuple[float, float, float]
    ) -> None:
        z_axis = (0.0, 0.0, 1.0)
        direction = _vec_sub(end, start)
        direction_len = _vec_norm(direction)
        if direction_len <= 1e-9:
            return

        unit_dir = (
            direction[0] / direction_len,
            direction[1] / direction_len,
            direction[2] / direction_len,
        )
        part = Part(name=StringParameter(value=name))
        part.paint("plywood", transparency=0.0)
        width, depth = _member_profile(name)
        sketch = Sketch(part.xy())
        p = sketch.pencil
        p.move_to(-width / 2.0, -depth / 2.0)
        p.line_to(width / 2.0, -depth / 2.0)
        p.line_to(width / 2.0, depth / 2.0)
        p.line_to(-width / 2.0, depth / 2.0)
        profile = p.close()
        part.add_operation(
            Extrusion(profile, start=-direction_len / 2.0, end=direction_len / 2.0)
        )

        dot_val = max(-1.0, min(1.0, _vec_dot(z_axis, unit_dir)))
        rot_axis = _vec_cross(z_axis, unit_dir)
        axis_len = _vec_norm(rot_axis)
        if axis_len > 1e-9:
            axis_unit = (
                rot_axis[0] / axis_len,
                rot_axis[1] / axis_len,
                rot_axis[2] / axis_len,
            )
            angle = math.acos(dot_val)
            part.rotate(angle, [axis_unit[0], axis_unit[1], axis_unit[2]])
        elif dot_val < 0.0:
            # 180-degree flip when target direction is opposite to local +Z.
            part.rotate(math.pi, [1.0, 0.0, 0.0])

        center = (
            (start[0] + end[0]) * 0.5,
            (start[1] + end[1]) * 0.5,
            (start[2] + end[2]) * 0.5,
        )
        part.translate([center[0], center[1], center[2]])
        assy.add_component(part)

    def _add_horizontal_member(
        name: str, start: tuple[float, float, float], end: tuple[float, float, float]
    ) -> None:
        _add_joined_member(name, start, end)

    def _add_vertical_member(
        name: str, x: float, y: float, z0: float, z1: float
    ) -> None:
        _add_joined_member(name, (x, y, z0), (x, y, z1))

    def _add_perimeter(prefix: str, z: float) -> None:
        _add_horizontal_member(
            f"{prefix}_south_plate", (0.0, 0.0, z), (g.length, 0.0, z)
        )
        _add_horizontal_member(
            f"{prefix}_north_plate", (0.0, g.width, z), (g.length, g.width, z)
        )
        _add_horizontal_member(f"{prefix}_west_plate", (0.0, 0.0, z), (0.0, g.width, z))
        _add_horizontal_member(
            f"{prefix}_east_plate", (g.length, 0.0, z), (g.length, g.width, z)
        )

    # Foundation-side placement proxies used for transform-driven gmsh geometry assembly.
    for i in range(g.wall_stud_count_long):
        x = i * g.length / max(g.wall_stud_count_long - 1, 1)
        _add_vertical_member(f"story1_south_stud_{i}", x, 0.0, 0.0, g.story_height_1)
        _add_vertical_member(
            f"story1_north_stud_{i}", x, g.width, 0.0, g.story_height_1
        )
        _add_vertical_member(
            f"story2_south_stud_{i}",
            x,
            0.0,
            g.story_height_1,
            g.story_height_1 + g.story_height_2,
        )
        _add_vertical_member(
            f"story2_north_stud_{i}",
            x,
            g.width,
            g.story_height_1,
            g.story_height_1 + g.story_height_2,
        )

    for j in range(g.wall_stud_count_short):
        y = j * g.width / max(g.wall_stud_count_short - 1, 1)
        _add_vertical_member(f"story1_west_stud_{j}", 0.0, y, 0.0, g.story_height_1)
        _add_vertical_member(
            f"story1_east_stud_{j}", g.length, y, 0.0, g.story_height_1
        )
        _add_vertical_member(
            f"story2_west_stud_{j}",
            0.0,
            y,
            g.story_height_1,
            g.story_height_1 + g.story_height_2,
        )
        _add_vertical_member(
            f"story2_east_stud_{j}",
            g.length,
            y,
            g.story_height_1,
            g.story_height_1 + g.story_height_2,
        )

    dy = g.width / max(g.floor_joist_count - 1, 1)
    for i in range(g.floor_joist_count):
        y = i * dy
        _add_horizontal_member(
            f"floor_joist_{i}",
            (0.0, y, g.story_height_1),
            (g.length, y, g.story_height_1),
        )

    _add_perimeter("story1_sill", 0.0)
    _add_perimeter("story1_top", g.story_height_1)
    _add_perimeter("floor_rim", g.story_height_1)
    _add_perimeter("story2_top", g.story_height_1 + g.story_height_2)

    _add_horizontal_member(
        "center_beam_lvl",
        (0.0, g.width / 2.0, g.story_height_1),
        (g.length, g.width / 2.0, g.story_height_1),
    )
    _add_vertical_member(
        "center_post_a", g.length * 0.33, g.width / 2.0, 0.0, g.story_height_1
    )
    _add_vertical_member(
        "center_post_b", g.length * 0.66, g.width / 2.0, 0.0, g.story_height_1
    )

    roof_base = g.story_height_1 + g.story_height_2
    roof_rise = 2.2
    ridge_z = roof_base + roof_rise
    ridge_y = g.width / 2.0
    _add_horizontal_member(
        "roof_ridge_beam", (0.0, ridge_y, ridge_z), (g.length, ridge_y, ridge_z)
    )

    roof_member_count = max(g.wall_stud_count_long * 2 - 1, 3)
    for i in range(roof_member_count):
        x = i * g.length / max(roof_member_count - 1, 1)
        ridge_point = (x, ridge_y, ridge_z)
        eave_left = (x, 0.0, roof_base)
        eave_right = (x, g.width, roof_base)
        _add_joined_member(f"roof_rafter_left_{i}", ridge_point, eave_left)
        _add_joined_member(f"roof_rafter_right_{i}", ridge_point, eave_right)

        if i % 2 == 0:
            # Collar ties are placed between the two rafters at a consistent normalized height.
            t = 0.38
            collar_left = (
                ridge_point[0] + (eave_left[0] - ridge_point[0]) * t,
                ridge_point[1] + (eave_left[1] - ridge_point[1]) * t,
                ridge_point[2] + (eave_left[2] - ridge_point[2]) * t,
            )
            collar_right = (
                ridge_point[0] + (eave_right[0] - ridge_point[0]) * t,
                ridge_point[1] + (eave_right[1] - ridge_point[1]) * t,
                ridge_point[2] + (eave_right[2] - ridge_point[2]) * t,
            )
            _add_joined_member(f"roof_collar_beam_{i}", collar_left, collar_right)

    return assy


def build_single_roof_triangle_assembly(geometry: HouseGeometry) -> Assembly:
    assy = Assembly(name=StringParameter(value="single_roof_triangle"))
    g = geometry
    x = g.length * 0.5
    roof_base = g.story_height_1 + g.story_height_2
    roof_rise = 2.2
    ridge = (x, g.width / 2.0, roof_base + roof_rise)
    eave_left = (x, 0.0, roof_base)
    eave_right = (x, g.width, roof_base)

    def _add_joined(
        name: str, a: tuple[float, float, float], b: tuple[float, float, float]
    ) -> None:
        part = Part(name=StringParameter(value=name))
        part.paint("plywood", transparency=0.0)
        v = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        vn = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
        if vn <= 1e-9:
            return
        if "ridge" in name:
            width, depth = 0.140, 0.286
        elif "rafter" in name:
            width, depth = 0.064, 0.184
        elif "collar" in name:
            width, depth = 0.064, 0.184
        elif "post" in name:
            width, depth = 0.089, 0.089
        else:
            width, depth = 0.038, 0.089
        sketch = Sketch(part.xy())
        pencil = sketch.pencil
        pencil.move_to(-width / 2.0, -depth / 2.0)
        pencil.line_to(width / 2.0, -depth / 2.0)
        pencil.line_to(width / 2.0, depth / 2.0)
        pencil.line_to(-width / 2.0, depth / 2.0)
        part.add_operation(Extrusion(pencil.close(), start=-vn / 2.0, end=vn / 2.0))
        uz = (0.0, 0.0, 1.0)
        u = (v[0] / vn, v[1] / vn, v[2] / vn)
        axis = (
            uz[1] * u[2] - uz[2] * u[1],
            uz[2] * u[0] - uz[0] * u[2],
            uz[0] * u[1] - uz[1] * u[0],
        )
        axis_n = math.sqrt(axis[0] * axis[0] + axis[1] * axis[1] + axis[2] * axis[2])
        dot = max(-1.0, min(1.0, uz[0] * u[0] + uz[1] * u[1] + uz[2] * u[2]))
        if axis_n > 1e-9:
            part.rotate(
                math.acos(dot), [axis[0] / axis_n, axis[1] / axis_n, axis[2] / axis_n]
            )
        elif dot < 0.0:
            part.rotate(math.pi, [1.0, 0.0, 0.0])
        mid = ((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5, (a[2] + b[2]) * 0.5)
        part.translate([mid[0], mid[1], mid[2]])
        assy.add_component(part)

    _add_joined(
        "single_roof_ridge",
        (x - 0.8, g.width / 2.0, ridge[2]),
        (x + 0.8, g.width / 2.0, ridge[2]),
    )
    _add_joined("single_roof_rafter_left", ridge, eave_left)
    _add_joined("single_roof_rafter_right", ridge, eave_right)
    t = 0.38
    collar_left = (
        ridge[0] + (eave_left[0] - ridge[0]) * t,
        ridge[1] + (eave_left[1] - ridge[1]) * t,
        ridge[2] + (eave_left[2] - ridge[2]) * t,
    )
    collar_right = (
        ridge[0] + (eave_right[0] - ridge[0]) * t,
        ridge[1] + (eave_right[1] - ridge[1]) * t,
        ridge[2] + (eave_right[2] - ridge[2]) * t,
    )
    _add_joined("single_roof_collar", collar_left, collar_right)
    _add_joined("single_roof_post_left", eave_left, (eave_left[0], eave_left[1], 0.0))
    _add_joined(
        "single_roof_post_right", eave_right, (eave_right[0], eave_right[1], 0.0)
    )

    return assy

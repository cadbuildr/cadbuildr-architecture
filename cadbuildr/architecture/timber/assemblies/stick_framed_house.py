from __future__ import annotations

from dataclasses import dataclass, field

from .floor_diaphragm import FloorDiaphragm
from .shear_wall import ShearWall


@dataclass
class StickFramedHouse:
    shear_walls: list[ShearWall] = field(default_factory=list)
    diaphragms: list[FloorDiaphragm] = field(default_factory=list)

    def components(self) -> list[object]:
        for wall in self.shear_walls:
            wall.ensure_default_components()
        return [*self.shear_walls, *self.diaphragms]

    def to_analysis_model(self, level: str = "standard") -> object:
        from cadbuildr.analysis.core.conditions import SupportCondition
        from cadbuildr.analysis.core.load_combinations import (
            CombinationTerm,
            LoadCombination,
        )
        from cadbuildr.analysis.core.loads import LoadCase, NodalLoad
        from cadbuildr.analysis.idealization.compiler import compile_components
        from cadbuildr.analysis.idealization.context import IdealizationContext

        from cadbuildr.analysis.idealization.connectivity import connect

        model = compile_components(
            self.components(), context=IdealizationContext(level=level)
        )
        connect(model)
        for node in model.nodes.values():
            if abs(node.z) < 1e-9:
                model.supports.append(SupportCondition(node_id=node.id))
        beam_nodes = {
            n for b in model.beam_elements for n in (b.start_node_id, b.end_node_id)
        }
        if beam_nodes:
            # 25 N of wind (+X) shared by the highest framing nodes. It used to
            # land on the first node, often a base node no member uses, where
            # the backend silently dropped it.
            top_z = max(model.nodes[n].z for n in beam_nodes)
            top = [
                n
                for n in model.nodes
                if n in beam_nodes and abs(model.nodes[n].z - top_z) < 1e-9
            ]
            model.add_load_case(
                LoadCase(
                    name="wind_x",
                    nodal_loads=[NodalLoad(node_id=n, fx=25.0 / len(top)) for n in top],
                )
            )
            model.add_load_combination(
                LoadCombination(
                    name="uls_wind",
                    terms=[CombinationTerm(load_case="wind_x", factor=1.0)],
                )
            )
        return model

from __future__ import annotations

from dataclasses import dataclass, field

from ..components.members import BasicWoodElement, Node, Stud


@dataclass
class SimpleStudWall:
    id: str
    width: float = 3.6
    height: float = 2.7
    stud_count: int = 5
    elements: list[object] = field(default_factory=list)

    def _generate_elements(self) -> list[object]:
        if self.stud_count < 2:
            raise ValueError("stud_count must be >= 2")
        spacing = self.width / (self.stud_count - 1)
        generated: list[object] = []

        # Sill and top plates
        generated.append(
            BasicWoodElement(
                id=f"{self.id}_sill",
                start_node=Node(
                    id=f"{self.id}_sill_l",
                    x=0.0,
                    y=0.0,
                    z=0.0,
                ),
                end_node=Node(
                    id=f"{self.id}_sill_r",
                    x=self.width,
                    y=0.0,
                    z=0.0,
                ),
                section="2x6_plate",
                area=0.0035,
            )
        )
        generated.append(
            BasicWoodElement(
                id=f"{self.id}_top_plate",
                start_node=Node(
                    id=f"{self.id}_top_l",
                    x=0.0,
                    y=0.0,
                    z=self.height,
                ),
                end_node=Node(
                    id=f"{self.id}_top_r",
                    x=self.width,
                    y=0.0,
                    z=self.height,
                ),
                section="2x6_plate",
                area=0.0035,
            )
        )

        for i in range(self.stud_count):
            x = i * spacing
            generated.append(
                Stud(
                    id=f"{self.id}_stud_{i}",
                    start_node=Node(
                        id=f"{self.id}_stud_{i}_b",
                        x=x,
                        y=0.0,
                        z=0.0,
                    ),
                    end_node=Node(
                        id=f"{self.id}_stud_{i}_t",
                        x=x,
                        y=0.0,
                        z=self.height,
                    ),
                )
            )
        return generated

    def components(self) -> list[object]:
        if not self.elements:
            self.elements = self._generate_elements()
        return self.elements

    def to_analysis_model(self, level: str = "standard") -> object:
        from cadbuildr.analysis.core.load_combinations import (
            CombinationTerm,
            LoadCombination,
        )
        from cadbuildr.analysis.core.loads import LoadCase, NodalLoad
        from cadbuildr.analysis.core.conditions import SupportCondition
        from cadbuildr.analysis.idealization.compiler import compile_components
        from cadbuildr.analysis.idealization.context import IdealizationContext

        from cadbuildr.analysis.idealization.connectivity import connect

        model = compile_components(
            self.components(), context=IdealizationContext(level=level)
        )
        # Studs land mid-span on the plates: merge coincident nodes and split the
        # plates at the studs, otherwise the plates float (singular stiffness).
        connect(model)
        for node in model.nodes.values():
            if abs(node.z) < 1e-9:
                model.supports.append(SupportCondition(node_id=node.id))
        # Lateral load at the top of the middle stud (found by position: node ids
        # may have been merged into the top plate's).
        x_mid = (self.stud_count // 2) * self.width / (self.stud_count - 1)
        top_mid = min(
            model.nodes.values(),
            key=lambda n: (abs(n.z - self.height), abs(n.x - x_mid)),
        ).id
        model.add_load_case(
            LoadCase(
                name="wall_lateral", nodal_loads=[NodalLoad(node_id=top_mid, fx=30.0)]
            )
        )
        model.add_load_combination(
            LoadCombination(
                name="uls_wall",
                terms=[CombinationTerm(load_case="wall_lateral", factor=1.0)],
            )
        )
        return model

    def run_static(self, level: str = "standard") -> tuple[object, object]:
        from cadbuildr.analysis import solve_static

        model = self.to_analysis_model(level=level)
        result = solve_static(model, "wall_lateral")
        return model, result

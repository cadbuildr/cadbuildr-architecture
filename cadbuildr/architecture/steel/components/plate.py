from __future__ import annotations

from dataclasses import dataclass

from cadbuildr.analysis.core.analysis_model import AnalysisModel
from cadbuildr.analysis.core.elements import ShellElement
from cadbuildr.analysis.core.geometry import Node
from cadbuildr.analysis.core.materials import MaterialModel
from cadbuildr.analysis.idealization.context import IdealizationContext


@dataclass
class Plate:
    id: str
    node_ids: tuple[str, str, str, str]
    thickness: float = 0.01
    material: str = "steel_a36"

    def to_analysis_model(
        self, model: AnalysisModel, context: IdealizationContext
    ) -> None:
        if self.material not in model.materials:
            model.add_material(MaterialModel.from_library(self.material))
        for idx, node_id in enumerate(self.node_ids):
            if node_id not in model.nodes:
                model.add_node(Node(id=node_id, x=float(idx), y=0.0, z=0.0))
        model.shell_elements.append(
            ShellElement(
                id=self.id,
                node_ids=self.node_ids,
                material=self.material,
                thickness=self.thickness,
            )
        )

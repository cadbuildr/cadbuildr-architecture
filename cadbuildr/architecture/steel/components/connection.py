from __future__ import annotations

from dataclasses import dataclass

from cadbuildr.analysis.core.analysis_model import AnalysisModel
from cadbuildr.analysis.core.elements import SpringElement
from cadbuildr.analysis.idealization.context import IdealizationContext


@dataclass
class WeldedMomentConnection:
    id: str
    node_a: str
    node_b: str

    def to_analysis_model(
        self, model: AnalysisModel, context: IdealizationContext
    ) -> None:
        connector_type = context.connector_type_for("moment_connection")
        stiffness = 1e12 if connector_type == "rigid_link" else 1e8
        model.spring_elements.append(
            SpringElement(
                id=self.id,
                node_a=self.node_a,
                node_b=self.node_b,
                kx=stiffness,
                ky=stiffness,
                kz=stiffness,
            )
        )

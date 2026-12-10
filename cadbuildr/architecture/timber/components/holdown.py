from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Holdown:
    id: str
    node_a: str
    node_b: str
    stiffness: float = 1.5e7

    def to_analysis_model(self, model: object, context: object) -> None:
        from cadbuildr.analysis.core.elements import SpringElement, TensionOnlyElement

        connector_type = context.connector_type_for("holdown")
        if connector_type == "nonlinear_spring":
            model.tension_only_elements.append(
                TensionOnlyElement(
                    id=f"{self.id}_uplift",
                    node_a=self.node_a,
                    node_b=self.node_b,
                    stiffness=self.stiffness,
                )
            )
            return
        model.spring_elements.append(
            SpringElement(
                id=self.id,
                node_a=self.node_a,
                node_b=self.node_b,
                kx=self.stiffness,
                ky=self.stiffness,
                kz=self.stiffness,
            )
        )

from __future__ import annotations

from dataclasses import dataclass

from ..components.sheathing import SheathingPanel


@dataclass
class FloorDiaphragm:
    id: str
    panel: SheathingPanel

    def to_analysis_model(self, model: object, context: object) -> None:
        from cadbuildr.analysis.core.elements import SpringElement

        diaphragm_rep = context.diaphragm_representation()
        if diaphragm_rep == "rigid_diaphragm":
            n0 = self.panel.node_ids[0]
            model.spring_elements.append(
                SpringElement(
                    id=f"{self.id}_rigid",
                    node_a=n0,
                    node_b=n0,
                    kx=1e12,
                    ky=1e12,
                    kz=1e12,
                )
            )
            return
        self.panel.to_analysis_model(model, context)

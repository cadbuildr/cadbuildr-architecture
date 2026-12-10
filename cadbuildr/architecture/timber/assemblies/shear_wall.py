from __future__ import annotations

from dataclasses import dataclass, field

from ..components.holdown import Holdown
from ..components.members import Node, Stud
from ..components.sheathing import SheathingPanel


@dataclass
class ShearWall:
    id: str
    width: float
    height: float
    base_node_id: str
    mode: str = "auto"
    studs: list[Stud] = field(default_factory=list)
    sheathing: SheathingPanel | None = None
    holdowns: list[Holdown] = field(default_factory=list)

    def _resolved_mode(self, context: object) -> str:
        if self.mode != "auto":
            return self.mode
        if context.level == "simplified":
            return "macro"
        if context.level == "detailed":
            return "detailed"
        return "standard"

    def ensure_default_components(self) -> None:
        if not self.studs:
            left_stud = Stud(
                id=f"{self.id}_stud_left",
                start_node=Node(id=f"{self.id}_sl_b", x=0.0, y=0.0, z=0.0),
                end_node=Node(id=f"{self.id}_sl_t", x=0.0, y=0.0, z=self.height),
            )
            right_stud = Stud(
                id=f"{self.id}_stud_right",
                start_node=Node(id=f"{self.id}_sr_b", x=self.width, y=0.0, z=0.0),
                end_node=Node(id=f"{self.id}_sr_t", x=self.width, y=0.0, z=self.height),
            )
            self.studs.extend([left_stud, right_stud])

        if self.sheathing is None:
            self.sheathing = SheathingPanel(
                id=f"{self.id}_panel",
                node_ids=(
                    f"{self.id}_sl_b",
                    f"{self.id}_sr_b",
                    f"{self.id}_sr_t",
                    f"{self.id}_sl_t",
                ),
            )

        if not self.holdowns:
            self.holdowns.extend(
                [
                    Holdown(
                        id=f"{self.id}_hd_left",
                        node_a=f"{self.id}_sl_t",
                        node_b=f"{self.id}_sl_b",
                    ),
                    Holdown(
                        id=f"{self.id}_hd_right",
                        node_a=f"{self.id}_sr_t",
                        node_b=f"{self.id}_sr_b",
                    ),
                ]
            )

    def to_analysis_model(self, model: object, context: object) -> None:
        from cadbuildr.analysis.core.elements import SpringElement
        from cadbuildr.analysis.core.geometry import Node as AnalysisNode

        mode = self._resolved_mode(context)

        if self.base_node_id not in model.nodes:
            model.add_node(AnalysisNode(id=self.base_node_id, x=0.0, y=0.0, z=0.0))

        if mode == "macro":
            model.spring_elements.append(
                SpringElement(
                    id=f"{self.id}_macro_lateral",
                    node_a=self.base_node_id,
                    node_b=self.base_node_id,
                    kx=self.width * self.height * 1e5,
                    ky=0.0,
                    kz=0.0,
                )
            )
            return

        self.ensure_default_components()
        for stud in self.studs:
            stud.to_analysis_model(model, context)
        if self.sheathing is not None:
            self.sheathing.to_analysis_model(model, context)
        for holdown in self.holdowns:
            holdown.to_analysis_model(model, context)

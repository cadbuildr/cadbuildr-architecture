from __future__ import annotations

from dataclasses import dataclass

from cadbuildr.analysis import (
    AnalysisModel,
    CombinationTerm,
    LoadCase,
    LoadCombination,
    NodalLoad,
    SupportCondition,
    solve_static,
)
from cadbuildr.analysis.core.geometry import Node
from cadbuildr.analysis.core.results import StaticResult
from cadbuildr.analysis.idealization.context import IdealizationContext

from ..components.beams import WBeam


@dataclass(frozen=True)
class BridgeGeometry:
    span_m: float = 12.0
    width_m: float = 4.0
    deck_elevation_m: float = 0.0
    panels: int = 6


class SimpleHBeamBridge:
    """Simple two-girder bridge made of H-beam segments and cross beams."""

    def __init__(self, geometry: BridgeGeometry | None = None):
        self.geometry = geometry or BridgeGeometry()

    def to_analysis_model(self) -> AnalysisModel:
        model = AnalysisModel()
        context = IdealizationContext(level="standard")
        g = self.geometry
        panel_len = g.span_m / g.panels

        left_nodes: list[Node] = []
        right_nodes: list[Node] = []
        for i in range(g.panels + 1):
            x = i * panel_len
            left = Node(id=f"nl_{i}", x=x, y=-g.width_m / 2.0, z=g.deck_elevation_m)
            right = Node(id=f"nr_{i}", x=x, y=g.width_m / 2.0, z=g.deck_elevation_m)
            left_nodes.append(left)
            right_nodes.append(right)
            model.add_node(left)
            model.add_node(right)

        # Longitudinal H-beam girders
        for i in range(g.panels):
            WBeam(
                id=f"gl_{i}", start_node=left_nodes[i], end_node=left_nodes[i + 1]
            ).to_analysis_model(model, context)
            WBeam(
                id=f"gr_{i}", start_node=right_nodes[i], end_node=right_nodes[i + 1]
            ).to_analysis_model(model, context)

        # Cross beams between girders at every panel point
        for i in range(g.panels + 1):
            WBeam(
                id=f"xb_{i}", start_node=left_nodes[i], end_node=right_nodes[i]
            ).to_analysis_model(model, context)

        # Supports at both ends of both girders
        model.supports.extend(
            [
                SupportCondition(node_id="nl_0"),
                SupportCondition(node_id="nr_0"),
                SupportCondition(node_id=f"nl_{g.panels}"),
                SupportCondition(node_id=f"nr_{g.panels}"),
            ]
        )

        # Uniform nodal deck load on interior panel points
        load_case = LoadCase(name="deck_live")
        for i in range(1, g.panels):
            load_case.nodal_loads.append(NodalLoad(node_id=f"nl_{i}", fz=-120.0))
            load_case.nodal_loads.append(NodalLoad(node_id=f"nr_{i}", fz=-120.0))
        model.add_load_case(load_case)
        model.add_load_combination(
            LoadCombination(
                name="uls_bridge",
                terms=[CombinationTerm(load_case="deck_live", factor=1.35)],
            )
        )
        return model

    def run_static(self) -> tuple[AnalysisModel, StaticResult]:
        model = self.to_analysis_model()
        result = solve_static(model, "deck_live")
        return model, result

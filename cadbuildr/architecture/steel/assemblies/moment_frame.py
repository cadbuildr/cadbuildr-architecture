from __future__ import annotations

from dataclasses import dataclass, field

from cadbuildr.analysis.core.analysis_model import AnalysisModel
from cadbuildr.analysis.core.conditions import SupportCondition
from cadbuildr.analysis.core.load_combinations import CombinationTerm, LoadCombination
from cadbuildr.analysis.core.loads import LoadCase, NodalLoad
from cadbuildr.analysis.idealization.compiler import compile_components
from cadbuildr.analysis.idealization.context import IdealizationContext

from ..components.beams import SteelBeam, SteelColumn
from ..components.connection import WeldedMomentConnection
from ..components.plate import Plate


@dataclass
class SteelFrame:
    columns: list[SteelColumn] = field(default_factory=list)
    beams: list[SteelBeam] = field(default_factory=list)
    plates: list[Plate] = field(default_factory=list)
    connections: list[WeldedMomentConnection] = field(default_factory=list)

    def components(self) -> list[object]:
        return [*self.columns, *self.beams, *self.plates, *self.connections]

    def to_analysis_model(self, level: str = "standard") -> AnalysisModel:
        model = compile_components(
            self.components(), context=IdealizationContext(level=level)
        )
        for node in model.nodes.values():
            if abs(node.z) < 1e-9:
                model.supports.append(SupportCondition(node_id=node.id))
        if model.nodes:
            last_node = next(reversed(model.nodes.values()))
            model.add_load_case(
                LoadCase(
                    name="gravity",
                    nodal_loads=[NodalLoad(node_id=last_node.id, fz=-50.0)],
                )
            )
            model.add_load_combination(
                LoadCombination(
                    name="uls_1",
                    terms=[CombinationTerm(load_case="gravity", factor=1.2)],
                )
            )
        return model

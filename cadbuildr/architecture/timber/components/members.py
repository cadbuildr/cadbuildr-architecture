from __future__ import annotations

from dataclasses import dataclass

from ..standards import get_lumber_dimension


@dataclass(frozen=True)
class Node:
    id: str
    x: float
    y: float
    z: float


@dataclass
class WoodBeam:
    id: str
    start_node: Node
    end_node: Node
    material: str = "spruce_pine_fir"
    section: str = "2x10"
    area: float | None = None

    def resolved_area(self) -> float:
        if self.area is not None:
            return self.area
        return get_lumber_dimension(self.section).area_m2

    def to_analysis_model(self, model: object, context: object) -> None:
        from cadbuildr.analysis.core.elements import BeamElement
        from cadbuildr.analysis.core.geometry import Node as AnalysisNode
        from cadbuildr.analysis.core.materials import MaterialModel
        from cadbuildr.analysis.core.sections import SectionModel

        if self.start_node.id not in model.nodes:
            model.add_node(
                AnalysisNode(
                    id=self.start_node.id,
                    x=self.start_node.x,
                    y=self.start_node.y,
                    z=self.start_node.z,
                )
            )
        if self.end_node.id not in model.nodes:
            model.add_node(
                AnalysisNode(
                    id=self.end_node.id,
                    x=self.end_node.x,
                    y=self.end_node.y,
                    z=self.end_node.z,
                )
            )
        if self.material not in model.materials:
            model.add_material(
                MaterialModel.from_library(self.material, symmetry="orthotropic")
            )
        if self.section not in model.sections:
            try:
                dim = get_lumber_dimension(self.section)
                iy = dim.iy_m4
                iz = dim.iz_m4
                area = self.resolved_area()
            except KeyError:
                iy = 1.5e-6
                iz = 3.0e-6
                area = self.area if self.area is not None else 0.0035
            model.add_section(
                SectionModel(name=self.section, area=area, iy=iy, iz=iz, j=min(iy, iz))
            )
        model.beam_elements.append(
            BeamElement(
                id=self.id,
                start_node_id=self.start_node.id,
                end_node_id=self.end_node.id,
                material=self.material,
                section=self.section,
            )
        )


@dataclass
class BasicWoodElement(WoodBeam):
    """Generic linear timber element for stick framing prototypes."""


@dataclass
class Stud(WoodBeam):
    section: str = "2x6"
    area: float | None = None


@dataclass
class Joist(WoodBeam):
    section: str = "2x10"
    area: float | None = None


@dataclass
class Rafter(WoodBeam):
    section: str = "2x8"
    area: float | None = None


@dataclass
class Post(WoodBeam):
    section: str = "6x6"
    area: float | None = None

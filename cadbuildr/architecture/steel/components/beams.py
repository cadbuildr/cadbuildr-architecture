from __future__ import annotations

from dataclasses import dataclass

from cadbuildr.analysis.core.analysis_model import AnalysisModel
from cadbuildr.analysis.core.elements import BeamElement
from cadbuildr.analysis.core.geometry import Node
from cadbuildr.analysis.core.materials import MaterialModel
from cadbuildr.analysis.core.sections import SectionModel
from cadbuildr.analysis.idealization.context import IdealizationContext


def _ensure_node(model: AnalysisModel, node: Node) -> None:
    if node.id not in model.nodes:
        model.add_node(node)


def _ensure_default_material(model: AnalysisModel, name: str) -> None:
    if name in model.materials:
        return
    from ..standards import STEEL_GRADES, steel_material

    if name in STEEL_GRADES:  # a tabulated grade: its own modulus
        model.add_material(steel_material(name))
        return
    # Any other name ("steel_a992", "steel_a36"…) is looked up in the library.
    model.add_material(MaterialModel.from_library(name))


def _ensure_default_section(
    model: AnalysisModel,
    name: str,
    area: float,
    iy: float,
    iz: float,
    j: float | None = None,
) -> None:
    if name not in model.sections:
        # Legacy default j = min(iy, iz) is a stiffness placeholder, not a torsion constant.
        model.add_section(
            SectionModel(
                name=name,
                area=area,
                iy=iy,
                iz=iz,
                j=j if j is not None else min(iy, iz),
            )
        )


@dataclass
class SteelBeam:
    id: str
    start_node: Node
    end_node: Node
    material: str = "steel_a992"
    section: str = "generic_w"
    area: float = 8e-3
    iy: float = 2.5e-5
    iz: float = 8.2e-6
    j: float | None = None

    @classmethod
    def from_section(
        cls,
        designation: str,
        *,
        id: str,
        start_node: Node,
        end_node: Node,
        grade: str = "S355",
    ) -> "SteelBeam":
        """A member with the tabulated properties of ``designation``
        (``IPE 200``, ``HEA 240``, ``W8x31``, ``SHS 100x100x6``…) and the
        material of ``grade``, instead of the generic defaults."""
        from ..standards import steel_section

        sm = steel_section(designation).to_section_model()
        return cls(
            id=id,
            start_node=start_node,
            end_node=end_node,
            material=grade,
            section=designation,
            area=sm.area,
            iy=sm.iy,
            iz=sm.iz,
            j=sm.j,
        )

    def to_analysis_model(
        self, model: AnalysisModel, context: IdealizationContext
    ) -> None:
        _ensure_node(model, self.start_node)
        _ensure_node(model, self.end_node)
        _ensure_default_material(model, self.material)
        _ensure_default_section(
            model, self.section, self.area, self.iy, self.iz, self.j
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
class SteelColumn(SteelBeam):
    section: str = "generic_column"
    area: float = 10e-3
    iy: float = 3.0e-5
    iz: float = 3.0e-5


@dataclass
class WBeam(SteelBeam):
    section: str = "w_beam"


@dataclass
class HSS(SteelBeam):
    section: str = "hss"
    area: float = 9e-3
    iy: float = 2.0e-5
    iz: float = 2.0e-5

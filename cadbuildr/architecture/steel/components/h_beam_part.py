from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from cadbuildr.foundation import Extrusion, Part, Sketch
from cadbuildr.foundation.coms.kernel_api import KernelApiClient
from cadbuildr.foundation.dag_utils import show_dag


@dataclass
class HBeamDimensions:
    length: float = 2.0
    total_height: float = 0.3
    flange_width: float = 0.2
    web_thickness: float = 0.012
    flange_thickness: float = 0.02


class SimpleHBeam(Part):
    """Simple prismatic H-beam CAD part for kernel export and meshing tests.

    Deprecated for modelling: dimensions are in METRES (Foundation is mm) and
    it has no anchors. Use :class:`cadbuildr.architecture.steel.RolledBeam` (tabulated
    sections, mm, member anchors, idealizes from the DAG). Kept for the
    gmsh / STL export examples.
    """

    def __init__(self, dims: HBeamDimensions | None = None):
        super().__init__()
        self.dims = dims or HBeamDimensions()
        self._build_geometry()

    def _build_geometry(self) -> None:
        h = self.dims.total_height
        b = self.dims.flange_width
        tw = self.dims.web_thickness
        tf = self.dims.flange_thickness

        sketch = Sketch(self.yz())
        p = sketch.pencil

        p.move_to(-b / 2.0, -h / 2.0)
        p.line_to(b / 2.0, -h / 2.0)
        p.line_to(b / 2.0, -h / 2.0 + tf)
        p.line_to(tw / 2.0, -h / 2.0 + tf)
        p.line_to(tw / 2.0, h / 2.0 - tf)
        p.line_to(b / 2.0, h / 2.0 - tf)
        p.line_to(b / 2.0, h / 2.0)
        p.line_to(-b / 2.0, h / 2.0)
        p.line_to(-b / 2.0, h / 2.0 - tf)
        p.line_to(-tw / 2.0, h / 2.0 - tf)
        p.line_to(-tw / 2.0, -h / 2.0 + tf)
        p.line_to(-b / 2.0, -h / 2.0 + tf)
        profile = p.close()

        self.add_operation(Extrusion(profile, self.dims.length))


def export_h_beam_stl(
    output_path: str | Path,
    *,
    kernel: str = "truck",
    dims: HBeamDimensions | None = None,
) -> Path:
    beam = SimpleHBeam(dims=dims)
    dag = show_dag(beam)
    stl_bytes = KernelApiClient().download_stl(
        dag=dag,
        kernel=kernel,
        file_name=Path(output_path).name,
    )
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(stl_bytes)
    return target

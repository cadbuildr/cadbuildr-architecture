from pathlib import Path

from cadbuildr.architecture.steel import HBeamDimensions, export_h_beam_stl


def main() -> None:
    out = Path(__file__).resolve().parent / "out" / "simple_h_beam.stl"
    path = export_h_beam_stl(
        out,
        kernel="truck",
        dims=HBeamDimensions(length=1.5, total_height=0.3, flange_width=0.2, web_thickness=0.012, flange_thickness=0.02),
    )
    print(f"STL exported to: {path}")


if __name__ == "__main__":
    main()

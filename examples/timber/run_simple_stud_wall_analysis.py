from pathlib import Path

from cadbuildr.analysis import displacement_magnitudes, plot_deformation_overlay_2d
from cadbuildr.architecture.timber import SimpleStudWall


def main() -> None:
    wall = SimpleStudWall(id="wall_a", width=3.6, height=2.7, stud_count=7)
    model, result = wall.run_static(level="standard")

    magnitudes = displacement_magnitudes(result)
    max_node = max(magnitudes, key=magnitudes.get)

    fig, _ = plot_deformation_overlay_2d(
        model,
        result,
        plane="xz",
        scale=140.0,
        title="Simple stud wall (undeformed vs deformed, scaled)",
    )
    out_path = Path(__file__).resolve().parent / "out" / "simple_stud_wall_overlay.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=170, bbox_inches="tight")

    print("=== Simple stud wall analysis ===")
    print(f"Nodes: {len(model.nodes)}")
    print(f"Beam elements: {len(model.beam_elements)}")
    print(f"Load cases: {list(model.load_cases.keys())}")
    print(f"Max displacement node: {max_node}")
    print(f"Max displacement magnitude: {magnitudes[max_node]:.6e}")
    print(f"Plot saved: {out_path}")


if __name__ == "__main__":
    main()

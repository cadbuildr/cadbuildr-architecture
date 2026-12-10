"""Cabin in an ISO 20 ft shipping container.

A real ``ContainerShell("1CC")``: ISO 668 external size 6058 x 2438 x
2591 mm with the castings at 5853 x 2259 centres [S20], ISO 1161 corner
fittings 178 x 162 x 118 with their top apertures [S27][S28], corrugated
2 mm walls (209 pitch, 20 deep [S136]), a 28 mm ply floor [S30] and the
double doors on the east end (2286 mm opening, the ISO minimum [S20]).

A door and a window are cut in the long south side and a window in the
north side. Each opening is framed in the lightest EN 10219 hollow section
whose two jambs replace the corrugated steel removed, and no wall loses
more than 50 % of its length (IBC 3115 simplified method, Florida text
[S35]); a wider window raises ``ContainerError``. Built to the IBC, whose
section 3115 covers container buildings [S33]: the 914 mm door opening
takes a 36 x 80 in leaf [S14]. Prints the checks.

Run: python container_cabin_20ft.py  (or Play in the CADbuildr Prototype)
"""

from cadbuildr.foundation import show
from cadbuildr.architecture.containers import ContainerOpening, ContainerShell

cabin = ContainerShell(
    "1CC",
    openings=[
        ContainerOpening.door(1500, "south"),
        ContainerOpening.window(4200, "south"),
        ContainerOpening.window(1200, "north", width=900),
    ],
    name="container_cabin_20ft",
)

if __name__ == "__main__":
    print(*cabin.check(), sep="\n")
    for f in cabin.plan.frames:
        o = f["opening"]
        print(f"{f['wall']} {o.kind} {o.width:.0f} wide: frame {f['section']}")
    show(cabin)

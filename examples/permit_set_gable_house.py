"""Permit drawings for the two-storey UK gable house.

``house.permit_set("UK")`` draws every sheet the model can make: a plan per
storey, the four elevations and section A-A, each auto-scaled onto the
smallest ISO 216 A sheet at the largest architectural scale (1:50 / 1:100
/ 1:200 [S43][S44]), ISO 128 pens (line group 0.5 up to A2, 0.7 on A1 / A0
[S40][S41]), dimension chains, level marks, a north point and an ISO 7200
title block. ``missing`` lists what needs site data (UK: the location
plan, site edged red [S50]). Try "IBC" (NCS A-101 / A-201 / A-301 [S45]),
"FR" (PCMI3 / PCMI5 [S46]) or "DE" (Bauzeichnungen at 1:100 [S49]).

Run: python permit_set_gable_house.py  (writes SVG sheets to the temp folder)
"""

import tempfile
from pathlib import Path

from cadbuildr.architecture import Building

house = Building(
    width=10000, depth=8000, storeys=2, roof="gable", code="UK",
    rooms=[("Main room", 32.0), ("Second room", 22.0)], corridor=False,
    name="gable_house",
)  # fmt: skip

if __name__ == "__main__":
    ps = house.permit_set(
        "UK", created_by="CADbuildr architecture", approved_by="(not approved)",
        legal_owner="(owner)", date_of_issue="(date)",
    )  # fmt: skip
    print(ps.index())
    print(*ps.check(), sep="\n")
    out = Path(tempfile.gettempdir())
    for s in ps.sheets:
        (out / f"gable_house_{s.id}.svg").write_text(s.svg())
    print("sheets in", out)

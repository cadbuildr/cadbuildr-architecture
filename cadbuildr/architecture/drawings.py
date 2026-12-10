"""Drawings from the storey data: elevations, a section, the ISO
128 pen set, dimension chains, a north arrow, an ISO 7200 title block,
sheets auto-scaled onto ISO 216 A sizes and a permit-set sheet index per
jurisdiction.

Views are SVG in model millimetres; ``scale`` sets the pens so that a
0.5 mm line prints 0.5 mm at that scale. ``Sheet`` places views on a
paper-mm page.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from .codes import Finding, UnknownCodeValue, resolve_code
from .elements import ArchitectureError

# ISO 128 line widths (mm) [S40][S41]; line group 0.5 for <= A2, 0.7 for
# A1 / A0. Wide = the group, narrow = one step of 2 below (the 1:2 ratio
# is in ISO 128-2:2020, paywalled: unverified).
ISO_128_SERIES = (0.13, 0.18, 0.25, 0.35, 0.5, 0.7, 1.0, 1.4, 2.0)


@dataclass(frozen=True)
class PenSet:
    wide: float  # cut walls, slabs, outlines in section
    medium: float  # visible outlines in elevation
    narrow: float  # dimensions, openings, hatching
    extra: float  # grids, hidden

    @staticmethod
    def for_group(group: float) -> "PenSet":
        if group not in (0.5, 0.7):
            raise ArchitectureError(
                "ISO 128 line group must be 0.5 (<= A2) or 0.7 (A1 / A0)"
            )
        i = ISO_128_SERIES.index(group)
        return PenSet(
            group, ISO_128_SERIES[i - 1], ISO_128_SERIES[i - 2], ISO_128_SERIES[i - 4]
        )


PENS = {"0.5": PenSet.for_group(0.5), "0.7": PenSet.for_group(0.7)}

# ISO 216 A sizes, portrait (w, h) mm [S43]
A_SIZES: Dict[str, Tuple[float, float]] = {
    "A4": (210.0, 297.0),
    "A3": (297.0, 420.0),
    "A2": (420.0, 594.0),
    "A1": (594.0, 841.0),
    "A0": (841.0, 1189.0),
}
# Architectural scales, largest first [S44]
SCALES = (50, 100, 200, 500)
# Layout choices, not ISO 5457 (its 20 / 10 mm margins are unverified)
SHEET_MARGIN = 10.0
TITLE_BLOCK = (170.0, 40.0)  # w x h on the sheet (layout choice)
TEXT_MM = 2.5  # lettering height on paper
LINE = "#1a1a1a"


def line_group(sheet: str) -> float:
    """0.5 up to A2, 0.7 on A1 / A0 [S40]."""
    return 0.7 if sheet in ("A1", "A0") else 0.5


# --------------------------------------------------------------------------- #
# SVG primitives (model mm; pens in paper mm x scale)
# --------------------------------------------------------------------------- #


class _Svg:
    def __init__(self, scale: float, pens: PenSet):
        self.s, self.p, self.el = float(scale), pens, []

    def w(self, pen: float) -> float:
        return pen * self.s

    def line(self, x0, z0, x1, z1, pen, dash: str = ""):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.el.append(
            f'<line x1="{x0:.1f}" y1="{-z0:.1f}" x2="{x1:.1f}" y2="{-z1:.1f}" '
            f'stroke="{LINE}" stroke-width="{self.w(pen):.2f}"{d}/>'
        )

    def poly(self, pts, pen, fill="none", close=True):
        tag = "polygon" if close else "polyline"
        p = " ".join(f"{x:.1f},{-z:.1f}" for x, z in pts)
        self.el.append(
            f'<{tag} points="{p}" fill="{fill}" stroke="{LINE}" '
            f'stroke-width="{self.w(pen):.2f}" stroke-linejoin="miter"/>'
        )

    def rect(self, x0, z0, x1, z1, pen, fill="none"):
        self.poly([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], pen, fill)

    def text(self, x, z, s, size=TEXT_MM, anchor="middle", rotate=0.0):
        r = f' transform="rotate({rotate:.0f} {x:.1f} {-z:.1f})"' if rotate else ""
        self.el.append(
            f'<text x="{x:.1f}" y="{-z:.1f}" font-family="Helvetica, Arial, sans-serif" '
            f'font-size="{size * self.s:.1f}" text-anchor="{anchor}" '
            f'dominant-baseline="middle"{r}>{s}</text>'
        )

    def svg(self, x0, z0, x1, z1) -> str:
        w, h = x1 - x0, z1 - z0
        head = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w / self.s:.1f}mm" '
            f'height="{h / self.s:.1f}mm" viewBox="{x0:.1f} {-z1:.1f} {w:.1f} {h:.1f}">'
            f'<rect x="{x0:.1f}" y="{-z1:.1f}" width="{w:.1f}" height="{h:.1f}" fill="white"/>'
        )
        return head + "\n" + "\n".join(self.el) + "\n</svg>\n"


def dimension_chain(
    svg: _Svg, points: Sequence[float], at: float, vertical=False, other=0.0
):
    """A chain of dimensions through ``points`` (sorted), drawn on the line
    ``at`` (z for horizontal chains, x for vertical), with 45 deg ticks and
    each segment's length; ``other`` = where the extension lines start."""
    pts = sorted(set(round(p, 1) for p in points))
    pen, t = svg.p.narrow, 1.5 * svg.s  # 1.5 mm ticks on paper
    if vertical:
        svg.line(at, pts[0], at, pts[-1], pen)
    else:
        svg.line(pts[0], at, pts[-1], at, pen)
    for p in pts:
        if vertical:
            svg.line(other, p, at + t, p, pen)
            svg.line(at - t, p - t, at + t, p + t, svg.p.medium)
        else:
            svg.line(p, other, p, at - t, pen)
            svg.line(p - t, at - t, p + t, at + t, svg.p.medium)
    for a, b in zip(pts, pts[1:]):
        if b - a < 1:
            continue
        if vertical:
            svg.text(at - 2.0 * svg.s, (a + b) / 2, f"{b - a:.0f}", rotate=-90)
        else:
            svg.text((a + b) / 2, at + 2.0 * svg.s, f"{b - a:.0f}")


def north_arrow(svg: _Svg, x: float, z: float, size_mm: float = 12.0):
    """A north point: circle + filled half arrow + N (no normative symbol in
    the sources; the UK asks for a north point on plans [S50])."""
    r = size_mm / 2 * svg.s
    svg.el.append(
        f'<circle cx="{x:.1f}" cy="{-z:.1f}" r="{r:.1f}" fill="none" stroke="{LINE}" '
        f'stroke-width="{svg.w(svg.p.narrow):.2f}"/>'
    )
    svg.poly(
        [(x, z + r), (x - 0.45 * r, z - 0.7 * r), (x, z - 0.35 * r)],
        svg.p.narrow,
        fill=LINE,
    )
    svg.poly([(x, z + r), (x + 0.45 * r, z - 0.7 * r), (x, z - 0.35 * r)], svg.p.narrow)
    svg.text(x, z + r + 3.0 * svg.s, "N")


def level_mark(svg: _Svg, x: float, z: float, label: str):
    t = 2.0 * svg.s
    svg.poly([(x, z), (x - t, z + t), (x + t, z + t)], svg.p.narrow)
    svg.text(x - 1.5 * t, z + 0.6 * t, label, anchor="end")


# --------------------------------------------------------------------------- #
# Roof silhouettes
# --------------------------------------------------------------------------- #


def _roof_silhouette(b, along: bool) -> List[Tuple[float, float]]:
    """Roof outline seen square to a facade: ``along`` = looking at the
    south / north face (u along X), else the east / west face (u along Y).
    From the roof's ridge height, pitch and overhang."""
    W, D, o, p = b.width, b.depth, b.overhang, math.radians(b.pitch)
    top, plate = b.height, b.storeys * b.storey_height
    kind = b.roof_kind
    if kind == "flat":
        par = getattr(b.roof, "parapet", 0.0)
        e = 0.0 if par > 0 else o
        half = (W if along else D) / 2 + e
        return [(-half, plate), (half, plate), (half, top), (-half, top)]
    if kind in ("gable", "hip"):
        rise = (D / 2 + o) * math.tan(p)
        eave = top - rise
        if not along:
            return [(-(D / 2 + o), eave), (D / 2 + o, eave), (0.0, top)]
        if kind == "gable":
            return [
                (-(W / 2 + o), eave),
                (W / 2 + o, eave),
                (W / 2 + o, top),
                (-(W / 2 + o), top),
            ]
        r = max(W - D, 0.0) / 2
        return [(-(W / 2 + o), eave), (W / 2 + o, eave), (r, top), (-r, top)]
    if kind == "skillion":
        low = top - (D + 2 * o) * math.tan(p)
        if along:
            return [
                (-(W / 2 + o), low),
                (W / 2 + o, low),
                (W / 2 + o, top),
                (-(W / 2 + o), top),
            ]
        return [
            (-(D / 2 + o), low),
            (D / 2 + o, top),
            (D / 2 + o, plate),
            (-(D / 2 + o), plate),
        ]
    raise ArchitectureError(
        f"elevations / sections of a {kind} roof are not drawn yet "
        "(gable, hip, skillion, flat are)"
    )


# --------------------------------------------------------------------------- #
# Elevation and section
# --------------------------------------------------------------------------- #

FACADE_VIEW = {"south": True, "north": True, "east": False, "west": False}


def _facade_openings(b, facade):
    """(u0, u1, z0, z1) of each opening seen from outside, u from the
    facade's left end (centred view coordinates)."""
    along = FACADE_VIEW[facade]
    L = b.width if along else b.depth - 2 * b.wall_thickness
    out = []
    for o in b.openings:
        if o.wall != facade:
            continue
        ks = range(b.storeys) if o.storeys is None else o.storeys
        for k in ks:
            z0 = k * b.storey_height + b.slab_thickness + o.sill
            u = -L / 2 + o.offset
            out.append((u - o.width / 2, u + o.width / 2, z0, z0 + o.height, o.kind))
    return out


def elevation_svg(b, facade: str = "south", scale: float = 100.0, pens: PenSet = PENS["0.5"],
                  title: Optional[str] = None) -> str:  # fmt: skip
    """Elevation of ``facade``: walls, slab edges, openings, the roof
    silhouette, a height chain, an opening chain and level marks."""
    if facade not in FACADE_VIEW:
        raise ArchitectureError(
            f"facade must be one of {tuple(FACADE_VIEW)}, got {facade!r}"
        )
    along = FACADE_VIEW[facade]
    s = _Svg(scale, pens)
    half = (b.width if along else b.depth) / 2
    plate = b.storeys * b.storey_height
    s.line(-half - 3000, 0, half + 3000, 0, pens.wide)  # ground
    s.rect(-half, 0, half, plate, pens.medium)
    roof = _roof_silhouette(b, along)
    eave = min(z for _, z in roof)
    if eave > plate + 1:  # the heel band under the eaves (gable / hip infill)
        s.rect(-half, plate, half, eave, pens.narrow)
    for k in range(1, b.storeys):
        s.line(
            -half, k * b.storey_height, half, k * b.storey_height, pens.narrow, "6 3"
        )
    ops = _facade_openings(b, facade)
    for u0, u1, z0, z1, kind in ops:
        s.rect(u0, z0, u1, z1, pens.medium)
        if kind == "window":
            s.line(u0, (z0 + z1) / 2, u1, (z0 + z1) / 2, pens.narrow)
    s.poly(roof, pens.medium)
    # chains: heights on the right, openings below
    xr = half + 12 * scale
    dimension_chain(s, [0.0] + [k * b.storey_height for k in range(1, b.storeys + 1)] + [b.height],
                    xr, vertical=True, other=half + 2 * scale)  # fmt: skip
    if ops:
        us = [-half, half] + [u for op in ops for u in op[:2]]
        dimension_chain(s, us, -10 * scale, other=-2 * scale)
    dimension_chain(s, [-half, half], -18 * scale, other=-2 * scale)
    # finished floor levels (top of slab) and the wall plate, as on the section
    for z in _levels(b):
        level_mark(s, -half - 6 * scale, z, f"{z / 1000:+.3f}")
    s.text(
        0,
        b.height + 12 * scale,
        title or f"{facade.capitalize()} elevation 1:{scale:g}",
        size=3.5,
    )
    m = 30 * scale
    return s.svg(-half - m, -26 * scale, half + m, b.height + 18 * scale)


def _levels(b) -> List[float]:
    """Finished floor levels (top of each storey slab) and the wall plate."""
    H, ts = b.storey_height, b.slab_thickness
    return [k * H + ts for k in range(b.storeys)] + [b.storeys * H]


def section_svg(
    b, scale: float = 100.0, pens: PenSet = PENS["0.5"], title: Optional[str] = None
) -> str:
    """Section A-A across the depth at x = 0, looking west: cut slabs and
    exterior walls (filled, wide pen), roof silhouette, levels and a height
    chain."""
    s = _Svg(scale, pens)
    D, t, H, ts = b.depth, b.wall_thickness, b.storey_height, b.slab_thickness
    half = D / 2
    s.line(-half - 3000, 0, half + 3000, 0, pens.wide)
    for k in range(b.storeys):
        z = k * H
        s.rect(-half, z, half, z + ts, pens.wide, fill="#9a9a9a")  # cut slab
        for y0 in (-half, half - t):
            s.rect(y0, z + ts, y0 + t, z + H, pens.wide, fill="#2b2b2b")  # cut wall
    plate = b.storeys * H
    eave = min(z for _, z in _roof_silhouette(b, False))
    if eave > plate + 1:  # walls run up to the eaves (heel)
        for y0 in (-half, half - t):
            s.rect(y0, plate, y0 + t, eave, pens.wide, fill="#2b2b2b")
    for z in _levels(b):
        level_mark(s, -half - 6 * scale, z, f"{z / 1000:+.3f}")
    s.poly(_roof_silhouette(b, False), pens.wide)
    s.line(-half, plate, half, plate, pens.narrow, "6 3")
    xr = half + 12 * scale
    zs = [0.0] + [k * H + ts for k in range(1, b.storeys)] + [plate, b.height]
    dimension_chain(s, zs, xr, vertical=True, other=half + 2 * scale)
    dimension_chain(
        s, [-half, -half + t, half - t, half], -10 * scale, other=-2 * scale
    )
    s.text(0, b.height + 12 * scale, title or f"Section A-A 1:{scale:g}", size=3.5)
    m = 30 * scale
    return s.svg(-half - m, -18 * scale, half + m, b.height + 18 * scale)


# --------------------------------------------------------------------------- #
# Title block, sheets, permit sets
# --------------------------------------------------------------------------- #

ISO_7200_FIELDS = (
    "title", "created_by", "approved_by", "legal_owner",
    "document_type", "drawing_number", "sheet", "date_of_issue",
)  # fmt: skip


@dataclass
class TitleBlock:
    """The eight ISO 7200 mandatory fields [S40]. Empty fields are drawn
    as blanks and reported by ``check()``."""

    title: str = ""
    created_by: str = ""
    approved_by: str = ""
    legal_owner: str = ""
    document_type: str = ""
    drawing_number: str = ""
    sheet: str = ""
    date_of_issue: str = ""

    def check(self) -> List[Finding]:
        missing = [f for f in ISO_7200_FIELDS if not getattr(self, f)]
        return [Finding("ISO 7200 title block fields", 8 - len(missing),
                        "8 of 8" + (f" (missing: {', '.join(missing)})" if missing else ""),
                        not missing, "ISO 7200 via [S40]")]  # fmt: skip

    def svg(self, x: float, y: float, pens: PenSet) -> str:
        """Bottom-right block, paper mm, top-left corner at (x, y)."""
        w, h = TITLE_BLOCK
        el = [
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="white" stroke="{LINE}" stroke-width="{pens.wide}"/>'
        ]
        rows = [("title", "drawing_number"), ("document_type", "sheet"),
                ("created_by", "approved_by"), ("legal_owner", "date_of_issue")]  # fmt: skip
        rh = h / len(rows)
        for i, (a, c) in enumerate(rows):
            yy = y + i * rh
            if i:
                el.append(
                    f'<line x1="{x}" y1="{yy}" x2="{x + w}" y2="{yy}" stroke="{LINE}" stroke-width="{pens.narrow}"/>'
                )
            for j, key in enumerate((a, c)):
                xx = x + j * w * 0.62
                el.append(
                    f'<text x="{xx + 1.5}" y="{yy + 3}" font-family="Helvetica, Arial, sans-serif" font-size="1.8">{key.replace("_", " ")}</text>'
                )
                el.append(
                    f'<text x="{xx + 1.5}" y="{yy + rh - 2}" font-family="Helvetica, Arial, sans-serif" font-size="{3.5 if key == "title" else 2.5}">{getattr(self, key)}</text>'
                )
        el.append(
            f'<line x1="{x + w * 0.62}" y1="{y}" x2="{x + w * 0.62}" y2="{y + h}" stroke="{LINE}" stroke-width="{pens.narrow}"/>'
        )
        return "\n".join(el)


def _viewbox(svg: str) -> Tuple[float, float, float, float]:
    m = re.search(r'viewBox="([-\d.]+) ([-\d.]+) ([-\d.]+) ([-\d.]+)"', svg)
    return tuple(float(v) for v in m.groups())  # type: ignore[return-value]


def fit(extent: Tuple[float, float], sheet: Optional[str] = None,
        scales: Sequence[int] = SCALES, max_sheet: str = "A1") -> Tuple[str, int]:  # fmt: skip
    """``(sheet, scale)``: the largest scale whose drawing (model mm) fits
    the sheet inside the margins and above the title block; ``sheet=None``
    tries A4 .. ``max_sheet`` (landscape or portrait) and keeps the
    smallest sheet at the largest scale. The scale comes from the extent,
    never fixed."""
    order = list(A_SIZES)
    names = [sheet] if sheet else order[: order.index(max_sheet) + 1]
    for sc in scales:
        for n in names:
            if n not in A_SIZES:
                raise ArchitectureError(
                    f"sheet must be one of {tuple(A_SIZES)}, got {n!r}"
                )
            for w, h in (A_SIZES[n], A_SIZES[n][::-1]):
                aw, ah = w - 2 * SHEET_MARGIN, h - 2 * SHEET_MARGIN - TITLE_BLOCK[1]
                if extent[0] / sc <= aw and extent[1] / sc <= ah:
                    return n, sc
    raise ArchitectureError(
        f"a {extent[0]:.0f} x {extent[1]:.0f} mm drawing fits no A sheet at 1:{scales[-1]}"
    )


@dataclass
class Sheet:
    """One drawing sheet: an id (``A-101``, ``PCMI5``…), its views and the
    paper they fit."""

    id: str
    title: str
    views: List[str]
    size: str = ""
    scale: int = 0
    landscape: bool = True
    block: TitleBlock = field(default_factory=TitleBlock)

    def svg(self) -> str:
        """The sheet in paper mm: border, views side by side, title block."""
        w, h = A_SIZES[self.size]
        if self.landscape:
            w, h = h, w
        pens = PenSet.for_group(line_group(self.size))
        el = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}mm" height="{h}mm" viewBox="0 0 {w} {h}">',
              f'<rect width="{w}" height="{h}" fill="white"/>',
              f'<rect x="{SHEET_MARGIN}" y="{SHEET_MARGIN}" width="{w - 2 * SHEET_MARGIN}" '
              f'height="{h - 2 * SHEET_MARGIN}" fill="none" stroke="{LINE}" stroke-width="{pens.wide}"/>']  # fmt: skip
        cols = _columns(len(self.views))
        boxes = [_viewbox(v) for v in self.views]
        cw = max(bx[2] for bx in boxes) / self.scale + 5
        ch = max(bx[3] for bx in boxes) / self.scale + 5
        for i, (v, (vx, vy, vw, vh)) in enumerate(zip(self.views, boxes)):
            x = SHEET_MARGIN + 5 + (i % cols) * cw
            y = SHEET_MARGIN + 5 + (i // cols) * ch
            inner = v.split(">", 1)[1].rsplit("</svg>", 1)[0]
            el.append(f'<svg x="{x:.1f}" y="{y:.1f}" width="{vw / self.scale:.1f}" height="{vh / self.scale:.1f}" '
                      f'viewBox="{vx} {vy} {vw} {vh}">{inner}</svg>')  # fmt: skip
        el.append(
            self.block.svg(
                w - SHEET_MARGIN - TITLE_BLOCK[0],
                h - SHEET_MARGIN - TITLE_BLOCK[1],
                pens,
            )
        )
        el.append("</svg>")
        return "\n".join(el) + "\n"


def _columns(n: int) -> int:
    """Views per row: four elevations go 2 x 2."""
    return 2 if n == 4 else n


def _rescale_plan(svg: str, scale: float) -> str:
    """floor_plan_svg pens / lettering are set for 1:100; scale them."""
    k = scale / 100.0
    svg = re.sub(
        r'stroke-width="([\d.]+)"',
        lambda m: f'stroke-width="{float(m.group(1)) * k:.1f}"',
        svg,
    )
    svg = re.sub(
        r'font-size="([\d.]+)"',
        lambda m: f'font-size="{float(m.group(1)) * k:.1f}"',
        svg,
    )
    return svg.replace("1:100", f"1:{scale:g}")


# Sheet index per jurisdiction: (id, title, kind); kinds: plan k, elevations, section
def _index(code: str, n: int) -> Tuple[List[Tuple[str, str, str]], List[str], str]:
    if code in ("IBC", "IRC"):
        # NCS v6: discipline A, type 1 plans / 2 elevations / 3 sections [S45]
        idx = [
            (f"A-1{k + 1:02d}", f"Floor plan, storey {k}", f"plan{k}") for k in range(n)
        ]
        idx += [
            ("A-201", "Elevations", "elevations"),
            ("A-301", "Section A-A", "section"),
        ]
        return idx, ["G-001 cover / code analysis: US permit-set contents are not sourced",
                     "site plan: needs site data"], "[S45]"  # fmt: skip
    if code == "FR":
        # Cerfa 13406 pieces [S46][S47]: only PCMI3 / PCMI5 come from the model
        return ([("PCMI3", "Plan en coupe", "section"), ("PCMI5", "Plan des facades et des toitures", "elevations")],
                ["PCMI1 plan de situation", "PCMI2 plan de masse", "PCMI4 notice",
                 "PCMI6 insertion graphique", "PCMI7 / PCMI8 photographies"], "[S46][S47]")  # fmt: skip
    if code == "DE":
        # Bauantrag: Bauzeichnungen 1:100 (Grundrisse, Schnitte, Ansichten) [S49]
        idx = [
            (f"G{k}", f"Grundriss {k}. Geschoss" if k else "Grundriss EG", f"plan{k}")
            for k in range(n)
        ]
        idx += [("S1", "Schnitt A-A", "section"), ("A1", "Ansichten", "elevations")]
        return idx, ["Lageplan 1:1000 / 1:500 (cadastre)", "Baubeschreibung", "GRZ / GFZ calculation",
                     "structural and thermal proofs", "drainage plan"], "[S49]"  # fmt: skip
    if code == "UK":
        idx = [
            (f"P{k + 1:02d}", f"Floor plan, storey {k}", f"plan{k}") for k in range(n)
        ]
        idx += [("E01", "Elevations", "elevations"), ("S01", "Section A-A", "section")]
        return idx, ["location plan 1:1250 / 1:2500, site edged red [S50]"], "[S50]"
    raise UnknownCodeValue(f"no permit-set sheet index for {code} in the sources")


@dataclass
class PermitSet:
    jurisdiction: str
    sheets: List[Sheet]
    missing: List[str]
    source: str

    def index(self) -> str:
        rows = [f"{s.id:8s} {s.title}  ({s.size}, 1:{s.scale})" for s in self.sheets]
        rows += [f"{'--':8s} not from the model: {m}" for m in self.missing]
        return "\n".join(rows)

    def check(self) -> List[Finding]:
        out = [f for s in self.sheets[:1] for f in s.block.check()]
        out.append(Finding("sheets the model cannot draw", len(self.missing),
                           "; ".join(self.missing) or "none", None if self.missing else True, self.source))  # fmt: skip
        return out


def permit_set(b, jurisdiction: Optional[str] = None, **title_block) -> PermitSet:
    """The sheets a permit application needs that the model can draw, each
    auto-scaled onto the smallest A sheet at the largest scale (DE caps
    Bauzeichnungen at 1:100 [S49]), with an ISO 7200 title block; ``missing``
    lists the pieces that need site data or text."""
    code = resolve_code(jurisdiction or b.code)
    idx, missing, src = _index(code, b.storeys)
    scales = tuple(s for s in SCALES if s <= 100) if code == "DE" else SCALES
    sheets = []
    for i, (sid, title, kind) in enumerate(idx, start=1):
        if kind.startswith("plan"):
            k = int(kind[4:])
            raw = [lambda sc, k=k: _rescale_plan(b.floor_plan_svg(k), sc)]
        elif kind == "section":
            raw = [lambda sc: section_svg(b, sc)]
        else:
            raw = [
                lambda sc, f=f: elevation_svg(b, f, sc)
                for f in ("south", "east", "north", "west")
            ]
        # extent at 1:1 from the views drawn at 1:100 (pens scale, geometry does not)
        boxes = [_viewbox(r(100.0)) for r in raw]
        cols = _columns(len(boxes))
        rows = math.ceil(len(boxes) / cols)
        ext = (cols * (max(bx[2] for bx in boxes) + 500) + 500,
               rows * (max(bx[3] for bx in boxes) + 500) + 500)  # fmt: skip
        size, sc = fit(ext, None, scales)
        w, h = A_SIZES[size]
        land = (ext[0] / sc <= h - 2 * SHEET_MARGIN
                and ext[1] / sc <= w - 2 * SHEET_MARGIN - TITLE_BLOCK[1])  # fmt: skip
        tb = TitleBlock(**{"title": f"{b.name.value}: {title}", "document_type": "permit drawing",
                           "drawing_number": sid, "sheet": f"{i}/{len(idx)}", **title_block})  # fmt: skip
        sheets.append(
            Sheet(sid, title, [r(float(sc)) for r in raw], size, sc, land, tb)
        )
    return PermitSet(code, sheets, missing, src)


__all__ = [
    "A_SIZES",
    "ISO_128_SERIES",
    "PENS",
    "PenSet",
    "PermitSet",
    "SCALES",
    "Sheet",
    "TitleBlock",
    "dimension_chain",
    "elevation_svg",
    "fit",
    "north_arrow",
    "permit_set",
    "section_svg",
]

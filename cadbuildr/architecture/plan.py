"""2D floor plans as SVG, drawn from a ``Building``'s storey plans.

Conventions (ISO 128 / ISO 7519 architectural drawing practice, simplified):
cut walls filled dark, windows as three thin lines across the opening, doors
as a leaf line with a quarter-circle swing, stair treads with a climb
arrow, overall dimension lines with 45 deg ticks, room names with areas.
The SVG is in millimetres at 1:100 (a 20 m facade is 200 mm on paper), so
it prints to scale on A4 / A3.
"""

from __future__ import annotations

import math
from typing import List, Optional, Tuple
from xml.sax.saxutils import escape

SCALE = 100.0  # 1:100
MARGIN = 1500.0  # model mm around the drawing (dimension lines + labels)
WALL_FILL = "#2b2b2b"
PARTITION_FILL = "#6b6b6b"
LINE = "#1a1a1a"
# ISO 128 pen series 0.13 / 0.18 / 0.25 / 0.35 / 0.5 / 0.7 mm [S40]; model mm
# at 1:100 (13 model mm = a 0.13 mm line on paper). Cut walls are fills.
THIN = 13.0  # 0.13 mm: hatching, treads, window lines
MEDIUM = 25.0  # 0.25 mm: door leaves, jambs, dimension ticks
TEXT = 220.0  # 2.2 mm text at 1:100
DIM_OFFSET = 700.0


def _rect_poly(sx, sy, dx, dy, a, b, t):
    """Corners of the wall piece from ``a`` to ``b`` along (dx, dy), thickness t."""
    nx, ny = -dy, dx
    h = t / 2.0
    p = [
        (sx + dx * a + nx * h, sy + dy * a + ny * h),
        (sx + dx * b + nx * h, sy + dy * b + ny * h),
        (sx + dx * b - nx * h, sy + dy * b - ny * h),
        (sx + dx * a - nx * h, sy + dy * a - ny * h),
    ]
    return p


def _pts(p) -> str:
    return " ".join(f"{x:.1f},{-y:.1f}" for x, y in p)


def _line(x0, y0, x1, y1, w=THIN, color=LINE) -> str:
    return f'<line x1="{x0:.1f}" y1="{-y0:.1f}" x2="{x1:.1f}" y2="{-y1:.1f}" stroke="{color}" stroke-width="{w:g}"/>'


def _text(x, y, s, size=TEXT, anchor="middle", rotate=0.0) -> str:
    tr = f' transform="rotate({rotate:g} {x:.1f} {-y:.1f})"' if rotate else ""
    return (
        f'<text x="{x:.1f}" y="{-y:.1f}" font-family="Helvetica, Arial, sans-serif" '
        f'font-size="{size:g}" text-anchor="{anchor}" dominant-baseline="middle"{tr}>{escape(s)}</text>'
    )


def _dim(x0, y0, x1, y1, off_x, off_y, label) -> List[str]:
    """A dimension line between two points, offset by (off_x, off_y)."""
    a = (x0 + off_x, y0 + off_y)
    b = (x1 + off_x, y1 + off_y)
    out = [
        _line(x0, y0, a[0] + 0.15 * off_x, a[1] + 0.15 * off_y),
        _line(x1, y1, b[0] + 0.15 * off_x, b[1] + 0.15 * off_y),
        _line(a[0], a[1], b[0], b[1]),
    ]
    tick = 120.0
    for px, py in (a, b):
        out.append(_line(px - tick, py - tick, px + tick, py + tick, MEDIUM))
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    vertical = abs(x1 - x0) < abs(y1 - y0)
    if vertical:
        out.append(
            _text(mx + 250 * math.copysign(1, off_x or 1), my, label, rotate=-90)
        )
    else:
        out.append(_text(mx, my + 250 * math.copysign(1, off_y or 1), label))
    return out


Box = Tuple[float, float, float, float]  # x0, y0, x1, y1
LABEL_GAP = 80.0  # clear space around a room label (model mm)
CHAR_WIDTH = 0.58  # Helvetica average advance, in font sizes


def _door_swings(plan) -> List[Box]:
    """The square each door leaf sweeps (hinge on the inside face)."""
    out = []
    for wp in plan.walls:
        (sx, sy), (dx, dy), t = wp.start, wp.direction, wp.thickness
        nx, ny = -dy, dx
        for o in wp.openings:
            if o.kind != "door":
                continue
            a, w = o.offset - o.width / 2, o.width
            hx, hy = sx + dx * a + nx * t / 2, sy + dy * a + ny * t / 2
            xs = (hx, hx + dx * w, hx + nx * w, hx + dx * w + nx * w)
            ys = (hy, hy + dy * w, hy + ny * w, hy + dy * w + ny * w)
            out.append((min(xs), min(ys), max(xs), max(ys)))
    return out


def _hits(a: Box, b: Box) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def room_label(room, swings: List[Box]) -> Tuple[float, float, float, Box]:
    """(x, y, font size, box) of a room's two-line label (name over area):
    the largest size up to ``TEXT`` that fits the room's width, at the
    position nearest the room centre whose box clears every door swing."""
    name, area = room.name, f"{room.area_m2:.1f} m²"
    chars = max(len(name), 0.8 * len(area))
    rw = room.x1 - room.x0 - 2 * LABEL_GAP
    size = max(min(TEXT, rw / (chars * CHAR_WIDTH)), TEXT * 0.5)
    hw = chars * CHAR_WIDTH * size / 2 + LABEL_GAP
    up, down = 150.0 / TEXT * size + size / 2, 200.0 / TEXT * size + 0.4 * size
    cx, cy = (room.x0 + room.x1) / 2, (room.y0 + room.y1) / 2
    step = 100.0
    cands = []
    for i in range(-60, 61):
        for j in range(-30, 31):
            x, y = cx + j * step, cy + i * step
            box = (x - hw, y - down - LABEL_GAP, x + hw, y + up + LABEL_GAP)
            if box[0] < room.x0 or box[2] > room.x1:
                continue
            if box[1] < room.y0 or box[3] > room.y1:
                continue
            cands.append(((x - cx) ** 2 + (y - cy) ** 2, x, y, box))
    cands.sort(key=lambda c: c[0])
    for _, x, y, box in cands:
        if not any(_hits(box, s) for s in swings):
            return x, y, size, box
    box = (cx - hw, cy - down, cx + hw, cy + up)
    return cx, cy, size, box  # nothing clear: centre it


def std_corridor() -> float:
    from . import standards

    return standards.CORRIDOR_WIDTH + standards.INTERIOR_WALL


def floor_plan_svg(building, storey: int = 0, title: Optional[str] = None) -> str:
    """SVG floor plan of ``building.plans[storey]``: walls cut at window
    height, openings, doors with swings, stair, rooms with areas, overall
    dimensions, title and scale."""
    if not 0 <= storey < len(building.plans):
        raise IndexError(f"storey {storey} out of range 0..{len(building.plans) - 1}")
    plan = building.plans[storey]
    W, D = building.width, building.depth
    x0, y0 = -W / 2 - MARGIN, -D / 2 - MARGIN - 600
    vw, vh = W + 2 * MARGIN, D + 2 * MARGIN + 1200
    el: List[str] = []

    for wp in plan.walls:
        (sx, sy), (dx, dy), L, t = wp.start, wp.direction, wp.length, wp.thickness
        fill = WALL_FILL if wp.exterior else PARTITION_FILL
        cuts: List[Tuple[float, float]] = sorted(
            (o.offset - o.width / 2, o.offset + o.width / 2) for o in wp.openings
        )
        a = 0.0
        for c0, c1 in cuts + [(L, L)]:
            if c0 > a:
                el.append(
                    f'<polygon points="{_pts(_rect_poly(sx, sy, dx, dy, a, c0, t))}" fill="{fill}"/>'
                )
            a = c1
        nx, ny = -dy, dx  # +normal = inside
        for o in wp.openings:
            a, b = o.offset - o.width / 2, o.offset + o.width / 2
            if o.kind == "window":
                for f in (-t / 2, 0.0, t / 2):
                    el.append(
                        _line(
                            sx + dx * a + nx * f,
                            sy + dy * a + ny * f,
                            sx + dx * b + nx * f,
                            sy + dy * b + ny * f,
                        )
                    )
                for s in (a, b):  # jambs
                    el.append(
                        _line(
                            sx + dx * s - nx * t / 2,
                            sy + dy * s - ny * t / 2,
                            sx + dx * s + nx * t / 2,
                            sy + dy * s + ny * t / 2,
                            MEDIUM,
                        )
                    )
            else:
                # leaf hinged at ``a`` on the inside face, opening inward 90 deg
                hx, hy = sx + dx * a + nx * t / 2, sy + dy * a + ny * t / 2
                w = o.width
                lx, ly = hx + nx * w, hy + ny * w
                el.append(_line(hx, hy, lx, ly, MEDIUM))
                ex, ey = hx + dx * w, hy + dy * w
                sweep = 1 if (dx * ny - dy * nx) > 0 else 0
                el.append(
                    f'<path d="M {lx:.1f} {-ly:.1f} A {w:.1f} {w:.1f} 0 0 {sweep} {ex:.1f} {-ey:.1f}" '
                    f'fill="none" stroke="{LINE}" stroke-width="{THIN:g}" stroke-dasharray="60 40"/>'
                )

    st = getattr(building, "wall_stack", None)
    if st is not None and len(st.layers) > 1:  # layer joints in cut walls
        for wp in plan.walls:
            if not wp.exterior:
                continue
            (sx, sy), (dx, dy), L, t = wp.start, wp.direction, wp.length, wp.thickness
            nx, ny = -dy, dx
            f = -t / 2
            for layer in st.layers[:-1]:
                f += layer.thickness
                a = 0.0
                cuts = sorted(
                    (o.offset - o.width / 2, o.offset + o.width / 2)
                    for o in wp.openings
                )
                for c0, c1 in cuts + [(L, L)]:
                    if c0 > a:
                        el.append(_line(sx + dx * a + nx * f, sy + dy * a + ny * f,
                                        sx + dx * c0 + nx * f, sy + dy * c0 + ny * f,
                                        THIN, "white"))  # fmt: skip
                    a = c1
    if plan.stair:
        for k, (fx0, fy0, fx1, fy1, n, climb) in enumerate(plan.stair.flights):
            g = (fy1 - fy0) / max(n - 1, 1)
            el.append(
                f'<rect x="{fx0:.1f}" y="{-fy1:.1f}" width="{fx1 - fx0:.1f}" height="{fy1 - fy0:.1f}" fill="none" stroke="{LINE}" stroke-width="{THIN:g}"/>'
            )
            for i in range(1, n - 1):
                el.append(_line(fx0, fy0 + i * g, fx1, fy0 + i * g))
            cx = (fx0 + fx1) / 2
            a0, a1 = (
                (fy0 + g / 2, fy1 - g / 2) if climb > 0 else (fy1 - g / 2, fy0 + g / 2)
            )
            el.append(_line(cx, a0, cx, a1, MEDIUM))
            tip = 200.0 * climb
            el.append(
                f'<polygon points="{_pts([(cx - 120, a1 - tip), (cx + 120, a1 - tip), (cx, a1)])}" fill="{LINE}"/>'
            )
            if k == 0:
                el.append(_text(cx, a0 - 300 * climb, "UP", size=TEXT * 0.8))
        for lx0, ly0, lx1, ly1 in plan.stair.landings:
            el.append(
                f'<rect x="{lx0:.1f}" y="{-ly1:.1f}" width="{lx1 - lx0:.1f}" height="{ly1 - ly0:.1f}" fill="none" stroke="{LINE}" stroke-width="{THIN:g}"/>'
            )
    if plan.void:
        vx0, vy0, vx1, vy1 = plan.void
        el.append(_line(vx0, vy0, vx1, vy1, THIN))
        el.append(_line(vx0, vy1, vx1, vy0, THIN))

    for r in plan.rooms:  # accessible bathrooms: the turning circle, dashed
        if r.circle:
            rad = r.circle / 2
            ccx, ccy = r.x1 - rad, (r.y0 + r.y1) / 2
            el.append(
                f'<circle cx="{ccx:.1f}" cy="{-ccy:.1f}" r="{rad:.1f}" fill="none" '
                f'stroke="{LINE}" stroke-width="{THIN:g}" stroke-dasharray="80 60"/>'
            )
    for up in getattr(building, "units", None) or []:  # unit tags in the corridor
        el.append(
            _text((up.x0 + up.x1) / 2, up.y1 + std_corridor() / 2 + 100,
                  f"{up.label} · {up.unit.name} · {up.gia:.1f} m² GIA", size=TEXT * 0.8)
        )  # fmt: skip
    swings = _door_swings(plan)
    for r in plan.rooms:
        if not r.name or r.name == "Stair":
            continue
        cx, cy, size, _ = room_label(r, swings)
        el.append(_text(cx, cy + 150 / TEXT * size, r.name, size=size))
        el.append(
            _text(cx, cy - 200 / TEXT * size, f"{r.area_m2:.1f} m²", size=size * 0.8)
        )

    el += _dim(-W / 2, -D / 2, W / 2, -D / 2, 0.0, -DIM_OFFSET, f"{W:.0f}")
    el += _dim(W / 2, -D / 2, W / 2, D / 2, DIM_OFFSET, 0.0, f"{D:.0f}")
    name = title or building.name.value
    el.append(
        _text(
            -W / 2,
            -D / 2 - MARGIN + 200,
            f"{name} — storey {storey}   1:100   mm",
            size=TEXT,
            anchor="start",
        )
    )
    # north point (UK: required on plans [S50]): circle, half-filled arrow, N
    nx, ny, r = W / 2 + 900, D / 2 + 600, 450.0
    el.append(
        f'<circle cx="{nx:.1f}" cy="{-ny:.1f}" r="{r:.1f}" fill="none" stroke="{LINE}" stroke-width="{THIN:g}"/>'
    )
    el.append(
        f'<polygon points="{nx:.1f},{-(ny + r):.1f} {nx - 0.45 * r:.1f},{-(ny - 0.7 * r):.1f} {nx:.1f},{-(ny - 0.35 * r):.1f}" fill="{LINE}"/>'
    )
    el.append(
        f'<polygon points="{nx:.1f},{-(ny + r):.1f} {nx + 0.45 * r:.1f},{-(ny - 0.7 * r):.1f} {nx:.1f},{-(ny - 0.35 * r):.1f}" fill="white" stroke="{LINE}" stroke-width="{THIN:g}"/>'
    )
    el.append(_text(nx, ny + r + 250, "N", size=TEXT))

    body = "\n  ".join(el)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{vw / SCALE:.1f}mm" height="{vh / SCALE:.1f}mm" '
        f'viewBox="{x0:.1f} {-(y0 + vh):.1f} {vw:.1f} {vh:.1f}">\n'
        f'  <rect x="{x0:.1f}" y="{-(y0 + vh):.1f}" width="{vw:.1f}" height="{vh:.1f}" fill="white"/>\n'
        f"  {body}\n</svg>\n"
    )


__all__ = ["SCALE", "floor_plan_svg", "room_label"]

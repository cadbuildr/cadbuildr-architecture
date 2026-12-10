"""Roofs framed by pitch: gable, hip and shed, rafters at spacing.

:class:`Roof` frames a rectangular building: common rafters at ``spacing``
on centre with a **birdsmouth** (horizontal seat on the wall plate, plumb
heel cut on its outside face), a plumb **tail** cut at the eave overhang, a
plumb **ridge** cut against a ridge board (IRC R802.3: ridge board at least
1" nominal and not less in depth than the rafter's cut end; one lumber size
deeper is used), a fascia on the tails, OSB sheathing on each slope and,
for gables, barge rafters at the rake overhang and sheathed gable-end
triangles (OSB + siding, no studs).

* ``gable``: two slopes to a central ridge.
* ``hip``: four slopes; hip rafters (one size deeper, dropped so their
  centre line is in the roof plane) from each corner to the ridge ends,
  jack rafters cut to the hips (plumb cut, the 45° cheek cut is not
  modelled), ridge length = length - span.
* ``shed``: one slope from the front wall up to the back wall, birdsmouth
  on both; the back wall must be :attr:`Roof.back_raise` higher.

Roof frame (mm): X along the ridge (building length, 0 .. ``length``), Y
across the span from the front wall's framing face (0) to the back wall's
(``span``), Z up from the top of the wall plates. ``front`` / ``back``
(``PlateBearing``) sit on the walls' ``top`` (``WallTop``) interfaces; the
second closes a loop, so a roof whose span is not the wall distance fails
``connect``.

Checks: minimum pitch for the covering (IRC R905: shingles 2:12...), the
ridge board deeper than the rafter plumb cut (R802.3), rafter bearing
>= 38 mm (R802.6), birdsmouth notch depth <= 1/4 of the rafter depth (NDS
2018 §4.4.3.2 end notch on the tension face; warning).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Literal, Optional, Tuple

import numpy as np

from cadbuildr.foundation import Assembly, make_anchor
from cadbuildr.foundation.library import Num, OneOf
from cadbuildr.architecture._library import (
    assembly,
    part,
)  # ids architecture.<sub>:<Class>

from ._geom import ArchPart, poly, rect
from ._place import Placer
from .errors import RoofGeometryError
from .framing import FramingMember, SPRUCE, stud_positions
from .interfaces import PlateBearing
from .standards import INCH, LUMBER, MIN_ROOF_PITCH, STUD_SPACINGS, lumber
from .units import length, pitch_ratio, preset

__all__ = ["Rafter", "RoofSheathing", "GableInfill", "Roof", "rafter_profile"]

OSB = "#d9b874"
SIDING = "#c8b79a"
NEXT_SIZE = {"2x4": "2x6", "2x6": "2x8", "2x8": "2x10", "2x10": "2x12", "2x12": "2x12"}


def rafter_profile(
    run: float,
    tan: float,
    depth: float,
    seat: float,
    tail: float,
    drop: float = 0.0,
    birdsmouth: bool = True,
    upper_seat: Optional[float] = None,
) -> List[Tuple[float, float]]:
    """Side profile (u along the plan run from the wall's outer face, z up
    from the plate top) of a rafter.

    Bottom edge ``z_b(u) = (u - seat) tan - drop`` (it passes through the
    plate's inner top corner); top edge ``z_b + depth / cos``. Tail plumb cut
    at ``u = -tail``; top plumb cut at ``u = run``; birdsmouth = seat cut at
    z = 0 from u = 0 to the bottom edge, heel cut at u = 0. ``upper_seat``
    adds a second birdsmouth (shed roofs) whose inner corner is at that u.
    """
    cos = 1.0 / math.sqrt(1.0 + tan * tan)
    off = depth / cos

    def zb(u: float) -> float:
        return (u - seat) * tan - drop

    pts: List[Tuple[float, float]] = [(-tail, zb(-tail))]
    if birdsmouth and zb(0.0) < 0.0:
        u_s = seat + drop / tan if tan > 0 else seat
        pts += [(0.0, zb(0.0)), (0.0, 0.0), (u_s, 0.0)]
    if upper_seat is not None:
        # high-wall birdsmouth: heel at the plate's inner face, seat level with
        # the plate's outer top corner (where the bottom edge crosses it)
        u_o = upper_seat + seat
        z_h = zb(u_o)
        pts += [(upper_seat, zb(upper_seat)), (upper_seat, z_h), (u_o, z_h)]
    pts += [(run, zb(run)), (run, zb(run) + off), (-tail, zb(-tail) + off)]
    return pts


def _vplane(
    direction: Tuple[float, float],
) -> Tuple[Tuple[float, float, float], Tuple[float, float, float]]:
    """(normal, x_dir) of a vertical sketch plane whose u runs along ``direction``
    (plan) and v up."""
    dx, dy = direction
    n = (dy, -dx, 0.0)  # u x v = d x Z
    return (n, (dx, dy, 0.0))


@part(category="Architecture/Roofs", name="Rafter", bom={"procurement": "make"})
class Rafter(ArchPart):
    """A sawn rafter: birdsmouth, plumb tail and plumb top cut, drawn in the roof frame.

    Args:
        section: rafter stock.
        pitch: roof pitch ("6:12", "30deg").
        run: plan length from the wall's outer face to the top plumb cut.
        seat: birdsmouth seat length (the wall plate width).
        tail: eave overhang (plan, from the wall's outer face).
        origin_x: plan start point x (wall outer face).
        origin_y: plan start point y.
        direction: plan run direction angle (degrees from +X).
        drop: lower the rafter (hips: keep the centre line in the roof plane).
        birdsmouth: cut the seat notch.
        role: common, jack, hip, barge.
    """

    def __init__(
        self,
        section: OneOf[list(LUMBER)] = "2x8",
        pitch: str = "6:12",
        run: Num(min=100, max=20000, unit="mm") = 2900,
        seat: Num(min=0, max=300, unit="mm") = 89,
        tail: Num(min=0, max=1500, unit="mm") = 305,
        origin_x: float = 0.0,
        origin_y: float = 0.0,
        direction: float = 90.0,
        drop: float = 0.0,
        birdsmouth: bool = True,
        role: str = "common",
        **options: Any,
    ):
        unknown = set(options) - {"tan", "upper_seat"}
        if unknown:
            raise TypeError(
                f"Rafter: unexpected keyword(s) {sorted(unknown)} (options: tan, upper_seat)"
            )
        tan, upper_seat = options.get("tan"), options.get("upper_seat")
        lum = lumber(section)
        t = float(tan) if tan is not None else pitch_ratio(pitch)
        pts = rafter_profile(
            float(run),
            t,
            lum.depth,
            float(seat),
            float(tail),
            float(drop),
            birdsmouth,
            upper_seat,
        )
        a = math.radians(float(direction))
        d = (math.cos(a), math.sin(a))
        n, xd = _vplane(d)
        self._arch_init("spf", f"{role} rafter")
        b = lum.thickness
        self.prism(
            poly(pts),
            -b / 2,
            b / 2,
            origin=(float(origin_x), float(origin_y), 0.0),
            normal=n,
            x_dir=xd,
        )
        cos = 1.0 / math.sqrt(1 + t * t)
        notch = max(
            0.0, -((0.0 - float(seat)) * t - float(drop))
        )  # vertical heel depth
        object.__setattr__(self, "section", lum.nominal)
        object.__setattr__(self, "role", role)
        object.__setattr__(self, "plumb_cut", lum.depth / cos)
        object.__setattr__(self, "notch", notch * cos)  # perpendicular to the rafter
        object.__setattr__(self, "seat", float(seat) if birdsmouth else 0.0)
        object.__setattr__(self, "start", (float(origin_x), float(origin_y)))
        object.__setattr__(self, "dir", d)
        object.__setattr__(self, "tan", t)
        object.__setattr__(self, "drop", float(drop))
        object.__setattr__(self, "run", float(run))
        length_ = (float(run) + float(tail)) / cos
        self._note(section=lum.nominal, role=role, length=round(length_, 0))
        self.paint(SPRUCE)

    def point(self, u: float, z_from_bottom: float = 0.0) -> Tuple[float, float, float]:
        """Roof-frame point at plan distance ``u`` along the rafter, on its
        bottom edge (+ ``z_from_bottom``)."""
        x0, y0 = self.start
        dx, dy = self.dir
        zb = (
            (u - (self.seat or 0.0)) * self.tan - self.drop
            if self.seat
            else (u - 89.0) * self.tan - self.drop
        )
        return (x0 + dx * u, y0 + dy * u, zb + z_from_bottom)


@part(category="Architecture/Roofs", name="Roof sheathing", bom={"procurement": "buy"})
class RoofSheathing(ArchPart):
    """OSB sheathing on one slope: a sloped strip on the rafter tops."""

    def __init__(
        self,
        length_x: float = 8000.0,
        x0: float = 0.0,
        u0: float = -305.0,
        u1: float = 3000.0,
        y0: float = 0.0,
        direction: float = 90.0,
        tan: float = 0.5,
        z_top0: float = 0.0,
        thickness: float = 11.9,
    ):
        a = math.radians(direction)
        d = (math.cos(a), math.sin(a))
        cos = 1.0 / math.sqrt(1 + tan * tan)
        off = thickness / cos
        # profile in the vertical plane along the slope: u, z (z_top0 = rafter top at u = 0)
        pts = [
            (u0, z_top0 + u0 * tan),
            (u1, z_top0 + u1 * tan),
            (u1, z_top0 + u1 * tan + off),
            (u0, z_top0 + u0 * tan + off),
        ]
        n, xd = _vplane(d)
        # extruded along the ridge (the plane normal is +X or -X), covering x0 .. x0 + length_x
        self._arch_init("osb", "roof sheathing")
        L = float(length_x)
        z0, z1 = (x0, x0 + L) if n[0] > 0 else (-(x0 + L), -x0)
        self.prism(poly(pts), z0, z1, origin=(0.0, y0, 0.0), normal=n, x_dir=xd)
        self._note(area_m2=round((u1 - u0) / cos * length_x / 1e6, 3))
        self.paint(OSB)


def _unit(v):
    a = np.asarray(v, dtype=float)
    return tuple(float(x) for x in a / np.linalg.norm(a))


@part(
    category="Architecture/Roofs", name="Gable-end infill", bom={"procurement": "buy"}
)
class GableInfill(ArchPart):
    """Sheathed gable-end triangle above an end wall (OSB + siding layers, in
    the wall's plane). Estimated: gable-end studs not framed."""

    def __init__(
        self,
        span: float = 6000.0,
        rise: float = 1500.0,
        x: float = 0.0,
        y0: float = 0.0,
        t_osb: float = 11.1,
        t_siding: float = 19.0,
        outward: float = -1.0,
    ):
        self._arch_init("osb", "gable infill")
        tri = poly([(y0, 0.0), (y0 + span, 0.0), (y0 + span / 2, rise)])
        # the triangle in the YZ plane (normal +X: sketch u = Y, v = Z); x is the
        # wall's framing face, ``outward`` -1 for the X = 0 end, +1 for the far end
        x_in = x
        x_s0, x_s1 = (x_in - t_osb, x_in) if outward < 0 else (x_in, x_in + t_osb)
        self.prism(tri, x_s0, x_s1, normal=(1, 0, 0), x_dir=(0, 1, 0))
        x_c0, x_c1 = (x_s0 - t_siding, x_s0) if outward < 0 else (x_s1, x_s1 + t_siding)
        self.prism(tri, x_c0, x_c1, normal=(1, 0, 0), x_dir=(0, 1, 0))
        self._note(area_m2=round(span * rise / 2 / 1e6, 3))
        self.paint(SIDING)


COVERINGS = list(MIN_ROOF_PITCH)


@assembly(
    category="Architecture/Roofs",
    name="Roof",
    standard="IRC R802",
    configurations={
        "Gable 6:12, 26' x 20', 2x8 @ 24\"": preset(
            kind="gable", length="26'", span="20'", pitch="6:12"
        ),
        "Gable 12:12 loft roof": preset(
            kind="gable",
            length=8000,
            span=6000,
            pitch="12:12",
            rafter="2x10",
            spacing='16" o.c.',
        ),
        "Hip 5:12, 12 x 8 m": preset(
            kind="hip", length=12000, span=8000, pitch="5:12", rafter="2x8"
        ),
        "Shed 3:12, 4 m": preset(
            kind="shed",
            length=6000,
            span=4000,
            pitch="3:12",
            rafter="2x8",
            covering="metal panels",
        ),
    },
)
class Roof(Assembly):
    """A framed roof over a rectangular building.

    Args:
        kind: gable, hip or shed.
        length: building length along the ridge (wall framing, out to out).
        span: building span (wall framing faces, out to out).
        pitch: rise:run ("6:12") or degrees ("30deg").
        rafter: rafter stock.
        spacing: rafter spacing on centre.
        eave: eave overhang (plan, from the wall framing face).
        rake: rake overhang at the gable ends (gable / shed).
        seat: birdsmouth seat length (the wall's stud depth).
        covering: roof covering (sets the minimum pitch check).
        sheathing: add OSB sheathing on the slopes.
        gable_infill: sheathe the gable-end triangles.
        clad: depth of the end walls' framing face from their outer face
            (siding + sheathing), where the gable infill sits.
    """

    def __init__(
        self,
        kind: Literal["gable", "hip", "shed"] = "gable",
        length: Num(min=1000, max=40000, unit="mm") = 7925,
        span: Num(min=1000, max=20000, unit="mm") = 6096,
        pitch: str = "6:12",
        rafter: OneOf[["2x6", "2x8", "2x10", "2x12"]] = "2x8",
        spacing: OneOf[list(STUD_SPACINGS)] = '24" o.c.',
        eave: Num(min=0, max=1500, unit="mm") = 305,
        rake: Num(min=0, max=1200, unit="mm") = 305,
        seat: Num(min=38, max=300, unit="mm") = 89,
        covering: OneOf[COVERINGS] = "asphalt shingles",
        sheathing: bool = True,
        gable_infill: bool = True,
        clad: Num(min=0, max=300, unit="mm") = 30.1,
    ):
        from .units import length as mm

        Lx, S = mm(length, "length"), mm(span, "span")
        t = pitch_ratio(pitch)
        sp = (
            STUD_SPACINGS.get(spacing)
            if isinstance(spacing, str) and spacing in STUD_SPACINGS
            else mm(spacing, "spacing")
        )
        e, rk, s = mm(eave, "eave"), mm(rake, "rake"), mm(seat, "seat")
        lum = lumber(rafter)
        b, d = lum.thickness, lum.depth
        cos = 1.0 / math.sqrt(1 + t * t)
        off = d / cos
        if kind not in ("gable", "hip", "shed"):
            raise RoofGeometryError(f"Roof: kind {kind!r} not gable / hip / shed")
        if kind == "hip" and Lx < S - 1e-6:
            raise RoofGeometryError(
                f"hip roof: length {Lx:g} < span {S:g}; swap them (the ridge runs along X)"
            )
        # ridge board: the shallowest 2x at least as deep as the plumb cut (IRC R802.3)
        rid = next(
            (
                n
                for n in ("2x6", "2x8", "2x10", "2x12")
                if lumber(n).depth >= off - 1e-6 and lumber(n).depth >= d
            ),
            "2x12",
        )
        rlum = lumber(rid)
        P = Placer(self)
        rafters: List[Rafter] = []
        extras: List[Any] = []
        object.__setattr__(self, "kind", kind)
        object.__setattr__(self, "tan", t)
        object.__setattr__(self, "covering", covering)
        object.__setattr__(self, "rafter_section", lum.nominal)
        object.__setattr__(self, "ridge_section", rid if kind != "shed" else None)
        object.__setattr__(self, "seat", s)
        object.__setattr__(self, "back_raise", 0.0)
        half = S / 2.0
        z_top_ridge = (
            half - b / 2 - s
        ) * t + off  # common rafter top at the ridge face
        if kind in ("gable", "hip"):
            # ridge board: centred on y = S/2, top flush with the rafter tops at its faces
            if kind == "gable":
                rx0, rx1 = -rk, Lx + rk
            else:
                rx0, rx1 = half, Lx - half
            ridge = _RidgeBoard(rlum.nominal, rx0, rx1, half, z_top_ridge)
            P.ground(ridge)
            object.__setattr__(self, "ridge", ridge)
            run_c = half - b / 2  # plan run of a common to the ridge face
            if kind == "gable":
                xs = stud_positions(Lx, sp, b)
                for x in xs:
                    xc = x + b / 2
                    for side in (0, 1):
                        if side == 0:
                            r = Rafter(
                                lum.nominal,
                                run=run_c,
                                seat=s,
                                tail=e,
                                origin_x=xc,
                                origin_y=0.0,
                                direction=90.0,
                                tan=t,
                            )
                            contact = (xc, half - b / 2, z_top_ridge - off / 2)
                            normal = (0, -1, 0)
                        else:
                            r = Rafter(
                                lum.nominal,
                                run=run_c,
                                seat=s,
                                tail=e,
                                origin_x=xc,
                                origin_y=S,
                                direction=-90.0,
                                tan=t,
                            )
                            contact = (xc, half + b / 2, z_top_ridge - off / 2)
                            normal = (0, 1, 0)
                        P.rest(
                            r, (0.0, 0.0, 0.0), ridge, contact, "rafter", normal=normal
                        )
                        rafters.append(r)
                # barge rafters at the rake (no birdsmouth: outside the walls)
                if rk > b:
                    for xc in (-rk + b / 2, Lx + rk - b / 2):
                        for side, (y0, dr, nrm, yc) in enumerate(
                            (
                                (0.0, 90.0, (0, -1, 0), half - b / 2),
                                (S, -90.0, (0, 1, 0), half + b / 2),
                            )
                        ):
                            r = Rafter(
                                lum.nominal,
                                run=run_c,
                                seat=s,
                                tail=e,
                                origin_x=xc,
                                origin_y=y0,
                                direction=dr,
                                tan=t,
                                birdsmouth=False,
                                role="barge",
                            )
                            P.rest(
                                r,
                                (0.0, 0.0, 0.0),
                                ridge,
                                (xc, yc, z_top_ridge - off / 2),
                                "barge",
                                normal=nrm,
                            )
                            rafters.append(r)
            else:
                rafters += self._hip(
                    P, ridge, lum, rlum, Lx, S, t, s, e, sp, z_top_ridge
                )
            rise = z_top_ridge
        else:  # shed: low at y = 0, high at y = S
            run = S + e
            upper = S - s
            r0 = None
            for x in stud_positions(Lx, sp, b):
                xc = x + b / 2
                r = Rafter(
                    lum.nominal,
                    run=run,
                    seat=s,
                    tail=e,
                    origin_x=xc,
                    origin_y=0.0,
                    direction=90.0,
                    tan=t,
                    upper_seat=upper,
                )
                if r0 is None:
                    P.ground(r)
                    r0 = r
                else:
                    # shed rafters are tied by the sheathing and blocking; each is
                    # held from the first by a line at mid-span (a purlin point)
                    P.rest(
                        r,
                        (0.0, 0.0, 0.0),
                        r0,
                        (r0.start[0], S / 2, (S / 2 - s) * t),
                        "purlin",
                    )
                rafters.append(r)
            object.__setattr__(self, "ridge", r0)
            object.__setattr__(self, "back_raise", (S - s) * t)
            rise = (S - s) * t + off
        # fascia along the eave tails (2x on edge, as deep as the tail plumb cut)
        fascia_stock = next(
            (
                n
                for n in ("2x6", "2x8", "2x10", "2x12")
                if lumber(n).depth >= off - 1e-6
            ),
            "2x12",
        )
        z_tail = (-e - s) * t
        x0f, x1f = (-rk, Lx + rk) if kind != "hip" else (-e, Lx + e)
        holder = self.__dict__["ridge"]
        fascias = []
        sides = [0] if kind == "shed" else [0, 1]
        for side in sides:
            yf0 = -e - b if side == 0 else S + e
            fa = FramingMember(fascia_stock, x1f - x0f, "edge", "fascia")
            P.rest(
                fa,
                (x0f, yf0, z_tail),
                holder,
                (x0f + 1.0, yf0 + b / 2, z_tail),
                "fascia",
            )
            fascias.append(fa)
        if kind == "hip":
            for xf0 in (-e - b, Lx + e):
                fe = _Board(
                    xf0,
                    -e - b,
                    z_tail,
                    b,
                    S + 2 * e + 2 * b,
                    lumber(fascia_stock).depth,
                )
                P.rest(
                    fe, (0.0, 0.0, 0.0), holder, (xf0 + b / 2, 0.0, z_tail), "fascia"
                )
                fascias.append(fe)
        # sheathing on the rafter tops
        if sheathing:
            z_top0 = -s * t + off  # rafter top at u = 0 (wall face)
            if kind == "gable":
                for y0, dr, u1 in ((0.0, 90.0, half), (S, -90.0, half)):
                    sh = RoofSheathing(Lx + 2 * rk, -rk, -e - b, u1, y0, dr, t, z_top0)
                    P.rest(
                        sh,
                        (0.0, 0.0, 0.0),
                        holder,
                        (0.0, y0, z_top0),
                        "sheathing",
                        normal=(0, 0, 1),
                    )
                    extras.append(sh)
            elif kind == "shed":
                sh = RoofSheathing(
                    Lx + 2 * rk, -rk, -e - b, S + e + b, 0.0, 90.0, t, z_top0
                )
                P.rest(
                    sh,
                    (0.0, 0.0, 0.0),
                    holder,
                    (0.0, 0.0, z_top0),
                    "sheathing",
                    normal=(0, 0, 1),
                )
                extras.append(sh)
        if kind == "gable" and gable_infill:
            gr = (half - s) * t  # triangle rise at the framing face line
            cl = mm(clad, "clad")
            for x, out in ((cl, -1.0), (Lx - cl, 1.0)):
                gi = GableInfill(S, gr, x, 0.0, outward=out)
                P.rest(
                    gi,
                    (0.0, 0.0, 0.0),
                    holder,
                    (x, half, 0.0),
                    "gable",
                    normal=(0, 0, -1),
                )
                extras.append(gi)
        # bearings
        front = holder.add_anchor(
            make_anchor(
                "front",
                _local(P, holder, (0.0, 0.0, 0.0)),
                z_axis=(0, 0, -1),
                x_axis=(1, 0, 0),
            )
        )
        holder.add_interface(PlateBearing(seat=round(s, 3)), front)
        zb = self.back_raise
        back = holder.add_anchor(
            make_anchor(
                "back",
                _local(P, holder, (Lx, S, zb)),
                z_axis=(0, 0, -1),
                x_axis=(-1, 0, 0),
            )
        )
        holder.add_interface(PlateBearing(seat=round(s, 3)), back)
        self.expose(holder.interface("front"), "front")
        self.expose(holder.interface("back"), "back")
        object.__setattr__(self, "rafters", rafters)
        object.__setattr__(self, "fascias", fascias)
        object.__setattr__(self, "extras", extras)
        object.__setattr__(self, "rise", rise)
        object.__setattr__(self, "span", S)
        object.__setattr__(self, "length", Lx)
        object.__setattr__(self, "plumb_cut", off)

    def _hip(
        self,
        P: Placer,
        ridge: Any,
        lum: Any,
        rlum: Any,
        Lx: float,
        S: float,
        t: float,
        s: float,
        e: float,
        sp: float,
        z_top_ridge: float,
    ) -> List[Rafter]:
        b, d = lum.thickness, lum.depth
        half = S / 2.0
        out: List[Rafter] = []
        cos = 1.0 / math.sqrt(1 + t * t)
        off = d / cos
        # hips: one size deeper, plan run along the 45° diagonal, slope t / sqrt2
        hl = lumber(NEXT_SIZE[lum.nominal])
        th = t / math.sqrt(2.0)
        cos_h = 1.0 / math.sqrt(1 + th * th)
        drop = hl.depth / cos_h - off  # keep the hip top on the roof planes' line
        hips: Dict[str, Rafter] = {}
        corners = {
            "front_left": ((0.0, 0.0), 45.0),
            "front_right": ((Lx, 0.0), 135.0),
            "back_right": ((Lx, S), -135.0),
            "back_left": ((0.0, S), -45.0),
        }
        hip_run = half * math.sqrt(2.0) - 0.5 * b * math.sqrt(
            2.0
        )  # to the ridge end face
        for name, ((cx, cy), ang) in corners.items():
            h = Rafter(
                hl.nominal,
                run=hip_run,
                seat=s * math.sqrt(2.0),
                tail=e * math.sqrt(2.0),
                origin_x=cx,
                origin_y=cy,
                direction=ang,
                drop=drop,
                role="hip",
                tan=th,
            )
            end_x = half if cx == 0.0 else Lx - half
            nrm = (-1, 0, 0) if cx == 0.0 else (1, 0, 0)
            P.rest(
                h,
                (0.0, 0.0, 0.0),
                ridge,
                (end_x, half, z_top_ridge - off / 2),
                "hip",
                normal=nrm,
            )
            hips[name] = h
            out.append(h)
        # commons along the ridge, both long slopes
        for x in stud_positions(Lx, sp, b):
            xc = x + b / 2
            for side in (0, 1):
                y0, dr, nrm, yc = (
                    (0.0, 90.0, (0, -1, 0), half - b / 2)
                    if side == 0
                    else (S, -90.0, (0, 1, 0), half + b / 2)
                )
                if half - 1e-6 <= xc <= Lx - half + 1e-6:
                    r = Rafter(
                        lum.nominal,
                        run=half - b / 2,
                        seat=s,
                        tail=e,
                        origin_x=xc,
                        origin_y=y0,
                        direction=dr,
                        tan=t,
                    )
                    P.rest(
                        r,
                        (0.0, 0.0, 0.0),
                        ridge,
                        (xc, yc, z_top_ridge - off / 2),
                        "common",
                        normal=nrm,
                    )
                    out.append(r)
                else:
                    # jack: runs until it meets the hip (plan distance from the eave line)
                    dist = xc if xc < half else Lx - xc
                    run_j = dist - b * math.sqrt(2.0) / 2.0
                    if run_j <= s + 50:
                        continue
                    r = Rafter(
                        lum.nominal,
                        run=run_j,
                        seat=s,
                        tail=e,
                        origin_x=xc,
                        origin_y=y0,
                        direction=dr,
                        tan=t,
                        role="jack",
                    )
                    hip = hips[
                        ("front" if side == 0 else "back")
                        + ("_left" if xc < half else "_right")
                    ]
                    yj = run_j if side == 0 else S - run_j
                    zc = (run_j - s) * t + off / 2
                    P.rest(
                        r,
                        (0.0, 0.0, 0.0),
                        hip,
                        (xc, yj, zc),
                        "jack",
                        normal=(0, -1, 0) if side == 0 else (0, 1, 0),
                    )
                    out.append(r)
        # end slopes: king common at the ridge end + jacks, running along X
        for xe, dr in ((0.0, 0.0), (Lx, 180.0)):
            # king common on the ridge line, to the ridge end face
            r = Rafter(
                lum.nominal,
                run=half,
                seat=s,
                tail=e,
                origin_x=xe,
                origin_y=half,
                direction=dr,
                tan=t,
                role="king common",
            )
            ex = half if xe == 0 else Lx - half
            P.rest(
                r,
                (0.0, 0.0, 0.0),
                ridge,
                (ex, half, z_top_ridge - off / 2),
                "king",
                normal=(-1, 0, 0) if xe == 0 else (1, 0, 0),
            )
            out.append(r)
            for y in stud_positions(S, sp, b):
                yc = y + b / 2
                dist = min(yc, S - yc)
                if abs(yc - half) < 1.5 * b:
                    continue
                run_j = dist - b * math.sqrt(2.0) / 2.0
                if run_j <= s + 50:
                    continue
                r = Rafter(
                    lum.nominal,
                    run=run_j,
                    seat=s,
                    tail=e,
                    origin_x=xe,
                    origin_y=yc,
                    direction=dr,
                    tan=t,
                    role="jack",
                )
                hip = hips[
                    ("front" if yc < half else "back")
                    + ("_left" if xe == 0 else "_right")
                ]
                xj = run_j if xe == 0 else Lx - run_j
                zc = (run_j - s) * t + off / 2
                P.rest(
                    r,
                    (0.0, 0.0, 0.0),
                    hip,
                    (xj, yc, zc),
                    "jack",
                    normal=(-1, 0, 0) if xe == 0 else (1, 0, 0),
                )
                out.append(r)
        return out

    def __checks__(self):
        from cadbuildr.foundation import issue

        out = []
        need = MIN_ROOF_PITCH.get(self.covering)
        if need is not None and self.tan < need - 1e-9:
            out.append(
                issue(
                    "error",
                    "architecture.roof_pitch",
                    f"pitch {self.tan * 12:.2f}:12 below the {need * 12:g}:12 minimum for {self.covering} (IRC R905)",
                    fix="steepen the roof or choose another covering",
                )
            )
        if self.ridge_section:
            rd = lumber(self.ridge_section).depth
            if rd < self.plumb_cut - 1e-6:
                out.append(
                    issue(
                        "error",
                        "architecture.ridge_depth",
                        f"ridge {self.ridge_section} ({rd:.0f} mm) shallower than the rafter plumb cut "
                        f"{self.plumb_cut:.0f} mm (IRC R802.3)",
                        fix="use a deeper ridge board",
                    )
                )
        if self.seat < 38.0 - 1e-6:
            out.append(
                issue(
                    "error",
                    "architecture.rafter_bearing",
                    f"rafter seat {self.seat:.0f} mm < 38 mm (IRC R802.6)",
                )
            )
        commons = [r for r in self.rafters if r.role == "common"]
        if commons:
            r = commons[0]
            d = lumber(r.section).depth
            if r.notch > d / 4 + 1e-6:
                out.append(
                    issue(
                        "warning",
                        "architecture.birdsmouth_depth",
                        f"birdsmouth notch {r.notch:.0f} mm > 1/4 of the {r.section} depth ({d / 4:.0f} mm, "
                        "NDS §4.4.3.2)",
                        fix="shorten the seat or use deeper rafters",
                    )
                )
        return out

    def counts(self) -> Dict[str, int]:
        c: Dict[str, int] = {}
        for r in self.rafters:
            c[r.role] = c.get(r.role, 0) + 1
        return c


def _local(P: Placer, part_: Any, world: Tuple[float, float, float]) -> List[float]:
    o = P.where(part_)
    return [float(world[i] - o[i]) for i in range(3)]


class _Board(ArchPart):
    """A fascia board running along Y (hip-roof ends): box from (x0, y0, z0)."""

    def __init__(
        self,
        x0: float = 0.0,
        y0: float = 0.0,
        z0: float = 0.0,
        dx: float = 38.0,
        dy: float = 1000.0,
        dz: float = 140.0,
    ):
        self._arch_init("spf", "fascia")
        self.box_prism((x0, y0, z0), (x0 + dx, y0 + dy, z0 + dz))
        object.__setattr__(self, "role", "fascia")
        self.paint(SPRUCE)


class _RidgeBoard(ArchPart):
    """Ridge board on edge, centred on y, top at z_top, from x0 to x1."""

    def __init__(
        self,
        section: str = "2x10",
        x0: float = 0.0,
        x1: float = 1000.0,
        y: float = 0.0,
        z_top: float = 1000.0,
    ):
        lum = lumber(section)
        self._arch_init("spf", "ridge board")
        self.box_prism(
            (x0, y - lum.thickness / 2, z_top - lum.depth),
            (x1, y + lum.thickness / 2, z_top),
        )
        object.__setattr__(self, "section", lum.nominal)
        object.__setattr__(self, "role", "ridge")
        self._note(section=lum.nominal, length=round(x1 - x0, 0))
        self.paint(SPRUCE)

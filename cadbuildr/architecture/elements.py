"""Building elements: ``Wall`` (with ``Opening``s), ``Window``, ``Door``,
``Slab``, ``GableRoof``, ``SkillionRoof`` (stairs, rails and guards are in
``stairs.py``, code profiles in ``codes.py``).

Frames (all mm, Z up):

* ``Wall``: X along the wall from its start, Y across the thickness
  (centreline at y = 0, +Y = the inside when walls run counter-clockwise),
  z = 0 its base. ``base`` (``PlaneFace``, -Z) at the start of the
  centreline, ``top`` (``PlaneFace``, +Z) above it; ``opening_<i>``
  (``PlaneFace``, +Z = -Y, the outside) in the outer face at the bottom
  centre of each opening.
* ``Slab``: centred in XY, z = 0 its underside.
* Roofs: in the building frame (centred on the footprint), z = 0 the top of
  the walls; ``bearing`` (``PlaneFace``, -Z) at the south wall's start.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from cadbuildr.foundation import (
    Extrusion,
    Line,
    Part,
    Point,
    Polygon,
    Rectangle,
    Sketch,
    make_anchor,
)
from cadbuildr.foundation.interfaces import PlaneFace
from cadbuildr.foundation.library import Num, OneOf, part

from . import standards as std


class ArchitectureError(ValueError):
    """A building element that cannot be built as asked (opening outside
    its wall, stair that does not fit, roof pitch out of range...)."""


# --------------------------------------------------------------------------- #
# geometry helpers (sketches on anchor planes; no transforms)
# --------------------------------------------------------------------------- #


def box(part: Part, lo: Sequence[float], hi: Sequence[float], cut: bool = False):
    s = Sketch(part.xy())
    cx, cy = (lo[0] + hi[0]) / 2.0, (lo[1] + hi[1]) / 2.0
    rect = Rectangle.from_center_and_sides(
        Point(s, cx, cy), hi[0] - lo[0], hi[1] - lo[1]
    )
    part.add_operation(Extrusion(rect, float(hi[2]), float(lo[2]), cut=cut))


def polygon(sk: Sketch, pts: Sequence[Tuple[float, float]]) -> Polygon:
    """Closed polygon of ``Line``s between sketch points."""
    p = [Point(sk, float(u), float(v)) for u, v in pts]
    return Polygon([Line(p[i], p[(i + 1) % len(p)]) for i in range(len(p))])


# Vertical profiles are drawn on the part's own origin planes (``yz`` / ``xz``):
# a sketch on a free ``make_anchor`` plane that is not registered on the part
# renders on the XY plane in the Prototype viewer.


def prism_x(
    part: Part,
    pts: Sequence[Tuple[float, float]],
    x0: float,
    x1: float,
    cut: bool = False,
):
    """Extrude a (y, z) polygon from x = x0 to x = x1 (``yz`` plane, normal +X)."""
    sk = Sketch(part.yz())
    part.add_operation(Extrusion(polygon(sk, pts), float(x1), float(x0), cut=cut))


def prism_y(
    part: Part,
    pts: Sequence[Tuple[float, float]],
    y0: float,
    y1: float,
    cut: bool = False,
):
    """Extrude an (x, z) polygon from y = y0 to y = y1 (``xz`` plane, normal -Y)."""
    sk = Sketch(part.xz())
    part.add_operation(Extrusion(polygon(sk, pts), -float(y0), -float(y1), cut=cut))


def face(part: Part, name: str, pos, z_axis=(0.0, 0.0, 1.0), x_axis=(1.0, 0.0, 0.0)):
    a = part.add_anchor(
        make_anchor(
            name, [float(v) for v in pos], z_axis=list(z_axis), x_axis=list(x_axis)
        )
    )
    return part.add_interface(PlaneFace(name=name), a)


# --------------------------------------------------------------------------- #
# Openings, windows, doors
# --------------------------------------------------------------------------- #


@dataclass
class Opening:
    """A door or window hole in a wall.

    Args:
        offset: distance from the wall start to the opening's centre.
        width, height: the wall hole. A door left at ``None`` is sized from
            the code: a ``Building`` picks the leaf its ``code=`` / ``use=``
            needs (``codes.door_size``) and grows the hole by the frame and
            gaps (``door_opening``); a bare ``Wall`` uses the default leaf.
        sill: height of the opening's bottom above the wall base (0 for doors).
        kind: ``"door"`` or ``"window"``.
        wall: facade the opening belongs to (``south``/``east``/``north``/
            ``west``), used by ``Building``.
        storeys: storey indices the opening repeats on (None = every storey).
    """

    offset: float
    width: Optional[float] = std.WINDOW_WIDTH
    height: Optional[float] = std.WINDOW_HEIGHT
    sill: float = std.WINDOW_SILL
    kind: str = "window"
    wall: str = "south"
    storeys: Optional[Tuple[int, ...]] = None

    def __post_init__(self) -> None:
        if self.kind not in ("door", "window"):
            raise ArchitectureError(
                f"opening kind must be 'door' or 'window', got {self.kind!r}"
            )

    @classmethod
    def door(
        cls,
        offset: float,
        wall: str = "south",
        storeys=(0,),
        width=None,
        height=None,
    ):
        return cls(offset, width, height, 0.0, "door", wall, storeys)

    def sized(self, width: float, height: float) -> "Opening":
        """This opening with its hole set (doors left at ``None``)."""
        return Opening(
            self.offset,
            self.width if self.width is not None else float(width),
            self.height if self.height is not None else float(height),
            self.sill,
            self.kind,
            self.wall,
            self.storeys,
        )

    @classmethod
    def window(
        cls,
        offset: float,
        wall: str = "south",
        storeys=None,
        width=std.WINDOW_WIDTH,
        height=std.WINDOW_HEIGHT,
        sill=std.WINDOW_SILL,
    ):
        return cls(offset, width, height, sill, "window", wall, storeys)


def door_opening(leaf_width: float, leaf_height: float) -> Tuple[float, float]:
    """Wall hole for a leaf: the leaf + ``DOOR_GAP`` and a ``FRAME_WIDTH``
    jamb each side; the leaf + undercut + gap + head frame high."""
    return (
        float(leaf_width) + 2 * (std.FRAME_WIDTH + std.DOOR_GAP),
        float(leaf_height) + std.DOOR_UNDERCUT + std.DOOR_GAP + std.FRAME_WIDTH,
    )


def door_leaf(width: float, height: float) -> Tuple[float, float]:
    """Leaf in a door hole (inverse of ``door_opening``)."""
    return (
        float(width) - 2 * (std.FRAME_WIDTH + std.DOOR_GAP),
        float(height) - std.DOOR_UNDERCUT - std.DOOR_GAP - std.FRAME_WIDTH,
    )


@part(
    category="Architecture",
    name="Window",
    standard="Fixed / casement window, double glazed",
)
class Window(Part):
    """Frame + glazing filling a window opening. Frame: centred on the
    opening's bottom edge in its outer face, X along the wall, +Y up,
    -Z into the wall; ``seat`` (``PlaneFace``) binds to a wall's opening.

    Args:
        width: clear opening width.
        height: clear opening height.
        depth: frame depth.
    """

    def __init__(
        self,
        width: Num(min=300, max=4000, step=10) = std.WINDOW_WIDTH,
        height: Num(min=300, max=3000, step=10) = std.WINDOW_HEIGHT,
        depth: Num(min=40, max=200, step=5) = std.FRAME_DEPTH,
    ):
        w, h, d, f = float(width), float(height), float(depth), std.FRAME_WIDTH
        # frame sits 50 mm in from the outer face (a reveal)
        z0, z1 = -50.0 - d, -50.0
        box(self, (-w / 2, 0.0, z0), (w / 2, h, z1))
        box(self, (-w / 2 + f, f, z0 - 1), (w / 2 - f, h - f, z1 + 1), cut=True)
        self.paint(std.FRAME)
        self.width, self.height = w, h
        face(
            self,
            "seat",
            (0.0, 0.0, 0.0),
            z_axis=(0.0, 0.0, -1.0),
            x_axis=(1.0, 0.0, 0.0),
        )


@part(category="Architecture", name="Glazing", standard="Insulated glazing unit")
class Glazing(Part):
    """The glass pane of a window, same frame as ``Window``.

    Args:
        width: clear opening width.
        height: clear opening height.
    """

    def __init__(
        self,
        width: Num(min=300, max=4000, step=10) = std.WINDOW_WIDTH,
        height: Num(min=300, max=3000, step=10) = std.WINDOW_HEIGHT,
    ):
        w, h, f = float(width), float(height), std.FRAME_WIDTH
        zc = -50.0 - std.FRAME_DEPTH / 2.0
        box(
            self,
            (-w / 2 + f, f, zc - std.GLASS / 2),
            (w / 2 - f, h - f, zc + std.GLASS / 2),
        )
        self.paint(std.GLAZING)
        face(
            self,
            "seat",
            (0.0, 0.0, 0.0),
            z_axis=(0.0, 0.0, -1.0),
            x_axis=(1.0, 0.0, 0.0),
        )


@part(category="Architecture", name="Door", standard="Hinged door leaf in a frame")
class Door(Part):
    """A closed door leaf + frame in a door opening (same frame as ``Window``).

    ``width`` / ``height`` are the wall hole. The frame (``FRAME_WIDTH``)
    and the leaf gaps sit inside it: ``leaf_width`` = hole - 2 x (frame +
    gap); ``clear_width`` = leaf - ``codes.CLEAR_LOSS`` is what the codes
    measure (IBC 1010.1.1 32 in [S5], ADM 800..1000 [S4], M4(2) 850 [S3]).
    The defaults hold the US 36 x 80 in exterior leaf [S14] (863 mm clear).

    Args:
        width: wall-hole width.
        height: wall-hole height.
    """

    def __init__(
        self,
        width: Num(min=600, max=2000, step=10) = std.DOOR_WIDTH,
        height: Num(min=1800, max=3000, step=10) = std.DOOR_HEIGHT,
    ):
        from .codes import CLEAR_LOSS

        w, h, f, g = float(width), float(height), std.FRAME_WIDTH, std.DOOR_GAP
        self.leaf_width, self.leaf_height = door_leaf(w, h)
        if self.leaf_width <= CLEAR_LOSS or self.leaf_height <= 0:
            raise ArchitectureError(f"a {w:g} x {h:g} hole leaves no door leaf")
        self.clear_width = self.leaf_width - CLEAR_LOSS
        self.width, self.height = w, h
        z0, z1 = -50.0 - std.FRAME_DEPTH, -50.0
        box(self, (-w / 2, 0.0, z0), (w / 2, h, z1))
        box(self, (-w / 2 + f, 0.0 - 1, z0 - 1), (w / 2 - f, h - f, z1 + 1), cut=True)
        zl = (z0 + z1) / 2.0
        box(
            self,
            (-w / 2 + f + g, std.DOOR_UNDERCUT, zl - std.DOOR_LEAF / 2),
            (w / 2 - f - g, h - f - g, zl + std.DOOR_LEAF / 2),
        )
        self.paint(std.TIMBER)
        face(
            self,
            "seat",
            (0.0, 0.0, 0.0),
            z_axis=(0.0, 0.0, -1.0),
            x_axis=(1.0, 0.0, 0.0),
        )


# --------------------------------------------------------------------------- #
# Wall
# --------------------------------------------------------------------------- #


class Wall(Part):
    """A straight wall with door / window openings cut through it.

    Args:
        length: wall length along X.
        height: wall height.
        thickness: wall thickness (centred on the start-to-end line).
        openings: ``Opening``s (``offset`` from the start).
        color: viewer colour.
    """

    def __init__(
        self,
        length: float,
        height: float = std.STOREY_HEIGHT,
        thickness: float = std.EXTERIOR_WALL,
        openings: Sequence[Opening] = (),
        color: str = std.PLASTER,
    ):
        L, H, t = float(length), float(height), float(thickness)
        if L <= 0 or H <= 0 or t <= 0:
            raise ArchitectureError(
                f"wall needs positive length / height / thickness, got {L}, {H}, {t}"
            )
        self.length, self.height, self.thickness = L, H, t
        self.openings: List[Opening] = [
            o.sized(std.DOOR_WIDTH, std.DOOR_HEIGHT) for o in openings
        ]
        box(self, (0.0, -t / 2, 0.0), (L, t / 2, H))
        spans: List[Tuple[float, float]] = []
        for i, o in enumerate(self.openings, start=1):
            a, b = o.offset - o.width / 2.0, o.offset + o.width / 2.0
            if a < 0 or b > L or o.sill < 0 or o.sill + o.height > H:
                raise ArchitectureError(
                    f"{o.kind} {i} ({o.width:g} x {o.height:g} at offset {o.offset:g}, sill {o.sill:g}) "
                    f"does not fit in a {L:g} x {H:g} wall"
                )
            for c, d in spans:
                if a < d and b > c:
                    raise ArchitectureError(
                        f"{o.kind} {i} overlaps another opening in the wall"
                    )
            spans.append((a, b))
            box(
                self,
                (a, -t / 2 - 1, o.sill),
                (b, t / 2 + 1, o.sill + o.height),
                cut=True,
            )
            # outer face (-Y), +Z out of the wall, +Y (anchor) up
            face(
                self,
                f"opening_{i}",
                (o.offset, -t / 2, o.sill),
                z_axis=(0.0, -1.0, 0.0),
                x_axis=(1.0, 0.0, 0.0),
            )
        self.paint(color)
        face(
            self,
            "base",
            (0.0, 0.0, 0.0),
            z_axis=(0.0, 0.0, -1.0),
            x_axis=(1.0, 0.0, 0.0),
        )
        face(self, "top", (0.0, 0.0, H))


# --------------------------------------------------------------------------- #
# Slab
# --------------------------------------------------------------------------- #


class Slab(Part):
    """A floor slab ``width`` x ``depth`` x ``thickness`` with rectangular
    voids (stair wells).

    Args:
        width: along X.
        depth: along Y.
        thickness: along Z (z = 0 underside).
        voids: ``(x0, y0, x1, y1)`` rectangles cut through.
    """

    def __init__(
        self,
        width: float,
        depth: float,
        thickness: float = std.FLOOR_SLAB,
        voids: Sequence[Tuple[float, float, float, float]] = (),
        color: str = std.CONCRETE,
    ):
        W, D, t = float(width), float(depth), float(thickness)
        self.width, self.depth, self.thickness = W, D, t
        box(self, (-W / 2, -D / 2, 0.0), (W / 2, D / 2, t))
        for x0, y0, x1, y1 in voids:
            box(self, (x0, y0, -1.0), (x1, y1, t + 1.0), cut=True)
        self.voids = list(voids)
        self.paint(color)
        face(self, "bottom", (0.0, 0.0, 0.0), z_axis=(0.0, 0.0, -1.0))
        face(self, "top", (0.0, 0.0, t))


# --------------------------------------------------------------------------- #
# Roofs
# --------------------------------------------------------------------------- #


def _check_pitch(pitch: float, lo: float, hi: float, what: str) -> float:
    if not lo <= float(pitch) <= hi:
        raise ArchitectureError(f"{what} pitch {pitch} deg outside {lo}..{hi} deg")
    return math.radians(float(pitch))


class GableRoof(Part):
    """Two pitched planes meeting at a ridge along X (the gable-end walls are
    ``GableInfill``). The rafter underside passes ``heel`` above the wall
    plate at the outer face of the eaves walls.

    Frame: z = 0 the wall plate (top of the eaves walls).

    Args:
        width: footprint along X (ridge direction).
        depth: footprint along Y (the span).
        wall: wall thickness (the roof bears on the outer wall faces).
        pitch: roof pitch, degrees.
        overhang: eaves overhang past the walls.
        thickness: roof build-up, square to the slope.
        heel: rafter underside above the plate at the outer wall face.
    """

    def __init__(
        self,
        width: float,
        depth: float,
        wall: float = std.EXTERIOR_WALL,
        pitch: float = 35.0,
        overhang: float = std.EAVES_OVERHANG,
        thickness: float = std.ROOF_THICKNESS,
        color: str = std.ROOF_TILE,
        heel: float = std.ROOF_HEEL,
    ):
        p = _check_pitch(pitch, 10.0, 60.0, "gable")
        W, D, o, t = float(width), float(depth), float(overhang), float(thickness)
        tv = t / math.cos(p)
        k = math.tan(p)
        half = D / 2.0
        h0 = float(heel)
        ridge = half * k + h0
        ye = half + o
        ze = h0 - o * k
        self.ridge_height = ridge + tv
        self.eave_soffit = ze  # roof underside at the eave tip, above the wall plate
        pts = [
            (-ye, ze),
            (0.0, ridge),
            (ye, ze),
            (ye, ze + tv),
            (0.0, ridge + tv),
            (-ye, ze + tv),
        ]
        prism_x(self, pts, -W / 2 - o, W / 2 + o)
        self.paint(color)
        face(
            self,
            "bearing",
            (-W / 2, -D / 2 + float(wall) / 2, 0.0),
            z_axis=(0.0, 0.0, -1.0),
        )
        self.width, self.depth, self.pitch = W, D, float(pitch)


class GableInfill(Part):
    """The gable walls over the ±X end walls (triangle on a ``heel`` high
    band) and the eaves bands that close the heel over the south and north
    walls, up to the rafter underside (same frame as the roof)."""

    def __init__(
        self,
        width: float,
        depth: float,
        wall: float,
        pitch: float,
        color: str = std.PLASTER,
        heel: float = std.ROOF_HEEL,
    ):
        k = math.tan(math.radians(float(pitch)))
        W, D, t, h0 = float(width), float(depth), float(wall), float(heel)
        half = D / 2.0
        ridge = half * k + h0
        gable = [(-half, 0.0)]
        gable += [(-half, h0)] if h0 > 0 else []
        gable += [(0.0, ridge)]
        gable += [(half, h0)] if h0 > 0 else []
        gable += [(half, 0.0)]
        prism_x(self, gable, -W / 2, -W / 2 + t)
        prism_x(self, gable, W / 2 - t, W / 2)
        if h0 > 0:
            for s in (-1.0, 1.0):  # eaves bands, outer face at y = s * half
                band = [
                    (s * half, 0.0),
                    (s * (half - t), 0.0),
                    (s * (half - t), h0 + t * k),
                    (s * half, h0),
                ]
                prism_x(self, band, -W / 2 + t, W / 2 - t)
        self.paint(color)
        face(self, "bearing", (-W / 2, -D / 2 + t / 2, 0.0), z_axis=(0.0, 0.0, -1.0))


class SkillionRoof(Part):
    """A single pitched plane rising from the south (-Y) wall to the north
    (+Y) wall (the wedge walls under it are ``SkillionInfill``). The rafter
    underside passes ``heel`` above the plate at the south wall's outer face.

    Args: as ``GableRoof``; ``pitch`` 3..30 degrees.
    """

    def __init__(
        self,
        width: float,
        depth: float,
        wall: float = std.EXTERIOR_WALL,
        pitch: float = 10.0,
        overhang: float = std.EAVES_OVERHANG,
        thickness: float = std.ROOF_THICKNESS,
        color: str = std.METAL_ROOF,
        heel: float = std.ROOF_HEEL,
    ):
        p = _check_pitch(pitch, 3.0, 30.0, "skillion")
        W, D, o, t = float(width), float(depth), float(overhang), float(thickness)
        k = math.tan(p)
        tv = t / math.cos(p)
        half = D / 2.0
        h0 = float(heel)
        y0, y1 = -half - o, half + o
        z0, z1 = h0 - o * k, h0 + (D + o) * k
        self.eave_soffit = z0  # low (south) eave tip, above the wall plate
        prism_x(
            self,
            [(y0, z0), (y1, z1), (y1, z1 + tv), (y0, z0 + tv)],
            -W / 2 - o,
            W / 2 + o,
        )
        self.paint(color)
        self.high_side = h0 + D * k + tv
        face(
            self,
            "bearing",
            (-W / 2, -D / 2 + float(wall) / 2, 0.0),
            z_axis=(0.0, 0.0, -1.0),
        )
        self.width, self.depth, self.pitch = W, D, float(pitch)


class SkillionInfill(Part):
    """Wedge walls under a skillion roof: over the ±X walls, along the north
    wall, and the ``heel`` high eaves band over the south wall (same frame
    as the roof)."""

    def __init__(
        self,
        width: float,
        depth: float,
        wall: float,
        pitch: float,
        color: str = std.PLASTER,
        heel: float = std.ROOF_HEEL,
    ):
        k = math.tan(math.radians(float(pitch)))
        W, D, t, h0 = float(width), float(depth), float(wall), float(heel)
        half = D / 2.0
        wedge = [(-half, 0.0)]
        wedge += [(-half, h0)] if h0 > 0 else []
        wedge += [(half, h0 + D * k), (half, 0.0)]
        prism_x(self, wedge, -W / 2, -W / 2 + t)
        prism_x(self, wedge, W / 2 - t, W / 2)
        north = [
            (half - t, 0.0),
            (half, 0.0),
            (half, h0 + D * k),
            (half - t, h0 + (D - t) * k),
        ]
        prism_x(self, north, -W / 2 + t, W / 2 - t)
        if h0 > 0:  # eaves band closing the heel over the south wall
            south = [
                (-half, 0.0),
                (-half + t, 0.0),
                (-half + t, h0 + t * k),
                (-half, h0),
            ]
            prism_x(self, south, -W / 2 + t, W / 2 - t)
        self.paint(color)
        face(self, "bearing", (-W / 2, -D / 2 + t / 2, 0.0), z_axis=(0.0, 0.0, -1.0))


__all__ = [
    "ArchitectureError",
    "Door",
    "GableInfill",
    "GableRoof",
    "Glazing",
    "Opening",
    "SkillionInfill",
    "SkillionRoof",
    "Slab",
    "Wall",
    "Window",
    "door_leaf",
    "door_opening",
]

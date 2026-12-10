"""Doors and windows: frames, jambs, leaves, sashes, glazing, swing and operation.

Units are built in their **rough-opening frame** (mm): X across the rough
opening (0 .. ``ro_width``), Y through the wall from its exterior face (0)
to its interior face (``wall_thickness``), Z up from the rough-opening
bottom (the floor for a door). Each unit carries ``OpeningUnit(width,
height, kind)`` on anchor ``rough_opening`` (the RO's bottom-left corner on
the exterior face, +Z out of the wall), so a :class:`~.walls.Wall` hosts it
with one ``connect`` and the size must match the opening the wall cut.

Doors (:class:`Door`): US pre-hung sizes 2'0".. 3'0" x 6'8" (ANSI/WDMA
I.S. 1A nominal leaf sizes; rough opening = leaf + 2" x + 2-1/2",
Estimated: common pre-hung practice) and DIN 18101:2014 sizes (Nennmaß =
wall opening, e.g. 885 x 2010 with a 860 x 1985 rebated leaf). Parts: a
:class:`DoorFrame` (side + head jambs with integral stops, optional
threshold) and a :class:`DoorLeaf` (hollow-core: 3 mm skins on a 32 mm
stile/rail frame with a lock block, or solid-core; cylindrical-lock cross
bore Ø54 mm at 60 mm backset, 914 mm above the floor, after ANSI/BHMA
A156.115 door prep). The leaf turns on a revolute ``hinge`` connect;
``handing`` follows the BHMA convention (LH / RH swing away from the
viewer on the exterior side, LHR / RHR toward).

Windows (:class:`Window`): US catalogue sizes ("3050" = 3'0" x 5'0" unit,
rough opening + 1/2", Estimated) and metric sizes on the 125 mm grid
(EN 14351-1 products, "885x1260" = opening, unit = opening - 10 mm).
Operations: fixed, casement (vertical hinge, ``swing`` out / in = tilt-turn),
awning (top hinge, out), hopper (bottom hinge, in), single-hung (lower sash
slides up), sliding (one sash slides sideways). Frame and sash are solid
timber rings with rectilinear rebated profiles (IV68-style, Estimated
dimensions); glazing is a real insulating glass unit (EN 1279 4-16-4: two
4 mm lites on a 16 mm spacer ring, a sealed cavity between them).
:meth:`Window.net_clear_opening` gives the IRC R310 net clear opening.

Estimated (typical published values, no standard fixes them): jamb 19 mm
interior / 22 mm exterior, US exterior rough opening = leaf + 2-1/2", stop 10 x 32 mm, leaf gaps 3 mm sides and head,
12.7 mm undercut, frame face 60 mm, sash face 55 mm, casement hardware
allowance 25 mm.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Literal, Optional, Tuple

from cadbuildr.foundation import Assembly, make_anchor
from cadbuildr.foundation.library import Num, OneOf
from cadbuildr.architecture._library import (
    assembly,
    part,
)  # ids architecture.<sub>:<Class>

from ._geom import ArchPart, circle, poly, rect, rounded_rect
from .errors import InvalidDimension, OpeningError, UnknownSize
from .interfaces import HingeJamb, HingeLeaf, OpeningUnit, SashRunner, SashTrack
from .standards import (
    DOOR_NAMES,
    DOOR_SIZES,
    EGRESS,
    EGRESS_DOOR,
    INCH,
    WINDOW_NAMES,
    WINDOW_RO_ALLOWANCE,
    WINDOW_SIZES,
)
from .units import length, preset

__all__ = [
    "DoorFrame",
    "DoorLeaf",
    "Door",
    "WindowFrame",
    "Sash",
    "GlazingUnit",
    "Window",
    "door_size",
    "window_size",
]

WOOD = "#d8b98a"
PAINT = "#f3f1ec"
GLASS = "#9cc9e3"
OAK = "#b08850"

# Estimated detailing values (mm)
JAMB_INT, JAMB_EXT = 19.0, 22.0
STOP_T, STOP_W = 10.0, 32.0
LEAF_GAP, UNDERCUT = 3.0, 12.7
SKIN, STILE = 3.0, 32.0
LOCK_BLOCK = (100.0, 500.0)  # width x height, centred on the bore
BORE_D, BACKSET, LOCK_HEIGHT = 54.0, 60.0, 914.0  # 2-1/8", 2-3/8", 36"
THRESH_H = 16.0
FRAME_FACE, FRAME_DEPTH = 60.0, 68.0
SASH_FACE, SASH_DEPTH = 55.0, 56.0
REBATE = 18.0
IGU = (4.0, 16.0, 4.0)
SPACER_W = 8.0
CASEMENT_HW = 25.0
TRACK_SASH, TWO_TRACK_DEPTH = 38.0, 98.0  # two-track hung / sliding units
DIN_FLOOR_GAP = 7.0  # leaf bottom above the finished floor (Estimated)


def door_size(size: Any) -> Tuple[float, float, float, float, str]:
    """(leaf w, leaf h, RO w, RO h, family) for a named or ``"WxH"`` door size."""
    if size in DOOR_SIZES:
        return DOOR_SIZES[size]
    if isinstance(size, str) and "x" in size.lower():
        w, h = size.lower().replace("din", "").split("x", 1)
        lw, lh = length(w.strip(), "door width"), length(h.strip(), "door height")
        return lw, lh, lw + 2 * INCH, lh + 2.5 * INCH, "us"
    raise UnknownSize(
        f"unknown door size {size!r}; one of {DOOR_NAMES} or 'WxH' (leaf size)"
    )


def window_size(size: Any) -> Tuple[float, float, float, float, str]:
    """(unit w, unit h, RO w, RO h, family) for a named or ``"WxH"`` window size."""
    if size in WINDOW_SIZES:
        w, h, fam = WINDOW_SIZES[size]
    elif isinstance(size, str) and "x" in size.lower():
        a, b = size.lower().split("x", 1)
        w, h, fam = (
            length(a.strip(), "window width"),
            length(b.strip(), "window height"),
            "en",
        )
        if any(c in size for c in "'\"") or "in" in size or "ft" in size:
            fam = "us"
    else:
        raise UnknownSize(
            f"unknown window size {size!r}; one of {WINDOW_NAMES} or 'WxH' (unit size)"
        )
    al = WINDOW_RO_ALLOWANCE[fam]
    return w, h, w + al, h + al, fam


def _ring(
    part: ArchPart,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    inset: float,
    y0: float,
    y1: float,
    outset: float = 0.0,
) -> None:
    """A rectangular ring in the XZ plane between depths ``y0`` .. ``y1``:
    outer rect grown by ``outset``, hole shrunk by ``inset`` from (x0..x1, z0..z1)."""
    # sketch plane: normal +Y, sketch u = X, v = Z  (y = Z x X ... use x_dir X, normal -Y? keep +Y)
    outer = rect(x0 - outset, z0 - outset, x1 + outset, z1 + outset)
    inner = rect(x0 + inset, z0 + inset, x1 - inset, z1 - inset)
    _xz(part, outer, y0, y1)
    _xz(part, inner, y0, y1, cut=True)


def _xz(part: ArchPart, shape, y0: float, y1: float, cut: bool = False) -> None:
    """Extrude a shape drawn in (X, Z) along +Y from ``y0`` to ``y1``."""
    # plane normal -Y with x_dir X gives sketch v = (-Y) x X = Z.
    part.prism(shape, -y1, -y0, normal=(0, -1, 0), x_dir=(1, 0, 0), cut=cut)


# --------------------------------------------------------------------------- #
# Doors
# --------------------------------------------------------------------------- #


def _door_geometry(size: str, wall_thickness: float, exterior: bool, handing: str):
    """Every door dimension, in the rough-opening frame.

    US (stopped jamb): the leaf closes between the jambs against a 10 mm stop.
    DIN 18101 (rebated leaf, "gefälzt"): the leaf's 13 mm lip overlaps the
    frame; frame rebate (Zargenfalzmaß) = leaf - 19 mm wide, leaf - 13 mm
    high (860 x 1985 leaf -> 841 x 1972), jamb 17 mm (Estimated).
    """
    lw, lh, row, roh, fam = door_size(size)
    T = float(wall_thickness)
    hinge_left = handing in ("LH", "LHR")
    swing_in = handing in ("LH", "RH")
    if fam == "din":
        lt, lip = 40.0, 13.0
        tj, sill = 17.0, 0.0
        open_w = lw - 19.0
        head_z = lh - 13.0 + DIN_FLOOR_GAP
        core = (open_w - 2 * LEAF_GAP, lh - 13.0 - LEAF_GAP)
    else:
        if exterior:
            row += 0.5 * INCH  # exterior pre-hung: leaf + 2-1/2" (Estimated)
        lt, lip = (44.5 if exterior else 35.0), 0.0
        tj = JAMB_EXT if exterior else JAMB_INT
        sill = THRESH_H if exterior else 0.0
        open_w = lw + 2 * LEAF_GAP  # between jambs
        head_z = sill + (LEAF_GAP if exterior else UNDERCUT) + lh + LEAF_GAP
        core = (lw, lh)
    frame_w = open_w + 2 * tj
    frame_h = head_z + tj
    if frame_w > row + 1e-6 or frame_h > roh + 1e-6:
        raise OpeningError(
            f"door {size}: frame {frame_w:.0f} x {frame_h:.0f} does not fit its rough opening "
            f"{row:.0f} x {roh:.0f}"
        )
    if lt - lip > T + 1e-6:
        raise OpeningError(
            f"door {size}: a {lt:g} mm leaf is thicker than the {T:g} mm wall"
        )
    x0 = (row - frame_w) / 2.0  # shim space each side
    # leaf body (closed) and lip, in the RO frame
    cx = x0 + frame_w / 2.0
    if fam == "din":
        bx0, bx1 = cx - core[0] / 2, cx + core[0] / 2
        bz0 = DIN_FLOOR_GAP
        bz1 = bz0 + core[1]
        body_y = (T - (lt - lip), T) if swing_in else (0.0, lt - lip)
        lip_box = (
            (cx - lw / 2, (T if swing_in else -lip), bz0),
            (cx + lw / 2, (T + lip if swing_in else 0.0), bz0 + lh),
        )
        hx = cx - lw / 2 if hinge_left else cx + lw / 2
        hy = T + lip if swing_in else -lip
    else:
        bx0 = x0 + tj + LEAF_GAP
        bx1 = bx0 + lw
        bz0 = sill + (LEAF_GAP if exterior else UNDERCUT)
        bz1 = bz0 + lh
        body_y = (T - lt, T) if swing_in else (0.0, lt)
        lip_box = None
        hx = x0 + tj if hinge_left else x0 + frame_w - tj
        hy = T if swing_in else 0.0
    return dict(
        lw=lw,
        lh=lh,
        row=row,
        roh=roh,
        fam=fam,
        tj=tj,
        sill=sill,
        open_w=open_w,
        frame_w=frame_w,
        frame_h=frame_h,
        x0=x0,
        head_z=head_z,
        lt=lt,
        lip=lip,
        body=((bx0, body_y[0], bz0), (bx1, body_y[1], bz1)),
        lip_box=lip_box,
        hinge=(hx, hy),
        hinge_left=hinge_left,
        swing_in=swing_in,
        T=T,
    )


HANDINGS = ["LH", "RH", "LHR", "RHR"]


@part(category="Architecture/Doors", name="Door frame", bom={"procurement": "buy"})
class DoorFrame(ArchPart):
    """Side and head jambs with integral stops (and a threshold for exterior doors).

    Args:
        size: door size (US nominal or DIN 18101).
        wall_thickness: jamb depth (the finished wall thickness).
        exterior: exterior door (thicker jambs, threshold, solid leaf).
        handing: LH / RH / LHR / RHR (BHMA, seen from the exterior side).
    """

    def __init__(
        self,
        size: OneOf[DOOR_NAMES] = "2'8\" x 6'8\"",
        wall_thickness: Num(min=60, max=600, unit="mm") = 114.3,
        exterior: bool = False,
        handing: OneOf[HANDINGS] = "LH",
    ):
        T = length(wall_thickness, "wall_thickness")
        g = _door_geometry(size, T, exterior, handing)
        self._arch_init("spf", "door frame")
        tj, x0, fw, fh = g["tj"], g["x0"], g["frame_w"], g["frame_h"]
        lt = g["lt"]
        # side jambs (full height) and head jamb between them
        for xa in (x0, x0 + fw - tj):
            self.box_prism((xa, 0.0, 0.0), (xa + tj, T, fh))
        self.box_prism((x0 + tj, 0.0, fh - tj), (x0 + fw - tj, T, fh))
        if g["fam"] != "din":
            # stops on the side away from the swing (DIN: the leaf lip is the stop)
            ys0, ys1 = (T - lt - STOP_W, T - lt) if g["swing_in"] else (lt, lt + STOP_W)
            ys0, ys1 = max(ys0, 0.0), min(ys1, T)
            self.box_prism((x0 + tj, ys0, 0.0), (x0 + tj + STOP_T, ys1, fh - tj))
            self.box_prism(
                (x0 + fw - tj - STOP_T, ys0, 0.0), (x0 + fw - tj, ys1, fh - tj)
            )
            self.box_prism(
                (x0 + tj + STOP_T, ys0, fh - tj - STOP_T),
                (x0 + fw - tj - STOP_T, ys1, fh - tj),
            )
            if exterior:  # sloped oak threshold, 16 mm under the leaf, falling outward
                yk = ys1 if g["swing_in"] else ys0
                self.prism(
                    poly([(0.0, 0.0), (T, 0.0), (T, 6.0), (yk, THRESH_H), (0.0, 4.0)]),
                    x0 + tj,
                    x0 + fw - tj,
                    normal=(1, 0, 0),
                    x_dir=(0, 1, 0),
                )
        hx, hy = g["hinge"]
        ha = self.add_anchor(make_anchor("hinge", (hx, hy, 0.0)))
        self.add_interface(HingeJamb(kind="door"), ha)
        ro = self.add_anchor(
            make_anchor("rough_opening", (0, 0, 0), z_axis=(0, -1, 0), x_axis=(1, 0, 0))
        )
        self.add_interface(
            OpeningUnit(
                width=round(g["row"], 3), height=round(g["roh"], 3), kind="door"
            ),
            ro,
        )
        object.__setattr__(self, "geometry", g)
        self._note(size=size, frame_w=round(fw, 1), frame_h=round(fh, 1), jamb=tj)
        self.paint(PAINT)


@part(category="Architecture/Doors", name="Door leaf", bom={"procurement": "buy"})
class DoorLeaf(ArchPart):
    """A flush door leaf: hollow core (skins on a stile/rail frame with a lock
    block) or solid core, with the cylindrical-lock cross bore.

    Drawn closed, in the unit's rough-opening frame.

    Args:
        size: door size (US nominal or DIN 18101).
        wall_thickness: wall thickness the unit is set in.
        exterior: exterior leaf (1-3/4", solid core) or interior (1-3/8", hollow).
        handing: LH / RH / LHR / RHR.
        core: hollow / solid (default: hollow interior, solid exterior).
    """

    def __init__(
        self,
        size: OneOf[DOOR_NAMES] = "2'8\" x 6'8\"",
        wall_thickness: Num(min=60, max=600, unit="mm") = 114.3,
        exterior: bool = False,
        handing: OneOf[HANDINGS] = "LH",
        core: Literal["auto", "hollow", "solid"] = "auto",
    ):
        T = length(wall_thickness, "wall_thickness")
        g = _door_geometry(size, T, exterior, handing)
        lt = g["lt"]  # US 1-3/4" exterior / 1-3/8" interior; DIN 40 mm
        if core == "auto":
            core = "solid" if exterior else "hollow"
        if core not in ("hollow", "solid"):
            raise InvalidDimension(f"DoorLeaf: core {core!r} not hollow / solid")
        self._arch_init("spf", f"door leaf ({core})")
        (lx0, ly0, lz0), (lx1, ly1, lz1) = g["body"]
        self.box_prism((lx0, ly0, lz0), (lx1, ly1, lz1))
        if g["lip_box"] is not None:
            self.box_prism(*g["lip_box"])
            lo, hi = g["lip_box"]
            ly0, ly1 = min(ly0, lo[1]), max(ly1, hi[1])
            lx0, lx1, lz0, lz1 = lo[0], hi[0], lo[2], hi[2]
        latch_x = lx1 - BACKSET if g["hinge_left"] else lx0 + BACKSET
        bore_z = LOCK_HEIGHT + (g["sill"] if g["fam"] != "din" else 0.0)
        if core == "hollow":
            # cavity inside the stiles / rails, between the skins
            (bx0, by0, bz0), (bx1, by1, bz1) = g["body"]
            if g["lip_box"] is not None:
                by0, by1 = ly0, ly1
            self.box_prism(
                (bx0 + STILE, by0 + SKIN, bz0 + STILE),
                (bx1 - STILE, by1 - SKIN, bz1 - STILE),
                cut=True,
            )
            bw, bh = LOCK_BLOCK  # lock block back in the cavity on the latch side
            kx0, kx1 = (
                (bx1 - STILE - bw, bx1 - STILE)
                if g["hinge_left"]
                else (bx0 + STILE, bx0 + STILE + bw)
            )
            self.box_prism(
                (kx0, by0 + SKIN, bore_z - bh / 2), (kx1, by1 - SKIN, bore_z + bh / 2)
            )
        # cross bore through the leaf (normal to its faces)
        self.prism(
            circle(latch_x, bore_z, BORE_D / 2),
            -ly1,
            -ly0,
            normal=(0, -1, 0),
            x_dir=(1, 0, 0),
            cut=True,
        )
        hx, hy = g["hinge"]
        ha = self.add_anchor(make_anchor("hinge", (hx, hy, 0.0)))
        self.add_interface(HingeLeaf(kind="door"), ha)
        object.__setattr__(self, "geometry", g)
        object.__setattr__(self, "thickness", lt)
        object.__setattr__(self, "core", core)
        self._note(leaf=f"{g['lw']:.0f}x{g['lh']:.0f}x{lt}", core=core)
        self.paint(PAINT if not exterior else OAK)


@assembly(
    category="Architecture/Doors",
    name="Door",
    standard="ANSI/WDMA I.S. 1A, DIN 18101",
    configurations={
        "Interior 2'8\" x 6'8\" LH": preset(
            size="2'8\" x 6'8\"", exterior=False, handing="LH"
        ),
        "Exterior 3'0\" x 6'8\" RH, open 60°": preset(
            size="3'0\" x 6'8\"", exterior=True, handing="RH", open_angle=60
        ),
        "DIN 885 x 2010": preset(size="DIN 885x2010", wall_thickness=175, handing="LH"),
    },
)
class Door(Assembly):
    """A door unit: frame + leaf on a revolute hinge, sized from a standard.

    Args:
        size: door size (US nominal or DIN 18101).
        wall_thickness: wall thickness (jamb depth).
        exterior: exterior door (22 mm jambs, threshold, 1-3/4" solid leaf).
        handing: LH / RH (swing away from the exterior side) / LHR / RHR.
        open_angle: leaf opening angle, degrees (0 = closed, up to 90).
        egress: this is the required egress door (IRC R311.2 check).
    """

    def __init__(
        self,
        size: OneOf[DOOR_NAMES] = "2'8\" x 6'8\"",
        wall_thickness: Num(min=60, max=600, unit="mm") = 114.3,
        exterior: bool = False,
        handing: OneOf[HANDINGS] = "LH",
        open_angle: Num(min=0, max=90, step=5, unit="deg") = 0,
        egress: bool = False,
    ):
        if handing not in HANDINGS:
            raise InvalidDimension(f"Door: handing {handing!r} not in {HANDINGS}")
        if not (0 <= float(open_angle) <= 90 + 1e-9):
            raise InvalidDimension(f"Door: open_angle {open_angle} outside 0..90")
        frame = DoorFrame(size, wall_thickness, exterior, handing)
        leaf = DoorLeaf(size, wall_thickness, exterior, handing)
        self.ground(frame)
        g = frame.geometry
        # +angle turns counter-clockwise seen from above: that swings a
        # left-hinged leaf toward +Y (in) and a right-hinged leaf toward -Y.
        sign = 1.0 if g["hinge_left"] == g["swing_in"] else -1.0
        lim = (0.0, math.pi / 2) if sign > 0 else (-math.pi / 2, 0.0)
        self.connect(
            leaf.interface("hinge"),
            frame.interface("hinge"),
            angle=sign * math.radians(float(open_angle)),
            limits=lim,
        )
        self.expose(frame.interface("rough_opening"), "rough_opening")
        object.__setattr__(self, "unit_frame", frame)
        object.__setattr__(self, "leaf", leaf)
        object.__setattr__(self, "size", size)
        object.__setattr__(self, "kind", "door")
        object.__setattr__(self, "ro_width", g["row"])
        object.__setattr__(self, "ro_height", g["roh"])
        object.__setattr__(self, "egress", bool(egress))
        object.__setattr__(self, "exterior", bool(exterior))
        object.__setattr__(self, "handing", handing)

    def clear_opening(self) -> Tuple[float, float]:
        """(width, height) clear when open 90°: jamb opening minus the latch-side
        stop and the leaf thickness; floor (or threshold) to head stop."""
        g = self.unit_frame.geometry
        if g["fam"] == "din":
            w = g["open_w"] - (g["lt"] - g["lip"])
            h = g["head_z"]
        else:
            w = g["open_w"] - STOP_T - self.leaf.thickness
            h = g["head_z"] - STOP_T - g["sill"]
        return w, h

    def __checks__(self):
        from cadbuildr.foundation import issue

        if not self.egress:
            return []
        w, h = self.clear_opening()
        out = []
        if w < EGRESS_DOOR["min_clear_width"] - 1e-6:
            out.append(
                issue(
                    "error",
                    "architecture.egress_door_width",
                    f'egress door {self.size}: clear width {w:.0f} mm < 813 mm (32", IRC R311.2)',
                    delta={"mm": EGRESS_DOOR["min_clear_width"] - w},
                    fix="use a 3'0\" door",
                )
            )
        if h < EGRESS_DOOR["min_clear_height"] - 1e-6:
            out.append(
                issue(
                    "error",
                    "architecture.egress_door_height",
                    f'egress door {self.size}: clear height {h:.0f} mm < 1981 mm (78", IRC R311.2)',
                    fix="use a 6'8\" (or taller) door",
                )
            )
        return out


# --------------------------------------------------------------------------- #
# Windows
# --------------------------------------------------------------------------- #

OPERATIONS = ["fixed", "casement", "awning", "hopper", "single-hung", "sliding"]


@part(category="Architecture/Windows", name="Window frame", bom={"procurement": "buy"})
class WindowFrame(ArchPart):
    """Solid-timber window frame: a rectangular ring with an exterior lip and
    the sash rebate (optional nailing fin, US).

    Args:
        width: unit width.
        height: unit height.
        x0: frame left edge in the rough-opening frame.
        z0: frame bottom in the rough-opening frame.
        setback: frame exterior face depth from the wall's exterior face.
        fin: add a 32 mm nailing fin (US new-construction window).
        depth: frame depth (68 mm single sash, 98 mm two-track hung / sliding).
    """

    def __init__(
        self,
        width: Num(min=200, max=4000, unit="mm") = 914.4,
        height: Num(min=200, max=3000, unit="mm") = 1524,
        x0: float = 6.35,
        z0: float = 6.35,
        setback: float = 30.0,
        fin: bool = False,
        depth: Num(min=40, max=200, unit="mm") = FRAME_DEPTH,
    ):
        W, H = float(width), float(height)
        if min(W, H) < 2 * FRAME_FACE + 100:
            raise InvalidDimension(
                f"WindowFrame: {W:g} x {H:g} too small for {FRAME_FACE:g} mm frames"
            )
        self._arch_init("spf", "window frame")
        x1, z1 = x0 + W, z0 + H
        y0 = float(setback)
        lip = 20.0
        # exterior lip (full face), then the rebated band the sash closes into
        _ring(self, x0, z0, x1, z1, FRAME_FACE, y0, y0 + lip)
        _ring(self, x0, z0, x1, z1, FRAME_FACE - REBATE, y0 + lip, y0 + float(depth))
        if fin:
            _ring(self, x0, z0, x1, z1, 0.0, y0 - 1.5, y0, outset=32.0)
        object.__setattr__(
            self,
            "opening",
            (
                x0 + FRAME_FACE - REBATE,
                z0 + FRAME_FACE - REBATE,
                x1 - FRAME_FACE + REBATE,
                z1 - FRAME_FACE + REBATE,
            ),
        )
        object.__setattr__(
            self,
            "sight",
            (x0 + FRAME_FACE, z0 + FRAME_FACE, x1 - FRAME_FACE, z1 - FRAME_FACE),
        )
        object.__setattr__(self, "y0", y0)
        self._note(unit=f"{W:.0f}x{H:.0f}", face=FRAME_FACE, depth=FRAME_DEPTH)
        self.paint(WOOD)


@part(
    category="Architecture/Windows",
    name="Insulating glass unit",
    standard="EN 1279",
    bom={"procurement": "buy"},
)
class GlazingUnit(ArchPart):
    """Double insulating glass unit 4-16-4: two float lites on a spacer ring,
    sealed cavity between them (EN 1279; EN 572 float glass).

    Args:
        width: glass width.
        height: glass height.
        x0: left edge.
        z0: bottom edge.
        y0: exterior lite face depth.
    """

    def __init__(
        self,
        width: Num(min=50, max=4000, unit="mm") = 700,
        height: Num(min=50, max=3000, unit="mm") = 1200,
        x0: float = 0.0,
        z0: float = 0.0,
        y0: float = 0.0,
    ):
        W, H = float(width), float(height)
        a, c, b = IGU
        self._arch_init("glass", "IGU 4-16-4")
        x1, z1 = x0 + W, z0 + H
        _xz(self, rect(x0, z0, x1, z1), y0, y0 + a)
        _ring(self, x0, z0, x1, z1, SPACER_W, y0 + a, y0 + a + c)
        _xz(self, rect(x0, z0, x1, z1), y0 + a + c, y0 + a + c + b)
        object.__setattr__(self, "cavity", (W - 2 * SPACER_W) * (H - 2 * SPACER_W) * c)
        self._note(build="4-16-4", glass_area_m2=round(W * H / 1e6, 4))
        self.paint(GLASS)


@part(category="Architecture/Windows", name="Sash", bom={"procurement": "buy"})
class Sash(ArchPart):
    """Solid-timber sash ring with its glazing rebate.

    Args:
        width: sash width.
        height: sash height.
        x0: left edge.
        z0: bottom edge.
        y0: exterior face depth.
        depth: sash depth.
    """

    def __init__(
        self,
        width: Num(min=150, max=3000, unit="mm") = 800,
        height: Num(min=150, max=3000, unit="mm") = 1300,
        x0: float = 0.0,
        z0: float = 0.0,
        y0: float = 0.0,
        depth: float = SASH_DEPTH,
    ):
        W, H = float(width), float(height)
        if min(W, H) < 2 * SASH_FACE + 50:
            raise InvalidDimension(
                f"Sash: {W:g} x {H:g} too small for {SASH_FACE:g} mm stiles"
            )
        self._arch_init("spf", "sash")
        x1, z1 = x0 + W, z0 + H
        # glazing rebate: 12 mm wider opening over the inner 24 mm
        _ring(self, x0, z0, x1, z1, SASH_FACE, y0, y0 + depth - sum(IGU))
        _ring(self, x0, z0, x1, z1, SASH_FACE - 12.0, y0 + depth - sum(IGU), y0 + depth)
        object.__setattr__(
            self,
            "glass",
            (
                x0 + SASH_FACE - 12.0 + 2.0,
                z0 + SASH_FACE - 12.0 + 2.0,
                x1 - SASH_FACE + 12.0 - 2.0,
                z1 - SASH_FACE + 12.0 - 2.0,
            ),
        )
        object.__setattr__(self, "glass_y", y0 + depth - sum(IGU))
        self._note(sash=f"{W:.0f}x{H:.0f}")
        self.paint(WOOD)


@assembly(
    category="Architecture/Windows",
    name="Window",
    standard="EN 14351-1",
    configurations={
        "3050 casement (egress)": preset(
            size="3050", operation="casement", egress=True
        ),
        "3050 single-hung": preset(size="3050", operation="single-hung"),
        "4040 sliding": preset(size="4040", operation="sliding"),
        "1010x1260 tilt-turn": preset(
            size="1010x1260", operation="casement", swing="in", wall_thickness=365
        ),
        "2030 awning open 30°": preset(size="2030", operation="awning", open=30),
        "885x1010 fixed": preset(size="885x1010", operation="fixed"),
    },
)
class Window(Assembly):
    """A window unit: frame, sash(es) and insulating glass, sized from a standard.

    Args:
        size: unit size ("3050" US, "1010x1260" metric opening) or "WxH".
        operation: fixed, casement, awning, hopper, single-hung, sliding.
        wall_thickness: wall thickness (the unit's Y extent).
        setback: frame exterior face depth from the wall's exterior face.
        hinge: casement hinge side (left / right, seen from outside).
        swing: casement swing: out (US casement) or in (EN tilt-turn).
        open: opening: degrees for hinged sashes, fraction 0..1 of travel for sliding / hung.
        egress: this window must meet IRC R310 (sleeping room).
        fin: nailing fin (default: US sizes).
    """

    def __init__(
        self,
        size: OneOf[WINDOW_NAMES] = "3050",
        operation: OneOf[OPERATIONS] = "casement",
        wall_thickness: Num(min=60, max=600, unit="mm") = 133,
        setback: Num(min=0, max=300, unit="mm") = 30,
        hinge: Literal["left", "right"] = "left",
        swing: Literal["out", "in"] = "out",
        open: Num(min=0, max=90, step=5) = 0,
        egress: bool = False,
        fin: Optional[bool] = None,
    ):
        if operation not in OPERATIONS:
            raise InvalidDimension(
                f"Window: operation {operation!r} not in {OPERATIONS}"
            )
        uw, uh, row, roh, fam = window_size(size)
        T = length(wall_thickness, "wall_thickness")
        sb = length(setback, "setback")
        two = operation in ("single-hung", "sliding")
        fdepth = TWO_TRACK_DEPTH if two else FRAME_DEPTH
        if sb + fdepth > T + 1e-6:
            raise OpeningError(
                f"Window: frame depth {fdepth:g} + setback {sb:g} exceed the wall {T:g}; "
                "reduce setback or thicken the wall"
            )
        if fin is None:
            fin = fam == "us"
        x0, z0 = (row - uw) / 2.0, (roh - uh) / 2.0
        frame = WindowFrame(uw, uh, x0, z0, sb, bool(fin), fdepth)
        self.ground(frame)
        ox0, oz0, ox1, oz1 = frame.opening
        y_s = sb + 20.0  # sash sits behind the exterior lip
        parts: List[Any] = []
        mov = 0.0
        if operation == "fixed":
            gx0, gz0, gx1, gz1 = (ox0 + 2, oz0 + 2, ox1 - 2, oz1 - 2)
            glass = GlazingUnit(gx1 - gx0, gz1 - gz0, gx0, gz0, y_s + 10.0)
            self._fix(frame, glass, (gx0, y_s + 10.0, gz0))
            parts.append(glass)
        elif operation in ("casement", "awning", "hopper"):
            sash = Sash(ox1 - ox0 - 4, oz1 - oz0 - 4, ox0 + 2, oz0 + 2, y_s)
            ang = float(open)
            if not (0 <= ang <= 90):
                raise InvalidDimension(
                    f"Window: open {open} must be 0..90 degrees for a {operation}"
                )
            out = swing == "out" if operation == "casement" else operation == "awning"
            hy = y_s if out else y_s + SASH_DEPTH
            if operation == "casement":
                hx = ox0 + 2 if hinge == "left" else ox1 - 2
                pos, axis = (hx, hy, oz0 + 2), (0.0, 0.0, 1.0)
                # +angle (CCW from above) swings a left-hinged sash toward +Y (in)
                sign = (1.0 if hinge == "left" else -1.0) * (-1.0 if out else 1.0)
                xa = (1.0, 0.0, 0.0)
            else:
                hz = oz1 - 2 if operation == "awning" else oz0 + 2
                pos, axis = (ox0 + 2, hy, hz), (1.0, 0.0, 0.0)
                # about +X a positive angle turns +Y toward +Z: a sash hanging
                # below a top hinge swings in (+Y), one standing on a bottom
                # hinge swings out. Awnings open out, hoppers in: both negative.
                sign = -1.0
                xa = (0.0, 1.0, 0.0)
            ja = frame.add_anchor(make_anchor("hinge", pos, z_axis=axis, x_axis=xa))
            frame.add_interface(HingeJamb(kind="sash"), ja)
            la = sash.add_anchor(make_anchor("hinge", pos, z_axis=axis, x_axis=xa))
            sash.add_interface(HingeLeaf(kind="sash"), la)
            lim = (0.0, math.pi / 2) if sign > 0 else (-math.pi / 2, 0.0)
            self.connect(
                sash.interface("hinge"),
                frame.interface("hinge"),
                angle=sign * math.radians(ang),
                limits=lim,
            )
            parts.append(sash)
            mov = ang
            self._glaze(sash)
        else:  # single-hung / sliding: two sashes, one moves
            f = float(open)
            if not (0 <= f <= 1):
                raise InvalidDimension(
                    f"Window: open {open} must be a fraction 0..1 for {operation}"
                )
            if operation == "single-hung":
                mid = (oz0 + oz1) / 2.0
                top = Sash(
                    ox1 - ox0 - 4,
                    oz1 - mid + SASH_FACE / 2 - 2,
                    ox0 + 2,
                    mid - SASH_FACE / 2,
                    y_s,
                    depth=TRACK_SASH,
                )
                low = Sash(
                    ox1 - ox0 - 4,
                    mid + SASH_FACE / 2 - oz0 - 2,
                    ox0 + 2,
                    oz0 + 2,
                    y_s + TRACK_SASH + 1.0,
                    depth=TRACK_SASH,
                )
                travel = (mid - oz0) - SASH_FACE
                axis, pos = (0.0, 0.0, 1.0), (ox0 + 2, y_s + TRACK_SASH + 1.0, oz0 + 2)
                fixed_s, moving = top, low
            else:
                mid = (ox0 + ox1) / 2.0
                left = Sash(
                    mid + SASH_FACE / 2 - ox0 - 2,
                    oz1 - oz0 - 4,
                    ox0 + 2,
                    oz0 + 2,
                    y_s,
                    depth=TRACK_SASH,
                )
                right = Sash(
                    ox1 - mid + SASH_FACE / 2 - 2,
                    oz1 - oz0 - 4,
                    mid - SASH_FACE / 2,
                    oz0 + 2,
                    y_s + TRACK_SASH + 1.0,
                    depth=TRACK_SASH,
                )
                travel = (ox1 - mid) - SASH_FACE
                axis, pos = (-1.0, 0.0, 0.0), (ox1 - 2, y_s + TRACK_SASH + 1.0, oz0 + 2)
                fixed_s, moving = left, right
            self._fix(
                frame,
                fixed_s,
                (fixed_s.box[0][0], fixed_s.box[0][1], fixed_s.box[0][2]),
            )
            xa = (0.0, 1.0, 0.0) if abs(axis[0]) < 0.5 else (0.0, 0.0, 1.0)
            ta = frame.add_anchor(make_anchor("track", pos, z_axis=axis, x_axis=xa))
            frame.add_interface(SashTrack(travel=round(travel, 2)), ta)
            ra = moving.add_anchor(make_anchor("runner", pos, z_axis=axis, x_axis=xa))
            moving.add_interface(SashRunner(travel=round(travel, 2)), ra)
            self.connect(
                moving.interface("runner"),
                frame.interface("track"),
                offset=f * travel,
                limits=(0.0, travel),
            )
            parts += [fixed_s, moving]
            mov = f
            self._glaze(fixed_s)
            self._glaze(moving)
        self.expose_ro(frame, row, roh)
        object.__setattr__(self, "unit_frame", frame)
        object.__setattr__(self, "sashes", [p for p in parts if isinstance(p, Sash)])
        object.__setattr__(self, "size", size)
        object.__setattr__(self, "operation", operation)
        object.__setattr__(self, "kind", "window")
        object.__setattr__(self, "unit", (uw, uh))
        object.__setattr__(self, "ro_width", row)
        object.__setattr__(self, "ro_height", roh)
        object.__setattr__(self, "egress", bool(egress))
        object.__setattr__(self, "sill_height", None)  # set by the hosting wall
        object.__setattr__(self, "open", mov)

    # -- helpers ----------------------------------------------------------- #
    def _fix(self, frame: Any, part_: Any, at: Tuple[float, float, float]) -> None:
        """Rigidly seat ``part_`` in the frame (glazing stop / fixed sash)."""
        from .interfaces import FramingEnd, FramingSeat

        n = len(frame.anchors)
        a = frame.add_anchor(
            make_anchor(f"seat_{n}", at, z_axis=(0, 0, 1), x_axis=(1, 0, 0))
        )
        frame.add_interface(FramingSeat(member="glazing"), a)
        b = part_.add_anchor(
            make_anchor(f"bears_{n}", at, z_axis=(0, 0, -1), x_axis=(1, 0, 0))
        )
        part_.add_interface(FramingEnd(member="glazing"), b)
        self.connect(part_.interface(f"bears_{n}"), frame.interface(f"seat_{n}"))

    def _glaze(self, sash: Sash) -> None:
        gx0, gz0, gx1, gz1 = sash.glass
        y = sash.glass_y
        glass = GlazingUnit(gx1 - gx0, gz1 - gz0, gx0, gz0, y)
        self._fix(sash, glass, (gx0, y, gz0))

    def expose_ro(self, frame: Any, row: float, roh: float) -> None:
        ro = frame.add_anchor(
            make_anchor("rough_opening", (0, 0, 0), z_axis=(0, -1, 0), x_axis=(1, 0, 0))
        )
        frame.add_interface(
            OpeningUnit(width=round(row, 3), height=round(roh, 3), kind="window"), ro
        )
        self.expose(frame.interface("rough_opening"), "rough_opening")

    def net_clear_opening(self) -> Tuple[float, float, float]:
        """IRC R310.2 net clear opening (width, height, area mm²) with the
        sash fully open (the operation's normal full opening)."""
        sx0, sz0, sx1, sz1 = self.unit_frame.sight
        w, h = sx1 - sx0, sz1 - sz0
        op = self.operation
        if op == "fixed":
            return 0.0, 0.0, 0.0
        if op == "casement":
            w = w - CASEMENT_HW
        elif op in ("awning", "hopper"):
            pass  # full sight height at 90° (rarely reaches it: see the warning)
        elif op == "single-hung":
            h = h / 2.0 - SASH_FACE
        elif op == "sliding":
            w = w / 2.0 - SASH_FACE
        return w, h, w * h

    def __checks__(self):
        from cadbuildr.foundation import issue

        if not self.egress:
            return []
        w, h, a = self.net_clear_opening()
        out = []
        label = f"egress window {self.size} ({self.operation})"
        if a < EGRESS["min_area"] - 1e-6:
            out.append(
                issue(
                    "error",
                    "architecture.egress_area",
                    f"{label}: net clear opening {a / 1e6:.3f} m² < 0.53 m² (5.7 sq ft, IRC R310.2.1)",
                    delta={"m2": (EGRESS["min_area"] - a) / 1e6},
                    fix="use a larger unit or a casement",
                )
            )
        if h < EGRESS["min_height"] - 1e-6:
            out.append(
                issue(
                    "error",
                    "architecture.egress_height",
                    f'{label}: clear height {h:.0f} mm < 610 mm (24", IRC R310.2.1)',
                )
            )
        if w < EGRESS["min_width"] - 1e-6:
            out.append(
                issue(
                    "error",
                    "architecture.egress_width",
                    f'{label}: clear width {w:.0f} mm < 508 mm (20", IRC R310.2.1)',
                )
            )
        if self.sill_height is not None:
            clear_sill = self.sill_height + (self.unit_frame.sight[1])
            if clear_sill > EGRESS["max_sill"] + 1e-6:
                out.append(
                    issue(
                        "error",
                        "architecture.egress_sill",
                        f"{label}: clear opening {clear_sill:.0f} mm above the floor > 1118 mm "
                        '(44", IRC R310.2.2)',
                        fix="lower the sill",
                    )
                )
        if self.operation in ("awning", "hopper"):
            out.append(
                issue(
                    "warning",
                    "architecture.egress_operation",
                    f"{label}: awning / hopper sashes rarely open 90°; check the hardware stop",
                )
            )
        return out

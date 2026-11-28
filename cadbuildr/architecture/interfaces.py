"""Architecture interface types and their mate rules.

Every element is placed with ``ground`` / ``connect``; the pairs below are
what ``connect`` mates. Frames (+Z = mate axis, X = clocking):

* ``GridNode`` (grid intersection at a level, +Z up, X along the lettered
  axis) <-> ``GridPoint`` (an element's set-out point, +Z down): rigid.
* ``SupportTop(width, depth)`` (top of a footing / column, +Z up) <->
  ``SupportBase(width, depth)`` (base of a column / post, +Z down): rigid;
  warns when the base overhangs the support.
* ``SupportTop`` <-> ``BeamEnd(depth, bearing)`` (beam underside at one
  end, +Z down): rigid; the second end closes a loop, so a beam that does
  not reach its other column fails ``connect``.
* ``WallSeat`` (on a slab / floor top, +Z up, X along the wall) <->
  ``WallBase(thickness)`` (wall underside at its exterior start corner):
  rigid.
* ``WallEnd(thickness)`` (wall end, on the wall centreline, +Z out of the
  end, X up) <-> ``WallFace(thickness)`` (a junction on the interior face,
  +Z out of the face, X up): rigid, butt joint (L corner or T). <->
  ``WallEnd``: rigid, inline joint.
* ``LayerInner`` (inner face of a wall layer) <-> ``LayerOuter`` (outer
  face of the next layer): rigid, face to face.
* ``RoughOpening(width, height, kind)`` (bottom-left corner of a hosted
  opening on the wall's exterior face, +Z out of the wall) <->
  ``OpeningUnit(width, height, kind)`` (same corner on the door / window
  unit): rigid, same frame (no flip); sizes and kind must match.
* ``HingeJamb`` <-> ``HingeLeaf`` (vertical / horizontal hinge axis of a
  door leaf or sash): revolute (``angle``), limits from the unit.
* ``SashTrack`` <-> ``SashRunner``: slider (``offset``) for hung and sliding
  sashes.
* ``FloorSeat`` (a point on a floor / slab / landing top, +Z up, X = run
  direction) <-> ``StairFoot(width)`` (bottom of a flight's first riser,
  +Z down): rigid. <-> ``GuardFoot`` (a guard's start, +Z down): rigid.
* ``FloorEdge`` (edge of an upper floor or landing at its top surface, +Z
  out of the edge toward the stair, X up) <-> ``StairHead(rise)`` (top of a
  flight at its last riser, +Z into the floor, X up): rigid; usually closes a
  loop, so a flight that misses the upper floor fails ``connect``.
* ``FramingSeat`` (+Z up) <-> ``FramingEnd`` (+Z down): rigid; every stud,
  plate, jack, header ply, cripple, joist and rafter bears on the member
  under it this way.
* ``WallTop(thickness)`` (top of a wall's top plate on its exterior face
  line, +Z up, X along the wall) <-> ``PlateBearing(seat)`` (a roof's or a
  floor deck's bearing line, +Z down): rigid.
"""

from __future__ import annotations

from cadbuildr.foundation.interfaces import Interface, mate_rule, same_value

__all__ = [
    "GridNode",
    "GridPoint",
    "SupportTop",
    "SupportBase",
    "BeamEnd",
    "WallSeat",
    "WallBase",
    "WallEnd",
    "WallFace",
    "LayerInner",
    "LayerOuter",
    "RoughOpening",
    "OpeningUnit",
    "HingeJamb",
    "HingeLeaf",
    "SashTrack",
    "SashRunner",
    "FloorSeat",
    "StairFoot",
    "GuardFoot",
    "FloorEdge",
    "StairHead",
    "WallTop",
    "PlateBearing",
    "FramingSeat",
    "FramingEnd",
]


class GridNode(Interface):
    """A grid intersection at a level (+Z up, X along the lettered axis)."""

    PARAMS = ("node", "level")
    ROLE = "female"


class GridPoint(Interface):
    """An element's set-out point on the grid (+Z down)."""

    PARAMS = ("element",)
    ROLE = "male"


class SupportTop(Interface):
    """Bearing surface on top of a footing, pedestal or column (+Z up)."""

    PARAMS = ("width", "depth")
    ROLE = "female"


class SupportBase(Interface):
    """Base of a column or post (+Z down)."""

    PARAMS = ("width", "depth")
    ROLE = "male"


class BeamEnd(Interface):
    """Underside of a beam at one end, centred on its bearing (+Z down)."""

    PARAMS = ("depth", "bearing")
    ROLE = "male"


class WallSeat(Interface):
    """Where a wall starts on a slab or floor (+Z up, X along the wall)."""

    PARAMS = ("thickness",)
    ROLE = "female"


class WallBase(Interface):
    """Underside of a wall at its exterior start corner (+Z down, X along)."""

    PARAMS = ("thickness",)
    ROLE = "male"


class WallEnd(Interface):
    """End of a wall on its centreline at the base (+Z out of the end, X up)."""

    PARAMS = ("thickness",)
    ROLE = "male"


class WallFace(Interface):
    """A junction on a wall's interior face at the base (+Z out of the face, X up)."""

    PARAMS = ("thickness",)
    ROLE = "female"


class LayerInner(Interface):
    """Inner (+Y) face of a wall layer."""

    PARAMS = ()
    ROLE = "female"


class LayerOuter(Interface):
    """Outer (-Y) face of a wall layer."""

    PARAMS = ()
    ROLE = "male"


class RoughOpening(Interface):
    """Bottom-left corner of a rough opening on a wall's exterior face (+Z out)."""

    PARAMS = ("width", "height", "kind")
    ROLE = "female"


class OpeningUnit(Interface):
    """Bottom-left rough-opening corner of a door / window unit (+Z out)."""

    PARAMS = ("width", "height", "kind")
    ROLE = "male"


class HingeJamb(Interface):
    """Hinge axis on a frame (+Z along the axis)."""

    PARAMS = ("kind",)
    ROLE = "female"
    AXISYMMETRIC = False


class HingeLeaf(Interface):
    """Hinge axis on a door leaf or sash (+Z along the axis)."""

    PARAMS = ("kind",)
    ROLE = "male"


class SashTrack(Interface):
    """Track a sliding / hung sash runs in (+Z along travel)."""

    PARAMS = ("travel",)
    ROLE = "female"


class SashRunner(Interface):
    """Sash side that runs in a track (+Z along travel)."""

    PARAMS = ("travel",)
    ROLE = "male"


class FloorSeat(Interface):
    """A point on a floor / slab / landing top surface (+Z up, X = run)."""

    PARAMS = ("surface",)
    ROLE = "female"


class StairFoot(Interface):
    """Bottom of a stair flight's first riser (+Z down, X along the run)."""

    PARAMS = ("width",)
    ROLE = "male"


class GuardFoot(Interface):
    """Start of a guard / railing on its walking surface (+Z down, X along)."""

    PARAMS = ("length",)
    ROLE = "male"


class FloorEdge(Interface):
    """Edge of an upper floor or landing, top surface (+Z toward the stair, X up)."""

    PARAMS = ("elevation",)
    ROLE = "female"


class StairHead(Interface):
    """Top of a flight at its last riser, upper floor level (+Z into the floor, X up)."""

    PARAMS = ("rise",)
    ROLE = "male"


class WallTop(Interface):
    """Top of a wall's top plate on its exterior face line (+Z up, X along)."""

    PARAMS = ("thickness",)
    ROLE = "female"


class PlateBearing(Interface):
    """Bearing line of a roof or floor deck on a wall top (+Z down, X along)."""

    PARAMS = ("seat",)
    ROLE = "male"


class FramingSeat(Interface):
    """Where a framing member bears on another (+Z up, X along the bearer frame X)."""

    PARAMS = ("member",)
    ROLE = "female"


class FramingEnd(Interface):
    """Bearing face of a framing member (+Z down onto its support)."""

    PARAMS = ("member",)
    ROLE = "male"


@mate_rule(FramingEnd, FramingSeat)
def member_on_member(end, seat, ctx):
    """A stud, jack, cripple, plate, header ply or rafter bearing on its support."""
    return None


@mate_rule(GridPoint, GridNode)
def on_grid(point, node, ctx):
    """An element set out on a grid intersection."""
    return None


@mate_rule(SupportBase, SupportTop)
def column_on_support(base, top, ctx):
    """A column / post bearing on a footing or another column."""
    if None not in (base.width, base.depth, top.width, top.depth):
        if (
            float(base.width) > float(top.width) + 1e-6
            or float(base.depth) > float(top.depth) + 1e-6
        ):
            ctx.warn(
                "architecture.bearing_overhang",
                f"base {base.width:g} x {base.depth:g} overhangs its support "
                f"{top.width:g} x {top.depth:g}",
                fix="use a larger footing / cap plate, or a smaller column",
            )
    return None


@mate_rule(BeamEnd, SupportTop)
def beam_on_support(end, top, ctx):
    """A beam end bearing on a column cap or post."""
    if end.bearing is not None:
        ctx.require(
            float(end.bearing) >= 38.0 - 1e-6,
            f'beam bearing {end.bearing:g} mm < 38 mm (1-1/2", IRC R502.6)',
        )
    return None


@mate_rule(WallBase, WallSeat)
def wall_on_seat(base, seat, ctx):
    """A wall standing on a slab / floor."""
    return None


@mate_rule(WallEnd, WallFace)
def wall_butt(end, face, ctx):
    """A wall end butting into another wall's interior face (L corner or T)."""
    return None


@mate_rule(WallEnd, WallEnd)
def wall_inline(a, b, ctx):
    """Two walls joined end to end in line."""
    ctx.require(
        same_value(a.thickness, b.thickness, tol=1e-3),
        f"inline walls of different thickness ({a.thickness} / {b.thickness})",
    )
    return None


@mate_rule(LayerOuter, LayerInner)
def layer_on_layer(outer, inner, ctx):
    """One wall layer against the next."""
    return None


@mate_rule(OpeningUnit, RoughOpening, flip=False, equal=["width", "height", "kind"])
def unit_in_opening(unit, opening, ctx):
    """A door / window unit set in its rough opening."""
    return None


@mate_rule(HingeLeaf, HingeJamb, joint="revolute", flip=False, equal=["kind"])
def leaf_on_hinges(leaf, jamb, ctx):
    """A door leaf or sash turning on its hinges (angle)."""
    return None


@mate_rule(SashRunner, SashTrack, joint="slider", flip=False)
def sash_in_track(runner, track, ctx):
    """A hung / sliding sash running in its track (offset)."""
    return None


@mate_rule(StairFoot, FloorSeat)
def stair_on_floor(foot, seat, ctx):
    """A stair flight landing on a floor, slab or landing."""
    return None


@mate_rule(GuardFoot, FloorSeat)
def guard_on_floor(foot, seat, ctx):
    """A guard / railing fixed to its walking surface."""
    return None


@mate_rule(StairHead, FloorEdge)
def stair_to_floor_edge(head, edge, ctx):
    """The top of a flight meeting the upper floor edge."""
    return None


@mate_rule(PlateBearing, WallTop)
def bearing_on_wall(bearing, top, ctx):
    """A roof / floor deck bearing on a wall's top plate."""
    if bearing.seat is not None and top.thickness is not None:
        ctx.require(
            float(bearing.seat) >= 38.0 - 1e-6,
            f'bearing seat {bearing.seat:g} mm < 38 mm (1-1/2", IRC R802.6)',
        )
    return None

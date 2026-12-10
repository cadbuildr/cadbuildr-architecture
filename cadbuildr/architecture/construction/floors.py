"""Framed floor decks (lofts, upper floors): joists, rim boards, subfloor.

:class:`FloorDeck` frames a rectangular floor: joists on edge along X at
``spacing`` on centre across Y, a rim board across each end, and a 23/32"
(18.3 mm) OSB subfloor (APA PS 2 Span-rated 24 o.c., Estimated thickness)
on top. Every member is connected to the one it bears on.

Deck frame (mm): X along the joists (0 .. ``span``), Y across (0 ..
``width``), Z up from the joist bottoms (on the wall plates); the floor
surface is at ``depth`` (joist + subfloor). Bearings are
``PlateBearing`` interfaces added with :meth:`FloorDeck.bearing` before the
deck is placed; ``floor_seat`` / ``floor_edge`` give ``FloorSeat`` (guards,
furniture) and ``FloorEdge`` (stair heads) points on the surface.

Estimated: no joist span table is applied (IRC Table R502.3.1 is a
follow-up); joist hangers and blocking are not modelled.
"""

from __future__ import annotations

from typing import Any, List, Optional, Sequence, Tuple

from cadbuildr.foundation import Assembly, make_anchor
from cadbuildr.foundation.library import Num, OneOf
from cadbuildr.architecture._library import assembly  # ids architecture.<sub>:<Class>

from ._geom import ArchPart
from ._place import Placer
from .errors import InvalidDimension
from .framing import FramingMember, stud_positions
from .interfaces import FloorEdge, FloorSeat, PlateBearing
from .standards import STUD_SPACINGS, lumber
from .units import length, preset

__all__ = ["FloorDeck", "Subfloor"]

OSB = "#d9b874"


class Subfloor(ArchPart):
    """OSB subfloor panel field over the deck (one solid)."""

    def __init__(
        self,
        span: float = 3000.0,
        width: float = 3000.0,
        z0: float = 235.0,
        t: float = 18.3,
    ):
        self._arch_init("osb", "subfloor")
        self.box_prism((0.0, 0.0, z0), (span, width, z0 + t))
        object.__setattr__(self, "role", "subfloor")
        self._note(area_m2=round(span * width / 1e6, 3), thickness=t)
        self.paint(OSB)


@assembly(
    category="Architecture/Floors",
    name="Floor deck",
    configurations={
        'Loft 3.5 x 5.2 m, 2x10 @ 16"': preset(span=3514, width=5200, joist="2x10"),
        "12' x 16', 2x8 @ 16\"": preset(span="12'", width="16'", joist="2x8"),
    },
)
class FloorDeck(Assembly):
    """A joisted floor deck with rims and subfloor.

    Args:
        span: joist length (bearing to bearing, outside).
        width: deck width across the joists.
        joist: joist stock.
        spacing: joist spacing on centre.
        subfloor: subfloor thickness.
    """

    def __init__(
        self,
        span: Num(min=600, max=8000, unit="mm") = 3514,
        width: Num(min=600, max=30000, unit="mm") = 5200,
        joist: OneOf[["2x6", "2x8", "2x10", "2x12"]] = "2x10",
        spacing: OneOf[list(STUD_SPACINGS)] = '16" o.c.',
        subfloor: Num(min=10, max=40, unit="mm") = 18.3,
    ):
        Sx, W = length(span, "span"), length(width, "width")
        sp = (
            STUD_SPACINGS[spacing]
            if spacing in STUD_SPACINGS
            else length(spacing, "spacing")
        )
        lum = lumber(joist)
        b, d = lum.thickness, lum.depth
        t = float(subfloor)
        if Sx <= 4 * b:
            raise InvalidDimension(f"FloorDeck: span {Sx:g} too short")
        P = Placer(self)
        rim0 = FramingMember(lum.nominal, W, "edge_y", "rim")
        P.ground(rim0, (0.0, 0.0, 0.0))
        joists: List[FramingMember] = []
        for y in stud_positions(W, sp, b):
            j = FramingMember(lum.nominal, Sx - 2 * b, "edge", "joist")
            # joist end nailed to the rim (bears on the plate under it, in reality)
            P.rest(
                j, (b, y, 0.0), rim0, (b, y + b / 2, d / 2), "joist", normal=(1, 0, 0)
            )
            joists.append(j)
        rim1 = FramingMember(lum.nominal, W, "edge_y", "rim")
        P.rest(
            rim1,
            (Sx - b, 0.0, 0.0),
            joists[0],
            (Sx - b, P.where(joists[0])[1] + b / 2, d / 2),
            "rim",
            normal=(1, 0, 0),
        )
        sub = Subfloor(Sx, W, d, t)
        P.rest(sub, (0.0, 0.0, 0.0), rim0, (b / 2, W / 2, d), "subfloor")
        object.__setattr__(self, "span", Sx)
        object.__setattr__(self, "width", W)
        object.__setattr__(self, "depth", d + t)
        object.__setattr__(self, "joists", joists)
        object.__setattr__(self, "subfloor_part", sub)
        object.__setattr__(self, "_carrier", rim0)
        object.__setattr__(self, "_n", 0)
        object.__setattr__(self, "joist_section", lum.nominal)

    def _add(
        self,
        iface: Any,
        pos: Sequence[float],
        z: Sequence[float],
        x: Sequence[float],
        name: Optional[str],
    ) -> Any:
        k = self.__dict__["_n"]
        object.__setattr__(self, "_n", k + 1)
        name = name or f"{type(iface).__name__.lower()}_{k}"
        g = self.__dict__["_carrier"]
        a = g.add_anchor(make_anchor(name, [float(v) for v in pos], z_axis=z, x_axis=x))
        g.add_interface(iface, a)
        return self.expose(g.interface(name), name)

    def bearing(
        self,
        x: Any,
        y: Any,
        along: Tuple[float, float] = (0.0, 1.0),
        name: Optional[str] = None,
    ) -> Any:
        """``PlateBearing`` on the deck underside at (x, y), the bearing wall running ``along``."""
        return self._add(
            PlateBearing(seat=38.0),
            (length(x, "x"), length(y, "y"), 0.0),
            (0, 0, -1),
            (along[0], along[1], 0.0),
            name,
        )

    def floor_seat(
        self,
        x: Any,
        y: Any,
        along: Tuple[float, float] = (0.0, 1.0),
        name: Optional[str] = None,
    ) -> Any:
        """``FloorSeat`` on the floor surface (a guard start, running ``along``)."""
        return self._add(
            FloorSeat(surface="deck"),
            (length(x, "x"), length(y, "y"), self.depth),
            (0, 0, 1),
            (along[0], along[1], 0.0),
            name,
        )

    def floor_edge(
        self,
        x: Any,
        y: Any,
        toward: Tuple[float, float] = (-1.0, 0.0),
        elevation: Optional[float] = None,
        name: Optional[str] = None,
    ) -> Any:
        """``FloorEdge`` at (x, y) on the surface, +Z pointing ``toward`` the stair."""
        return self._add(
            FloorEdge(elevation=elevation),
            (length(x, "x"), length(y, "y"), self.depth),
            (toward[0], toward[1], 0.0),
            (0, 0, 1),
            name,
        )

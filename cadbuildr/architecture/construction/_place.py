"""Place members by bearing: every member is connected to the one it rests on.

Framing assemblies (walls, roofs, floor decks, stairs) lay their members out
in one assembly frame. Each member's geometry is drawn in that frame's axes,
so a member only needs a translation; :class:`Placer` turns "this member's
origin is here and it rests on that member at this point" into a
``FramingEnd`` anchor on the member, a ``FramingSeat`` anchor on its
support and a ``connect``. No member is placed by coordinates except the
first, which is grounded.
"""

from __future__ import annotations

from typing import Any, Dict, Sequence

import numpy as np

from cadbuildr.foundation import make_anchor

from .interfaces import FramingEnd, FramingSeat


class Placer:
    def __init__(self, assembly: Any) -> None:
        self.asm = assembly
        self.origin: Dict[int, np.ndarray] = {}
        self._n: Dict[int, int] = {}

    def _name(self, part: Any, stem: str) -> str:
        k = self._n.get(id(part), 0)
        self._n[id(part)] = k + 1
        return f"{stem}_{k}"

    def ground(self, part: Any, origin: Sequence[float] = (0.0, 0.0, 0.0)) -> Any:
        o = np.asarray(origin, dtype=float)
        self.asm.ground(part, at=[float(v) for v in o])
        self.origin[id(part)] = o
        return part

    def rest(
        self,
        part: Any,
        origin: Sequence[float],
        on: Any,
        contact: Sequence[float],
        member: str = "",
        normal: Sequence[float] = (0.0, 0.0, 1.0),
    ) -> Any:
        """Place ``part`` (local origin at ``origin``) on ``on`` touching at
        ``contact`` (all in the assembly frame); ``on`` must be placed.
        ``normal`` points from the support toward the part (default +Z: the
        part sits on top). When ``part`` is placed already the connect
        closes a loop, which ``check()`` then verifies."""
        o = np.asarray(origin, dtype=float)
        c = np.asarray(contact, dtype=float)
        if id(on) not in self.origin:
            raise RuntimeError("Placer.rest: the support is not placed yet")
        n = np.asarray(normal, dtype=float)
        x_ax = (1.0, 0.0, 0.0) if abs(n[0]) < 0.9 else (0.0, 0.0, 1.0)
        lp = c - o
        bp = c - self.origin[id(on)]
        end = part.add_anchor(
            make_anchor(
                self._name(part, "bears"),
                [float(v) for v in lp],
                z_axis=tuple(-float(v) for v in normal),
                x_axis=x_ax,
            )
        )
        e = part.add_interface(FramingEnd(member=member or None), end)
        seat = on.add_anchor(
            make_anchor(
                self._name(on, "seat"),
                [float(v) for v in bp],
                z_axis=tuple(float(v) for v in normal),
                x_axis=x_ax,
            )
        )
        s = on.add_interface(FramingSeat(member=member or None), seat)
        self.asm.connect(e, s)
        self.origin[id(part)] = o
        return part

    def where(self, part: Any) -> np.ndarray:
        return self.origin[id(part)]

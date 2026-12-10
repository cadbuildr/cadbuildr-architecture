"""Guards (railings) at loft edges, decks and landings, checked per IRC R312.

A :class:`Guard` is posts (4x4) at <= ``post_spacing``, a bottom rail and a
top rail between them, a flat cap rail on top, and 2x2 balusters spaced so
the clear gap passes the code's sphere test (IRC R312.1.3: a 4" = 102 mm
sphere must not pass; UK Approved Document K: 100 mm). The bottom rail sits
``bottom_gap`` above the walking surface (the same sphere rule).

Guard frame (mm): X along the guard (0 .. ``length``), Y across (0 .. 89),
Z up from the walking surface. ``foot`` (``GuardFoot``, +Z down, X along)
connects to a floor's ``FloorSeat``.

Checks: height >= 914 mm (36", IRC R312.1.2; 900 mm ADK), baluster and
bottom gaps < sphere, and :func:`guard_required` for a drop > 762 mm (30",
IRC R312.1.1).
"""

from __future__ import annotations

import math
from typing import Any, List, Literal

from cadbuildr.foundation import Assembly, make_anchor
from cadbuildr.foundation.library import Num, OneOf
from cadbuildr.architecture._library import assembly  # ids architecture.<sub>:<Class>

from ._place import Placer
from .errors import InvalidDimension
from .framing import FramingMember
from .interfaces import GuardFoot
from .standards import GUARD_CODE_NAMES, guard_code, lumber
from .units import length, preset

__all__ = ["Guard", "guard_required", "baluster_layout"]


def guard_required(drop: Any, code: str = "IRC R312") -> bool:
    """True when a walking surface ``drop`` above the floor / grade below needs a guard."""
    return length(drop, "drop") > guard_code(code).required_above + 1e-6


def baluster_layout(clear: float, baluster: float, max_gap: float) -> tuple:
    """(count, gap) of balusters across a ``clear`` opening so every gap
    (n + 1 of them) is <= ``max_gap``."""
    n = max(0, math.ceil((clear - max_gap) / (baluster + max_gap) - 1e-9))
    gap = (clear - n * baluster) / (n + 1)
    return n, gap


@assembly(
    category="Architecture/Guards",
    name="Guard",
    standard="IRC R312",
    configurations={
        'Loft guard 12 ft, 36"': preset(length="12'", height='36"'),
        'Deck guard 3 m, 42"': preset(length=3000, height='42"'),
        "UK ADK 2.4 m, 900": preset(length=2400, height=900, code="UK ADK"),
    },
)
class Guard(Assembly):
    """A post-and-baluster guard.

    Args:
        length: guard length (end post outside to end post outside).
        height: top of the cap rail above the walking surface.
        code: guard code (IRC R312 or UK ADK).
        post_spacing: maximum post spacing (centres).
        max_gap: target clear gap between balusters (below the code sphere).
        bottom_gap: clear gap under the bottom rail.
    """

    def __init__(
        self,
        length: Num(min=300, max=20000, unit="mm") = 3658,
        height: Num(min=600, max=1500, unit="mm") = 914.4,
        code: OneOf[GUARD_CODE_NAMES] = "IRC R312",
        post_spacing: Num(min=600, max=2500, unit="mm") = 1828.8,
        max_gap: Num(min=30, max=150, unit="mm") = 95.0,
        bottom_gap: Num(min=0, max=200, unit="mm") = 76.2,
    ):
        from .units import length as mm

        L, H = mm(length, "length"), mm(height, "height")
        ps, g_max, g_bot = (
            mm(post_spacing, "post_spacing"),
            float(max_gap),
            mm(bottom_gap, "bottom_gap"),
        )
        gc = guard_code(code)
        post, rail, bal, cap = (
            lumber("4x4"),
            lumber("2x4"),
            lumber("2x2"),
            lumber("2x6"),
        )
        pb = post.thickness  # 89
        cap_t = cap.thickness
        if H < g_bot + rail.thickness + rail.thickness + cap_t + 100:
            raise InvalidDimension(f"Guard: height {H:g} too low for the rails")
        bays = max(1, math.ceil((L - pb) / ps - 1e-9))
        pitch = (L - pb) / bays
        post_h = H - cap_t
        z_bot = g_bot  # bottom rail underside
        z_top = post_h - rail.thickness  # top rail underside (flat 2x4 under the cap)
        y_r = (pb - rail.depth) / 2  # rails centred on the posts
        P = Placer(self)
        posts: List[FramingMember] = []
        rails: List[Any] = []
        balusters: List[Any] = []
        gaps: List[float] = []
        p0 = FramingMember("4x4", post_h, "vertical", "post")
        P.ground(p0)
        posts.append(p0)
        for k in range(bays):
            x_l = k * pitch + pb  # bay clear start
            clear = pitch - pb
            br = FramingMember("2x4", clear, "flat", "bottom_rail")
            P.rest(
                br,
                (x_l, y_r, z_bot),
                posts[-1],
                (x_l, pb / 2, z_bot + rail.thickness / 2),
                "rail",
                normal=(1, 0, 0),
            )
            tr = FramingMember("2x4", clear, "flat", "top_rail")
            P.rest(
                tr,
                (x_l, y_r, z_top),
                posts[-1],
                (x_l, pb / 2, z_top + rail.thickness / 2),
                "rail",
                normal=(1, 0, 0),
            )
            n, gap = baluster_layout(clear, bal.thickness, g_max)
            gaps.append(gap)
            bh = z_top - (z_bot + rail.thickness)
            for i in range(n):
                xb = x_l + gap + i * (bal.thickness + gap)
                b = FramingMember("2x2", bh, "vertical", "baluster")
                yb = (pb - bal.depth) / 2
                P.rest(
                    b,
                    (xb, yb, z_bot + rail.thickness),
                    br,
                    (xb + bal.thickness / 2, pb / 2, z_bot + rail.thickness),
                    "baluster",
                )
                balusters.append(b)
            pk = FramingMember("4x4", post_h, "vertical", "post")
            x_p = (k + 1) * pitch
            P.rest(
                pk,
                (x_p, 0.0, 0.0),
                br,
                (x_p, pb / 2, z_bot + rail.thickness / 2),
                "post",
                normal=(1, 0, 0),
            )
            # the top rail's far end closes a loop on the next post
            P.rest(
                tr,
                P.where(tr),
                pk,
                (x_p, pb / 2, z_top + rail.thickness / 2),
                "rail",
                normal=(-1, 0, 0),
            )
            posts.append(pk)
            rails += [br, tr]
        capr = FramingMember("2x6", L, "flat", "cap_rail")
        yc = (pb - cap.depth) / 2
        P.rest(capr, (0.0, yc, post_h), p0, (pb / 2, pb / 2, post_h), "cap")
        foot = p0.add_anchor(
            make_anchor("foot", (0.0, 0.0, 0.0), z_axis=(0, 0, -1), x_axis=(1, 0, 0))
        )
        p0.add_interface(GuardFoot(length=round(L, 3)), foot)
        self.expose(p0.interface("foot"), "foot")
        object.__setattr__(self, "code", gc)
        object.__setattr__(self, "length", L)
        object.__setattr__(self, "height", H)
        object.__setattr__(self, "posts", posts)
        object.__setattr__(self, "balusters", balusters)
        object.__setattr__(self, "gaps", gaps)
        object.__setattr__(self, "bottom_gap", g_bot)

    def __checks__(self):
        from cadbuildr.foundation import issue

        gc = self.code
        out = []
        if self.height < gc.min_height - 1e-6:
            out.append(
                issue(
                    "error",
                    "architecture.guard_height",
                    f"guard {self.height:.0f} mm < {gc.min_height:.0f} mm ({gc.source})",
                    delta={"mm": gc.min_height - self.height},
                    fix="raise the guard",
                )
            )
        worst = max(self.gaps) if self.gaps else 0.0
        if worst >= gc.sphere - 1e-6:
            out.append(
                issue(
                    "error",
                    "architecture.guard_opening",
                    f"baluster gap {worst:.0f} mm passes the {gc.sphere:.0f} mm sphere ({gc.name})",
                    fix="add balusters",
                )
            )
        if self.bottom_gap >= gc.sphere - 1e-6:
            out.append(
                issue(
                    "error",
                    "architecture.guard_bottom_gap",
                    f"gap under the bottom rail {self.bottom_gap:.0f} mm passes the {gc.sphere:.0f} mm sphere",
                )
            )
        return out

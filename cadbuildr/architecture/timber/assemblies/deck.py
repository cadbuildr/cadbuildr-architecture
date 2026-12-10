"""A ledger-supported timber deck: CAD assembly + member-by-member checks.

Layout (mm, z up): the house wall is the plane ``y = 0``. A ledger runs
along X against it; joists span along +Y from the ledger to a glulam beam
at ``y = projection``; posts carry the beam down to ``z = 0``; optional
decking boards run along X on top of the joists. All parts are grounded
with anchors (:func:`ground_member`), no transforms.

:meth:`Deck.report` checks every member type with the screening checks of
:mod:`cadbuildr.architecture.timber.checks`: joists and beam with :func:`span_check`
(simply supported, FE cross-checked), the most loaded post with
:func:`stud_check` (axial only, pinned-pinned). Joists are taken as simply
supported between the ledger (joist hangers) and the beam centre line.
"""

from __future__ import annotations

import math

from cadbuildr.analysis import ground_member
from cadbuildr.foundation import Assembly, StringParameter
from cadbuildr.foundation.library import Num, OneOf
from cadbuildr.architecture._library import assembly  # ids architecture.<sub>:<Class>

from ..checks import SpanCheck, StudCheck, span_check, stud_check
from ..parts import DimensionalLumber, GlulamBeam
from ..standards import GLULAM_GRADES, LUMBER_SIZES, SOLID_GRADES, timber_grade
from .stud_wall import STUD_SPACINGS, stud_positions

__all__ = ["Deck", "DeckReport"]

BOARD_GAP = 5.0


def _named(part, name: str):
    part.name = StringParameter(value=name)
    return part


@assembly(
    category="Decks",
    name="Ledger deck",
    configurations={
        "12 x 10 ft, 2x8 @ 16 in": dict(
            length=3658, projection=3048, joist="2x8", spacing=406
        ),
        "4.8 x 3.6 m, 45x195 C24 @ 400": dict(
            length=4800, projection=3600, joist="45x195mm", spacing=400, grade="C24"
        ),
    },
)
class Deck(Assembly):
    """Ledger, joists at a spacing, a glulam beam on posts, decking boards.

    Args:
        length: deck length along the house (X).
        projection: deck depth away from the house (joist direction, Y).
        height: top of joists above grade.
        joist: joist and ledger lumber size.
        spacing: joist spacing on centre.
        grade: joist / ledger / post / decking grade.
        beam_width: glulam beam width.
        beam_depth: glulam beam depth.
        beam_grade: glulam grade.
        post: post lumber size.
        post_grade: post grade (6x6 / 6x8 under NDS use Table 4D values).
        max_post_spacing: largest beam span between posts.
        decking: add decking boards (1x6 flat, 5 mm gaps).
    """

    def __init__(
        self,
        length: Num(min=1200, max=12000, step=10) = 3658,
        projection: Num(min=900, max=6000, step=10) = 3048,
        height: Num(min=400, max=3000, step=10) = 900,
        joist: OneOf[LUMBER_SIZES] = "2x8",
        spacing: OneOf[STUD_SPACINGS] = 406,
        grade: OneOf[SOLID_GRADES] = "SPF No.2",
        beam_width: Num(min=60, max=240, step=5) = 115,
        beam_depth: Num(min=150, max=600, step=5) = 270,
        beam_grade: OneOf[GLULAM_GRADES] = "GL24h",
        post: OneOf[LUMBER_SIZES] = "6x6",
        post_grade: OneOf[SOLID_GRADES] = "DF-L No.2",
        max_post_spacing: Num(min=900, max=4000, step=10) = 2400,
        decking: bool = True,
    ):
        j = LUMBER_SIZES[joist]
        p = LUMBER_SIZES[post]
        jt, jd = j.thickness_mm, j.depth_mm
        if height <= jd + beam_depth + 100:
            raise ValueError(
                f"Deck: height {height} mm leaves no post below a {jd:.0f} mm joist on a {beam_depth} mm beam"
            )
        if projection <= beam_width + 100:
            raise ValueError(f"Deck: projection {projection} mm too short for the beam")
        self.length, self.projection, self.height = (
            float(length),
            float(projection),
            float(height),
        )
        self.spacing, self.grade, self.joist_size = float(spacing), grade, joist
        up = (0.0, 0.0, 1.0)
        zj = height - jd / 2

        self.ledger = _named(
            DimensionalLumber(size=joist, length=length, grade=grade), "ledger"
        )
        ground_member(
            self, self.ledger, (0.0, -jt / 2, zj), (length, -jt / 2, zj), depth=up
        )

        self.joists = []
        self.beam_y = projection - beam_width / 2
        for i, x in enumerate(stud_positions(length, spacing, jt)):
            jo = _named(
                DimensionalLumber(size=joist, length=projection, grade=grade),
                f"joist_{i}",
            )
            ground_member(self, jo, (x, 0.0, zj), (x, projection, zj), depth=up)
            self.joists.append(jo)

        zb = height - jd - beam_depth / 2
        self.beam = _named(
            GlulamBeam(
                width=beam_width, depth=beam_depth, length=length, grade=beam_grade
            ),
            "beam",
        )
        ground_member(
            self, self.beam, (0.0, self.beam_y, zb), (length, self.beam_y, zb), depth=up
        )

        n_spans = max(1, math.ceil((length - p.depth_mm) / max_post_spacing))
        xs = [
            p.depth_mm / 2 + k * (length - p.depth_mm) / n_spans
            for k in range(n_spans + 1)
        ]
        self.post_spacing = (length - p.depth_mm) / n_spans
        post_len = height - jd - beam_depth
        self.posts = []
        for i, x in enumerate(xs):
            po = _named(
                DimensionalLumber(size=post, length=post_len, grade=post_grade),
                f"post_{i}",
            )
            ground_member(
                self,
                po,
                (x, self.beam_y, 0.0),
                (x, self.beam_y, post_len),
                depth=(0.0, 1.0, 0.0),
            )
            self.posts.append(po)

        self.boards = []
        if decking:
            b = LUMBER_SIZES["1x6"]
            y = 0.0
            k = 0
            while y + b.depth_mm <= projection + 1e-6:
                yc = y + b.depth_mm / 2
                zc = height + b.thickness_mm / 2
                board = _named(
                    DimensionalLumber(size="1x6", length=length, grade=grade),
                    f"board_{k}",
                )
                # board lies flat: its depth (140) across Y, thickness up
                ground_member(
                    self, board, (0.0, yc, zc), (length, yc, zc), depth=(0.0, 1.0, 0.0)
                )
                self.boards.append(board)
                y += b.depth_mm + BOARD_GAP
                k += 1

    def report(self, dead_kpa: float = 0.5, live_kpa: float = 1.9) -> "DeckReport":
        """Screening checks of a typical joist, the beam and the worst post."""
        joist_span = self.beam_y  # ledger face to beam centre line
        joist = span_check(
            self.joists[len(self.joists) // 2],
            span=joist_span,
            spacing=self.spacing,
            dead_kpa=dead_kpa,
            live_kpa=live_kpa,
        )
        beam = span_check(
            self.beam,
            span=self.post_spacing,
            spacing=joist_span / 2,
            dead_kpa=dead_kpa,
            live_kpa=live_kpa,
        )
        # Interior post: beam span x half the joist span (continuous beam ignored).
        area = (self.post_spacing / 1000.0) * (joist_span / 2000.0)
        post = self.posts[len(self.posts) // 2]
        if timber_grade(post.grade)["standard"].startswith("NDS"):
            n = (dead_kpa + live_kpa) * 1e3 * area
        else:
            n = (1.35 * dead_kpa + 1.5 * live_kpa) * 1e3 * area
        post_c = stud_check(post, n, 0.0)
        return DeckReport(self, joist, beam, post_c)


class DeckReport:
    def __init__(self, deck: Deck, joist: SpanCheck, beam: SpanCheck, post: StudCheck):
        self.deck, self.joist, self.beam, self.post = deck, joist, beam, post

    @property
    def ok(self) -> bool:
        return self.joist.ok and self.beam.ok and self.post.ok

    def to_text(self) -> str:
        d = self.deck
        return "\n\n".join(
            [
                f"Deck {d.length:g} x {d.projection:g} mm, {d.joist_size} @ {d.spacing:g} mm, "
                f"{len(d.posts)} posts @ {d.post_spacing:.0f} mm",
                "JOIST\n" + self.joist.to_text(),
                "BEAM\n" + self.beam.to_text(),
                "POST\n" + self.post.to_text(),
                f"Deck overall: {'OK' if self.ok else 'NOT OK'}",
            ]
        )

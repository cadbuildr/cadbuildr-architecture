"""Layered walls with real layer thicknesses, framed cores, hosted openings and joins.

A :class:`Wall` is an assembly of its layers, outside to inside. Each sheet
layer (cladding, sheathing, gypsum board, masonry, insulation...) is a
:class:`WallLayerSlab` solid with every opening cut through it; a
``framing`` layer is a full :class:`~.framing.StudFrame` (studs, plates,
kings, jacks, headers, sills, cripples). Layers are joined face to face
(``LayerOuter`` -> ``LayerInner``); the outermost is grounded.

Wall frame (mm): X along the wall from its start, Y across it from the
exterior face (0) to the interior face (``thickness``), Z up from the wall
base. Walk a building's exterior walls counter-clockwise seen from above and
the interior is on the left (+Y) of each wall.

Openings: ``Opening(kind, x, size, sill=...)`` (``x`` = rough-opening left
edge from the wall start). The wall cuts the rough opening through every
layer, frames it in the stud layer, builds the :class:`~.openings.Door` /
:class:`~.openings.Window` with the wall's thickness, and connects it to
the ``RoughOpening`` interface (``opening_<k>``), so a hosted unit always
matches its hole.

Interfaces on the wall (exposed from its exterior layer):

* ``base`` (``WallBase``) - exterior start corner, onto a slab's ``WallSeat``;
* ``start`` / ``end`` (``WallEnd``) - the ends, on the centreline;
* ``wall.junction(x)`` (``WallFace``) - a point on the interior face where
  another wall's end butts in (L corner: ``x = length - other.thickness / 2``;
  T junction: anywhere between);
* ``top`` (``WallTop``) - the top plate's exterior edge, for roofs / decks;
* ``opening_<k>`` (``RoughOpening``) - each hosted opening.

Wall types (:data:`WALL_TYPES`), outside -> inside, Estimated thicknesses
are typical products: ``Exterior 2x4`` = wood siding 19 + OSB 7/16" (11.1,
PS 2) + 2x4 studs (89) + gypsum 1/2" (12.7, ASTM C1396); ``Exterior 2x6``
(140 studs); ``Interior 2x4`` = gypsum + 2x4 + gypsum; ``Masonry cavity
(EN)`` = clay facing brick 115 (EN 771-1, NF 240x115x71) + 40 air + 100
mineral wool + 175 AAC block (EN 771-4) + 15 gypsum plaster;
``CMU 8in`` = 194 mm block (ASTM C90 nominal 8").
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple, Union

from cadbuildr.foundation import Assembly, make_anchor
from cadbuildr.foundation.library import Num, OneOf
from cadbuildr.architecture._library import (
    assembly,
    part,
)  # ids architecture.<sub>:<Class>

from ._geom import ArchPart, rect
from .errors import InvalidDimension, OpeningError, UnknownSize
from .framing import FramedOpening, StudFrame, _take
from .interfaces import (
    LayerInner,
    LayerOuter,
    RoughOpening,
    WallBase,
    WallEnd,
    WallFace,
    WallTop,
)
from .openings import Door, Window
from .standards import FOOT, INCH, lumber
from .units import length, preset

__all__ = ["WallLayer", "WALL_TYPES", "WallLayerSlab", "Opening", "Wall", "wall_type"]

COLORS = {
    "siding": "#c8b79a",
    "osb": "#d9b874",
    "gypsum": "#eeeeea",
    "brick": "#a5523a",
    "aac": "#e6e2da",
    "mineral_wool": "#e8d36b",
    "plaster": "#f2efe8",
    "concrete": "#a8a8a4",
    "air": "#ffffff",
}


@dataclass(frozen=True)
class WallLayer:
    """One layer: ``name``, ``thickness`` (mm), ``material`` (a :data:`DENSITY`
    key), ``function`` (cladding / sheathing / structure / insulation /
    finish / cavity) and, for a stud layer, ``framing`` = the stud size."""

    name: str
    thickness: float
    material: str
    function: str = "finish"
    framing: Optional[str] = None

    @property
    def solid(self) -> bool:
        return self.material != "air" and self.framing is None


WALL_TYPES: Dict[str, List[WallLayer]] = {
    "Exterior 2x4": [
        WallLayer("wood siding", 19.0, "siding", "cladding"),
        WallLayer('OSB 7/16"', 11.1, "osb", "sheathing"),
        WallLayer("2x4 studs", 89.0, "spf", "structure", framing="2x4"),
        WallLayer('gypsum 1/2"', 12.7, "gypsum", "finish"),
    ],
    "Exterior 2x6": [
        WallLayer("wood siding", 19.0, "siding", "cladding"),
        WallLayer('OSB 7/16"', 11.1, "osb", "sheathing"),
        WallLayer("2x6 studs", 140.0, "spf", "structure", framing="2x6"),
        WallLayer('gypsum 1/2"', 12.7, "gypsum", "finish"),
    ],
    "Interior 2x4": [
        WallLayer('gypsum 1/2"', 12.7, "gypsum", "finish"),
        WallLayer("2x4 studs", 89.0, "spf", "structure", framing="2x4"),
        WallLayer('gypsum 1/2"', 12.7, "gypsum", "finish"),
    ],
    "Masonry cavity (EN)": [
        WallLayer("clay facing brick", 115.0, "brick", "cladding"),
        WallLayer("air cavity", 40.0, "air", "cavity"),
        WallLayer("mineral wool", 100.0, "mineral_wool", "insulation"),
        WallLayer("AAC block", 175.0, "aac", "structure"),
        WallLayer("gypsum plaster", 15.0, "plaster", "finish"),
    ],
    "CMU 8in": [
        WallLayer('CMU 8"', 194.0, "concrete", "structure"),
    ],
}
WALL_TYPE_NAMES = list(WALL_TYPES)


def wall_type(name: Union[str, Sequence[WallLayer]]) -> List[WallLayer]:
    if isinstance(name, str):
        if name not in WALL_TYPES:
            raise UnknownSize(
                f"unknown wall type {name!r}; one of {WALL_TYPE_NAMES} or a list of WallLayer"
            )
        return list(WALL_TYPES[name])
    layers = list(name)
    if not layers or not all(isinstance(l, WallLayer) for l in layers):
        raise InvalidDimension("wall layers: a non-empty list of WallLayer")
    for l in layers:
        if l.thickness <= 0:
            raise InvalidDimension(f"wall layer {l.name!r}: thickness must be > 0")
        if l.framing is not None and abs(lumber(l.framing).depth - l.thickness) > 0.5:
            raise InvalidDimension(
                f"wall layer {l.name!r}: a {l.framing} frame is {lumber(l.framing).depth:g} mm deep, "
                f"not {l.thickness:g}"
            )
    return layers


@part(category="Architecture/Walls", name="Wall layer")
class WallLayerSlab(ArchPart):
    """One sheet layer of a wall: a slab ``length`` x ``thickness`` x ``height``
    with the wall's rough openings cut through.

    Args:
        length: layer length along the wall.
        thickness: layer thickness.
        height: layer height.
        material: material key (siding, osb, gypsum, brick, aac, mineral_wool, plaster, concrete).
        holes: comma-separated ``x:z:w:h`` rectangles to cut (rough openings).
    """

    def __init__(
        self,
        length: Num(min=100, max=30000, unit="mm") = 3658,
        thickness: Num(min=1, max=600, unit="mm") = 12.7,
        height: Num(min=100, max=10000, unit="mm") = 2467,
        material: str = "gypsum",
        holes: str = "",
        label: str = "",
    ):
        L, t, H = float(length), float(thickness), float(height)
        self._arch_init(material, label or material)
        self.box_prism((0.0, 0.0, 0.0), (L, t, H))
        for x, z, w, h in _holes(holes):
            # cut 0.5 mm proud of both faces; the removed volume is the hole x thickness
            before = self.volume
            self.box_prism((x, -0.5, z), (x + w, t + 0.5, z + h), cut=True)
            object.__setattr__(self, "_arch_vol", before - w * h * t)
        a = self.add_anchor(
            make_anchor("outer", (0.0, 0.0, 0.0), z_axis=(0, -1, 0), x_axis=(1, 0, 0))
        )
        self.add_interface(LayerOuter(), a)
        b = self.add_anchor(
            make_anchor("inner", (0.0, t, 0.0), z_axis=(0, 1, 0), x_axis=(1, 0, 0))
        )
        self.add_interface(LayerInner(), b)
        object.__setattr__(self, "thickness", t)
        self._note(
            layer=label or material,
            thickness=t,
            area_m2=round((L * H - sum(w * h for *_, w, h in _holes(holes))) / 1e6, 3),
        )
        self.paint(COLORS.get(material, "#cccccc"))


def _holes(spec: Any) -> List[Tuple[float, float, float, float]]:
    if isinstance(spec, (list, tuple)):
        return [tuple(float(v) for v in h) for h in spec]  # type: ignore[misc]
    out = []
    for item in str(spec or "").split(","):
        if item.strip():
            x, z, w, h = (float(v) for v in item.split(":"))
            out.append((x, z, w, h))
    return out


@dataclass
class Opening:
    """A door or window hosted in a wall.

    ``x``: rough-opening left edge from the wall start; ``sill``: RO bottom
    above the wall base (windows); other keywords go to the unit
    (``handing``, ``operation``, ``open_angle``, ``egress``...)."""

    kind: str
    x: Any
    size: str
    sill: Any = 0.0
    header: Optional[str] = None
    options: Dict[str, Any] = field(default_factory=dict)

    def __init__(
        self,
        kind: str,
        x: Any,
        size: str,
        sill: Any = 0.0,
        header: Optional[str] = None,
        **options: Any,
    ):
        if kind not in ("door", "window"):
            raise OpeningError(f"Opening: kind must be door or window, not {kind!r}")
        self.kind, self.x, self.size, self.sill, self.header = (
            kind,
            x,
            size,
            sill,
            header,
        )
        self.options = options


def _parse_opening_spec(spec: str) -> List[Opening]:
    """``"door:2'0\\":3'0\\" x 6'8\\",window:6':3050@3'"`` -> openings (sizes are unit sizes)."""
    out = []
    for item in [s.strip() for s in str(spec or "").split(";") if s.strip()]:
        parts = item.split(":")
        if len(parts) < 3:
            raise OpeningError(f"opening {item!r}: expected kind:x:size[@sill]")
        kind, x, size = parts[0].strip(), parts[1].strip(), ":".join(parts[2:]).strip()
        sill: Any = 0.0
        if "@" in size:
            size, sill = size.split("@", 1)
        out.append(
            Opening(
                kind, x, size.strip(), sill.strip() if isinstance(sill, str) else sill
            )
        )
    return out


@assembly(
    category="Architecture/Walls",
    name="Layered wall",
    configurations={
        "Exterior 2x4, 12 ft, window": preset(
            wall_type="Exterior 2x4", length="12'", openings="window:4':3050@2'"
        ),
        "Exterior 2x6, door + window": preset(
            wall_type="Exterior 2x6",
            length="16'",
            openings="door:2':3'0\" x 6'8\";window:9':4040@3'",
        ),
        "Interior 2x4, door": preset(
            wall_type="Interior 2x4", length="10'", openings="door:3':2'8\" x 6'8\""
        ),
        "Masonry cavity (EN), 5 m": preset(
            wall_type="Masonry cavity (EN)",
            length=5000,
            height=2750,
            openings="window:1500:1260x1385@900",
        ),
    },
)
class Wall(Assembly):
    """A layered wall: real layers outside -> inside, a framed stud core, hosted doors and windows.

    Args:
        length: wall length.
        height: wall height (framed walls: to the top of the double top plate).
        wall_type: a :data:`WALL_TYPES` name (or pass ``layers=``).
        openings: ``kind:x:size[@sill]`` items separated by ``;``
            (``door:2':3'0" x 6'8";window:9':4040@3'``).
        spacing: stud spacing ('16" o.c.', '24" o.c.', '400 mm', '600 mm').
        exterior: exterior wall (headers per IRC R602.7(1), exterior doors).
        supports: what the wall carries (roof, 1 floor, 2 floors, nonbearing).
        building_width: building width for header sizing.
        framing: members (studs as solids) or none (the stud layer left out).

    Programmatic options: ``layers=[WallLayer(...)]`` (custom build-up) and
    ``opening_list=[Opening(...)]`` (instead of ``openings``).
    """

    def __init__(
        self,
        length: Num(min=300, max=30000, step=1, unit="mm") = 3658,
        height: Num(min=1000, max=10000, step=1, unit="mm") = 2467,
        wall_type: OneOf[WALL_TYPE_NAMES] = "Exterior 2x4",
        openings: str = "",
        spacing: str = '16" o.c.',
        exterior: Optional[bool] = None,
        supports: Literal["roof", "1 floor", "2 floors", "nonbearing"] = "roof",
        building_width: Num(min=1000, max=11000, unit="mm") = 24 * FOOT,
        framing: Literal["members", "none"] = "members",
        **options: Any,
    ):
        layers, opening_list = _take(options, "Wall", "layers", "opening_list")
        L = length_ = length_of(length, "length")
        H = length_of(height, "height")
        lay = wall_type_layers = wall_type_or(layers, wall_type)
        if exterior is None:
            exterior = not (
                isinstance(wall_type, str) and wall_type.startswith("Interior")
            )
        T = sum(l.thickness for l in lay)
        ops = (
            list(opening_list)
            if opening_list is not None
            else _parse_opening_spec(openings)
        )
        # --- resolve openings: build the units, get their rough openings ------
        units: List[Any] = []
        holes: List[Tuple[float, float, float, float]] = []
        framed: List[FramedOpening] = []
        # structure face (top plate / bearing line) and window plane
        frame_y0, y = 0.0, 0.0
        for l in lay:
            if l.function == "structure":
                frame_y0 = y
                break
            y += l.thickness
        clad = 0.0
        for l in lay:
            if l.function not in ("cladding", "cavity"):
                break
            clad += l.thickness
        for o in ops:
            x = length_of(o.x, "opening x")
            if o.kind == "door":
                unit = Door(
                    o.size, wall_thickness=T, exterior=bool(exterior), **o.options
                )
                sill = 0.0
            else:
                opts = dict(o.options)
                opts.setdefault("setback", round(min(clad, max(T - 98.0, 0.0)), 3))
                unit = Window(o.size, wall_thickness=T, **opts)
                sill = length_of(o.sill, "sill")
                object.__setattr__(unit, "sill_height", sill)
            w, h = unit.ro_width, unit.ro_height
            if x < 0 or x + w > L + 1e-6:
                raise OpeningError(
                    f"{o.kind} {o.size} at x={x:g}: runs past the wall (0..{L:g})"
                )
            if sill + h > H + 1e-6:
                raise OpeningError(
                    f"{o.kind} {o.size}: top {sill + h:g} above the wall height {H:g}"
                )
            for hx, hz, hw, hh in holes:
                if x < hx + hw - 1e-6 and x + w > hx + 1e-6:
                    raise OpeningError(
                        f"{o.kind} {o.size} at x={x:g} overlaps another opening"
                    )
            units.append((unit, x, sill))
            holes.append((x, sill, w, h))
            framed.append(FramedOpening(x, w, h, sill, o.kind, o.header))
        # --- layers -------------------------------------------------------------
        parts: List[Any] = []
        prev = None
        for i, l in enumerate(lay):
            if l.framing:
                if framing == "none":
                    prev_inner = None
                    part_ = None
                else:
                    part_ = StudFrame(
                        L,
                        H,
                        l.framing,
                        spacing,
                        exterior=bool(exterior),
                        supports=supports,
                        building_width=building_width,
                        opening_list=framed,
                    )
            elif l.material == "air":
                part_ = None
            else:
                part_ = WallLayerSlab(L, l.thickness, H, l.material, holes, l.name)
            if part_ is None:
                parts.append(None)
                continue
            if not any(p is not None for p in parts):
                # first solid layer: grounded at its depth in the wall
                ys = sum(x.thickness for x in lay[:i])
                self.ground(part_, at=[0.0, ys, 0.0])
                object.__setattr__(self, "_ground_y", ys)
                ground_part = part_
            else:
                ys = sum(x.thickness for x in lay[:i])
                prev_i = max(k for k, p in enumerate(parts) if p is not None)
                prev_p = parts[prev_i]
                gap = ys - sum(x.thickness for x in lay[: prev_i + 1])
                if gap > 1e-6:
                    # an air cavity / omitted frame between: bridge it with a spacer anchor
                    n = len(prev_p.anchors)
                    pa = prev_p.add_anchor(
                        make_anchor(
                            f"inner_gap_{n}",
                            (0.0, lay[prev_i].thickness + gap, 0.0),
                            z_axis=(0, 1, 0),
                            x_axis=(1, 0, 0),
                        )
                    )
                    prev_p.add_interface(LayerInner(), pa)
                    self.connect(
                        part_.interface("outer"), prev_p.interface(pa.name.value)
                    )
                else:
                    self.connect(part_.interface("outer"), prev_p.interface("inner"))
            parts.append(part_)
        solid = [p for p in parts if p is not None]
        if not solid:
            raise InvalidDimension("Wall: no solid layer to build")
        g = solid[0]
        gy = self.__dict__["_ground_y"]
        object.__setattr__(self, "_carrier", g)
        object.__setattr__(self, "layer_parts", parts)
        object.__setattr__(self, "layers", lay)
        object.__setattr__(self, "length", L)
        object.__setattr__(self, "height", H)
        object.__setattr__(self, "thickness", T)
        object.__setattr__(self, "exterior", bool(exterior))
        object.__setattr__(
            self, "wall_type", wall_type if isinstance(wall_type, str) else "custom"
        )
        object.__setattr__(self, "frame_y0", frame_y0)
        object.__setattr__(self, "units", [u for u, _, _ in units])
        object.__setattr__(self, "_junctions", 0)
        frame = next((p for p in parts if isinstance(p, StudFrame)), None)
        object.__setattr__(self, "stud_frame", frame)

        def on_carrier(name: str, pos, iface, **kw):
            p = [pos[0], pos[1] - gy, pos[2]]
            a = g.add_anchor(make_anchor(name, p, **kw))
            g.add_interface(iface, a)
            return self.expose(g.interface(name), name)

        on_carrier(
            "base",
            (0.0, 0.0, 0.0),
            WallBase(thickness=round(T, 3)),
            z_axis=(0, 0, -1),
            x_axis=(1, 0, 0),
        )
        on_carrier(
            "start",
            (0.0, T / 2, 0.0),
            WallEnd(thickness=round(T, 3)),
            z_axis=(-1, 0, 0),
            x_axis=(0, 0, 1),
        )
        on_carrier(
            "end",
            (L, T / 2, 0.0),
            WallEnd(thickness=round(T, 3)),
            z_axis=(1, 0, 0),
            x_axis=(0, 0, 1),
        )
        on_carrier(
            "top",
            (0.0, frame_y0, H),
            WallTop(thickness=round(T, 3)),
            z_axis=(0, 0, 1),
            x_axis=(1, 0, 0),
        )
        for k, ((unit, x, sill), (_, _, w, h)) in enumerate(zip(units, holes)):
            name_ = f"opening_{k}"
            on_carrier(
                name_,
                (x, 0.0, sill),
                RoughOpening(width=round(w, 3), height=round(h, 3), kind=unit.kind),
                z_axis=(0, -1, 0),
                x_axis=(1, 0, 0),
            )
            self.connect(unit.interface("rough_opening"), g.interface(name_))

    # -- joins ---------------------------------------------------------------- #
    def junction(
        self,
        x: Any,
        side: Literal["interior", "exterior"] = "interior",
        name: Optional[str] = None,
    ) -> Any:
        """A ``WallFace`` interface on the ``side`` face at ``x`` along the wall,
        where another wall's end butts in (L corner: ``x = length - other.thickness / 2``;
        T junction: anywhere between). Add junctions **before** the wall is placed
        (they are anchors of the placed sub-assembly). Returns the exposed interface."""
        xv = length_of(x, "junction x")
        if not (0.0 <= xv <= self.length + 1e-6):
            raise OpeningError(
                f"junction at x={xv:g} is off the wall (0..{self.length:g})"
            )
        if side not in ("interior", "exterior"):
            raise OpeningError(f"junction side {side!r} not interior / exterior")
        k = self.__dict__["_junctions"]
        object.__setattr__(self, "_junctions", k + 1)
        name = name or f"junction_{k}"
        g = self.__dict__["_carrier"]
        gy = self.__dict__["_ground_y"]
        if side == "interior":
            pos, z = (xv, self.thickness - gy, 0.0), (0, 1, 0)
        else:
            pos, z = (xv, -gy, 0.0), (0, -1, 0)
        a = g.add_anchor(make_anchor(name, pos, z_axis=z, x_axis=(0, 0, 1)))
        g.add_interface(WallFace(thickness=round(self.thickness, 3)), a)
        return self.expose(g.interface(name), name)

    # -- reports -------------------------------------------------------------- #
    def layer_report(self) -> List[Dict[str, Any]]:
        out = []
        for l, p in zip(self.layers, self.layer_parts):
            out.append(
                {
                    "layer": l.name,
                    "thickness_mm": l.thickness,
                    "material": l.material,
                    "function": l.function,
                    "volume_m3": (
                        round(
                            (p.lumber_volume if isinstance(p, StudFrame) else p.volume)
                            / 1e9,
                            4,
                        )
                        if p is not None
                        else 0.0
                    ),
                }
            )
        return out

    def opening_area(self) -> float:
        return sum(u.ro_width * u.ro_height for u in self.units)

    def area(self) -> float:
        """Gross elevation area minus openings, mm²."""
        return self.length * self.height - self.opening_area()


def length_of(v: Any, name: str) -> float:
    return length(v, name)


def wall_type_or(layers: Optional[Sequence[WallLayer]], name: Any) -> List[WallLayer]:
    return wall_type(layers if layers is not None else name)

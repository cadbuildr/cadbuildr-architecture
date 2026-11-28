"""Rooms and floor plans: areas, volumes and the IRC room / egress checks.

A :class:`Room` is a plan polygon (clear, wall face to wall face) at a floor
elevation with a ceiling: a flat height, or any function ``ceiling(x, y)``
(a vaulted or sloped ceiling under rafters). It reports area, perimeter,
volume, the area that counts toward IRC R304 (ceiling >= 5 ft, R304.3) and
checks:

* habitable rooms (living, bedroom, loft, dining): >= 70 sq ft = 6.5 m²
  (R304.1) and >= 7 ft = 2134 mm in each plan direction (R304.2; kitchens
  exempt);
* ceiling >= 7 ft over the room, or over >= 50 % of the required area for a
  sloped ceiling (R305.1, exception 1); bathrooms 6'8";
* sleeping rooms (bedroom, loft used for sleeping) need an emergency
  escape opening: an egress window that passes IRC R310.2 or an exterior
  door (R310.1).

A :class:`FloorPlan` gathers rooms and gives the schedule (per-room and
total area / volume in m² and ft²) and every room's issues.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union

from .errors import LayoutError
from .standards import EGRESS, ROOM_MIN
from .units import FOOT, INCH, length, m2, sqft

__all__ = ["Room", "FloorPlan", "gable_ceiling"]

HABITABLE = ("living", "bedroom", "loft", "dining", "kitchen", "office")
SLEEPING = ("bedroom", "sleeping loft")


def gable_ceiling(
    eave_y0: float,
    eave_y1: float,
    z_eave: float,
    tan: float,
    floor: float = 0.0,
    cap: Optional[float] = None,
) -> Callable[[float, float], float]:
    """Ceiling height above a floor at ``floor`` under a gable whose underside
    rises from ``z_eave`` at the lines y = ``eave_y0`` / ``eave_y1`` at slope
    ``tan``; ``cap`` = a flat collar / ceiling height limit."""

    def h(x: float, y: float) -> float:
        dist = min(y - eave_y0, eave_y1 - y)
        z = z_eave + dist * tan - floor
        return min(z, cap) if cap is not None else z

    return h


def _point_in(poly: Sequence[Tuple[float, float]], x: float, y: float) -> bool:
    inside = False
    n = len(poly)
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        if (y0 > y) != (y1 > y):
            xc = x0 + (y - y0) * (x1 - x0) / (y1 - y0)
            if x < xc:
                inside = not inside
    return inside


@dataclass
class Room:
    """A room: ``name``, ``use``, plan ``outline`` (clear), floor ``elevation``
    and ``ceiling`` (a height or ``f(x, y)``); ``windows`` / ``doors`` it has."""

    name: str
    outline: List[Tuple[float, float]]
    use: str = "living"
    elevation: float = 0.0
    ceiling: Union[float, Callable[[float, float], float]] = 2438.4
    windows: List[Any] = field(default_factory=list)
    doors: List[Any] = field(default_factory=list)

    @classmethod
    def rect(cls, name: str, x0: Any, y0: Any, x1: Any, y1: Any, **kw: Any) -> "Room":
        a, b, c, d = (length(v, "room corner") for v in (x0, y0, x1, y1))
        if c <= a or d <= b:
            raise LayoutError(f"room {name!r}: empty rectangle")
        return cls(name, [(a, b), (c, b), (c, d), (a, d)], **kw)

    def __post_init__(self) -> None:
        self.outline = [(length(x, "x"), length(y, "y")) for x, y in self.outline]
        if len(self.outline) < 3:
            raise LayoutError(f"room {self.name!r}: outline needs >= 3 points")
        if not callable(self.ceiling):
            self.ceiling = length(self.ceiling, "ceiling")

    # -- geometry --------------------------------------------------------- #
    @property
    def area(self) -> float:
        """Floor area, mm²."""
        a = 0.0
        pts = self.outline
        for i in range(len(pts)):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % len(pts)]
            a += x0 * y1 - x1 * y0
        return abs(a) / 2.0

    @property
    def perimeter(self) -> float:
        pts = self.outline
        return sum(math.dist(pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts)))

    @property
    def bbox(self) -> Tuple[float, float, float, float]:
        xs, ys = [p[0] for p in self.outline], [p[1] for p in self.outline]
        return min(xs), min(ys), max(xs), max(ys)

    @property
    def min_dimension(self) -> float:
        x0, y0, x1, y1 = self.bbox
        return min(x1 - x0, y1 - y0)

    def _samples(self, step: float = 50.0):
        x0, y0, x1, y1 = self.bbox
        nx, ny = max(1, int(math.ceil((x1 - x0) / step))), max(
            1, int(math.ceil((y1 - y0) / step))
        )
        dx, dy = (x1 - x0) / nx, (y1 - y0) / ny
        for i in range(nx):
            for j in range(ny):
                x, y = x0 + (i + 0.5) * dx, y0 + (j + 0.5) * dy
                if _point_in(self.outline, x, y):
                    yield x, y, dx * dy

    def height_at(self, x: float, y: float) -> float:
        return (
            float(self.ceiling(x, y)) if callable(self.ceiling) else float(self.ceiling)
        )

    @property
    def volume(self) -> float:
        """Air volume, mm³ (exact for a flat ceiling, 50 mm sampling otherwise)."""
        if not callable(self.ceiling):
            return self.area * float(self.ceiling)
        return sum(max(self.height_at(x, y), 0.0) * a for x, y, a in self._samples())

    def area_with_ceiling(self, min_height: float) -> float:
        """Floor area whose ceiling is at least ``min_height``, mm²."""
        if not callable(self.ceiling):
            return self.area if self.ceiling >= min_height - 1e-6 else 0.0
        return sum(
            a
            for x, y, a in self._samples()
            if self.height_at(x, y) >= min_height - 1e-6
        )

    @property
    def counted_area(self) -> float:
        """Area counting toward R304 (ceiling >= 5 ft, R304.3)."""
        return self.area_with_ceiling(5 * FOOT)

    # -- checks ----------------------------------------------------------- #
    def has_egress(self) -> bool:
        for w in self.windows:
            if getattr(w, "operation", None) is None:
                continue
            wd, ht, ar = w.net_clear_opening()
            sill = getattr(w, "sill_height", None)
            clear_sill = (sill or 0.0) + w.unit_frame.sight[1]
            if (
                ar >= EGRESS["min_area"] - 1e-6
                and wd >= EGRESS["min_width"] - 1e-6
                and ht >= EGRESS["min_height"] - 1e-6
                and clear_sill <= EGRESS["max_sill"] + 1e-6
            ):
                return True
        return any(getattr(d, "exterior", False) for d in self.doors)

    def issues(self) -> List[Dict[str, Any]]:
        from cadbuildr.foundation import issue

        out = []
        tag = f"room {self.name!r}"
        if self.use in HABITABLE and self.use != "kitchen":
            if self.counted_area < ROOM_MIN["habitable_area"] - 1e-6:
                out.append(
                    issue(
                        "error",
                        "architecture.room_area",
                        f"{tag}: {m2(self.counted_area):.2f} m² counted (ceiling >= 5 ft) < 6.5 m² "
                        "(70 sq ft, IRC R304.1 / R304.3)",
                        components=[self.name],
                    )
                )
            if self.min_dimension < ROOM_MIN["habitable_dimension"] - 1e-6:
                out.append(
                    issue(
                        "error",
                        "architecture.room_dimension",
                        f"{tag}: {self.min_dimension:.0f} mm < 2134 mm (7 ft) in one direction (IRC R304.2)",
                        components=[self.name],
                    )
                )
        need_h = (
            6 * FOOT + 8 * INCH if self.use == "bath" else ROOM_MIN["ceiling_height"]
        )
        if self.use in HABITABLE or self.use == "bath":
            if callable(self.ceiling):
                req = max(ROOM_MIN["habitable_area"], 0.0)
                if self.area_with_ceiling(need_h) < 0.5 * req - 1e-6:
                    out.append(
                        issue(
                            "error",
                            "architecture.ceiling_height",
                            f"{tag}: less than 50% of the required area has a {need_h:.0f} mm ceiling "
                            "(IRC R305.1 exception 1)",
                            components=[self.name],
                        )
                    )
            elif self.ceiling < need_h - 1e-6:
                out.append(
                    issue(
                        "error",
                        "architecture.ceiling_height",
                        f"{tag}: ceiling {self.ceiling:.0f} mm < {need_h:.0f} mm (IRC R305.1)",
                        components=[self.name],
                    )
                )
        if self.use in SLEEPING and not self.has_egress():
            out.append(
                issue(
                    "error",
                    "architecture.egress_missing",
                    f"{tag}: sleeping room without an emergency escape opening (IRC R310.1)",
                    components=[self.name],
                    fix='add an egress casement (net clear >= 0.53 m², sill <= 44")',
                )
            )
        return out

    def summary(self) -> Dict[str, Any]:
        return {
            "room": self.name,
            "use": self.use,
            "area_m2": round(m2(self.area), 2),
            "area_ft2": round(sqft(self.area), 1),
            "counted_area_m2": round(m2(self.counted_area), 2),
            "perimeter_m": round(self.perimeter / 1000.0, 2),
            "volume_m3": round(self.volume / 1e9, 2),
            "elevation_mm": round(self.elevation, 1),
        }


@dataclass
class FloorPlan:
    """Rooms of a building: the room schedule and every room's checks."""

    rooms: List[Room] = field(default_factory=list)

    def add(self, room: Room) -> Room:
        if any(r.name == room.name for r in self.rooms):
            raise LayoutError(f"room name {room.name!r} used twice")
        self.rooms.append(room)
        return room

    def __getitem__(self, name: str) -> Room:
        for r in self.rooms:
            if r.name == name:
                return r
        raise LayoutError(f"no room {name!r} (rooms: {[r.name for r in self.rooms]})")

    @property
    def area(self) -> float:
        return sum(r.area for r in self.rooms)

    @property
    def volume(self) -> float:
        return sum(r.volume for r in self.rooms)

    def schedule(self) -> Dict[str, Any]:
        rows = [r.summary() for r in self.rooms]
        return {
            "rooms": rows,
            "total_area_m2": round(m2(self.area), 2),
            "total_area_ft2": round(sqft(self.area), 1),
            "total_volume_m3": round(self.volume / 1e9, 2),
        }

    def issues(self) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for r in self.rooms:
            out += r.issues()
        return out

"""Named errors. Each message says what was wrong and how to fix it.

Code *checks* (riser too tall, guard too low) are not errors: they are
``__checks__`` issues, so a non-compliant design still builds and the
viewer's Check panel lists what to change. Errors are for inputs that
cannot be built at all.
"""

from __future__ import annotations

__all__ = [
    "ArchitectureError",
    "InvalidDimension",
    "UnknownSize",
    "UnknownCode",
    "OpeningError",
    "HeaderSizingError",
    "StairGeometryError",
    "RoofGeometryError",
    "GridError",
    "LayoutError",
]


class ArchitectureError(ValueError):
    """Base of every error this library raises."""


class InvalidDimension(ArchitectureError):
    """A length / pitch / count that cannot be read or is out of range."""


class UnknownSize(ArchitectureError, KeyError):
    """A named size (lumber, door, window, section, wall type) not in the tables."""

    def __str__(self) -> str:  # KeyError would quote the message
        return str(self.args[0]) if self.args else ""


class UnknownCode(ArchitectureError, KeyError):
    """A building-code option (``code="..."``) the library does not encode."""

    def __str__(self) -> str:
        return str(self.args[0]) if self.args else ""


class OpeningError(ArchitectureError):
    """An opening that does not fit its wall (past an end, above the top, overlapping another)."""


class HeaderSizingError(ArchitectureError):
    """No prescriptive header in the IRC table spans the opening."""


class StairGeometryError(ArchitectureError):
    """A stair that cannot be laid out (no rise, no room for a landing...)."""


class RoofGeometryError(ArchitectureError):
    """A roof that cannot be framed with the given span / pitch / members."""


class GridError(ArchitectureError):
    """An unknown grid axis or level, or a malformed grid."""


class LayoutError(ArchitectureError):
    """Rooms / walls / openings that do not fit together in a floor plan."""

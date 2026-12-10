"""``part`` / ``assembly`` for the sub-libraries ``construction``, ``timber``
and ``steel``: each item gets the id ``architecture.<sub>:<ClassName>``.

Foundation derives an item id from the ``cadbuildr.libraries`` entry point
that covers its module. Those entry points exist in an installed wheel, but
not when the package is loaded without being installed, where every module here would
fall back to ``architecture`` and the 0.1.0 ``Door`` / ``Window`` / ``Stair``
would collide with the building-level ones. An explicit id is the same
everywhere.
"""

from __future__ import annotations

from typing import Any

from cadbuildr.foundation.library import assembly as _assembly
from cadbuildr.foundation.library import part as _part


def _scoped(decorator: Any) -> Any:
    def wrapper(_cls: Any = None, **kwargs: Any) -> Any:
        def apply(cls: Any) -> Any:
            sub = cls.__module__.split(".")[2]  # cadbuildr.architecture.<sub>...
            kwargs.setdefault("id", f"architecture.{sub}:{cls.__name__}")
            return decorator(**kwargs)(cls)

        return apply(_cls) if _cls is not None else apply

    return wrapper


part = _scoped(_part)
assembly = _scoped(_assembly)

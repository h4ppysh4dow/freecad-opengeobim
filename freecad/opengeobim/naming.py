# SPDX-License-Identifier: LGPL-2.1-or-later
"""Names for FreeCAD objects and properties derived from CityGML names.

Pure Python (no FreeCAD import) so that the rules are unit-testable.

FreeCAD property and object names must be ASCII identifiers. CityGML attribute
names are arbitrary strings (``Fläche``, ``DatenquelleDachhoehe``, ``a-b``).
The original name is never lost: callers keep it in the property documentation.
"""
from __future__ import annotations

from typing import Iterable, Set

_TRANSLIT = {
    "ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss",
}

# Property names that exist on the FreeCAD objects this add-on creates
# (App::DocumentObjectGroup, Part::Feature, App::FeaturePython). A CityGML
# attribute with one of these names must not overwrite the built-in property.
RESERVED = frozenset((
    "Label", "Label2", "Name", "Group", "Shape", "Placement", "Visibility",
    "ExpressionEngine", "Proxy", "Content", "Document", "FullName", "ID",
    "InList", "OutList", "Parents", "State", "TypeId", "ViewObject",
    "MemoryUsage", "Module", "PropertiesList", "MustExecute", "Removing",
    "NoTouch", "OldLabel", "Material", "ShapeMaterial",
))


def identifier(text: str, fallback: str = "x") -> str:
    """ASCII identifier: transliterate umlauts, replace everything else by ``_``."""
    out = []
    for ch in text:
        if ch in _TRANSLIT:
            out.append(_TRANSLIT[ch])
        elif ch.isascii() and (ch.isalnum() or ch == "_"):
            out.append(ch)
        else:
            out.append("_")
    name = "".join(out).strip("_")
    if not name:
        name = fallback
    if name[0].isdigit():
        name = "_" + name
    return name


def property_name(text: str, prefix: str = "") -> str:
    """Property name: identifier with an upper-case first letter.

    FreeCAD's property editor splits camel case into words, so
    ``measuredHeight`` is shown as "Measured Height".
    """
    name = identifier(text)
    if name[0] != "_":
        name = name[0].upper() + name[1:]
    return prefix + name


class UniqueNames:
    """Hands out names that are unique within one object and not reserved."""

    def __init__(self, taken: Iterable[str] = RESERVED) -> None:
        self._taken: Set[str] = set(taken)

    def claim(self, name: str) -> str:
        candidate, n = name, 1
        while candidate in self._taken:
            n += 1
            candidate = "%s_%d" % (name, n)
        self._taken.add(candidate)
        return candidate

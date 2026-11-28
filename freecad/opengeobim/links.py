# SPDX-License-Identifier: LGPL-2.1-or-later
"""Find the place in the CityGML standard that documents a document object."""
from __future__ import annotations

from typing import Optional, Tuple

from .citygml import docs


def model_root(obj) -> Optional[object]:
    """Root group of the import that ``obj`` belongs to (carries ``CityGMLVersion``)."""
    seen = set()
    todo = [obj]
    while todo:
        current = todo.pop()
        if current.Name in seen:
            continue
        seen.add(current.Name)
        if "CityGMLVersion" in current.PropertiesList:
            return current
        todo.extend(current.InList)
    return None


def citygml_class(obj) -> Optional[Tuple[str, str]]:
    """(module prefix, class name) of an imported object, or ``None``."""
    props = obj.PropertiesList
    for name in ("FeatureType", "SurfaceType"):
        if name in props:
            module, _, type_name = getattr(obj, name).rpartition(":")
            return module, type_name
    if "TransitionType" in props:
        return "vers", "VersionTransition"
    if "Members" in props or "ActiveVersion" in props:
        return "vers", "Version"
    if "CityGMLVersion" in props:
        return "core", "CityModel"
    return None


def specification_url(obj) -> Optional[str]:
    """Address of the standard's entry for ``obj``; ``None`` for foreign objects."""
    cls = citygml_class(obj)
    root = model_root(obj)
    if cls is None or root is None:
        return None
    return docs.specification_url(root.CityGMLVersion, cls[0], cls[1])

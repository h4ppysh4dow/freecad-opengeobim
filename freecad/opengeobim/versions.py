# SPDX-License-Identifier: LGPL-2.1-or-later
"""Show one CityGML 3.0 version of a model at a time.

A version lists its member features. Showing a version makes its members
visible and hides the members of all other versions of the same model;
features that belong to no version are left alone. Features shared by several
versions exist once and are simply members of each.
"""
from __future__ import annotations

from typing import List, Optional

HOLDER_MARKER = "ActiveVersion"
ALL_VERSIONS = ""


def holders(doc) -> List[object]:
    """The "Versions" groups of a document (one per imported file with versions)."""
    return [o for o in doc.Objects if HOLDER_MARKER in o.PropertiesList]


def versions_of(holder) -> List[object]:
    return [o for o in holder.Group if "Members" in o.PropertiesList]


def holder_of(version) -> Optional[object]:
    for parent in version.InList:
        if HOLDER_MARKER in parent.PropertiesList:
            return parent
    return None


def _set_visible(obj, visible: bool) -> None:
    """Feature group and everything below it; default-hidden shapes stay hidden."""
    obj.Visibility = visible
    for child in getattr(obj, "Group", ()):
        if visible and getattr(child, "HiddenByDefault", False):
            child.Visibility = False
        else:
            _set_visible(child, visible)


def show(holder, version=None) -> None:
    """Show ``version`` of ``holder``; ``None`` shows the members of all versions."""
    all_versions = versions_of(holder)
    chosen = {m.Name for m in version.Members} if version is not None else None
    seen = set()
    for v in all_versions:
        for member in v.Members:
            if member.Name in seen:
                continue
            seen.add(member.Name)
            _set_visible(member, chosen is None or member.Name in chosen)
    holder.ActiveVersion = ALL_VERSIONS if version is None else version.GmlId

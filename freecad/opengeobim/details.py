# SPDX-License-Identifier: LGPL-2.1-or-later
"""Load the full semantic model of single city objects into an overview.

An overview shows a file as a few meshes. ``load_details`` reads chosen city
objects again from the source file (through the index, only their part of the
file), builds them as CAD objects with all attributes below a "Details" group,
and removes their facets from the overview meshes so nothing is drawn twice.
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional

import FreeCAD

from . import fc_overview
from .citygml.index import Index, open_if_current
from .fc_document import INDEX_PROPERTY, ModelBuilder
from .scene import Options, PlanStats, plan_group

DETAILS_MARKER = "LoadedDetails"


class DetailsError(Exception):
    """Details cannot be loaded; the message says why in plain words."""


def open_index(root) -> Index:
    if INDEX_PROPERTY not in root.PropertiesList:
        raise DetailsError("This model was imported completely; there is nothing to load.")
    index = open_if_current(getattr(root, INDEX_PROPERTY), root.SourceFile)
    if index is None:
        raise DetailsError(
            "The source file %s was moved or changed since the import (or its index was "
            "deleted). Import the file again." % root.SourceFile)
    return index


def details_group(root, create: bool = True):
    for obj in root.Group:
        if DETAILS_MARKER in obj.PropertiesList:
            return obj
    if not create:
        return None
    group = root.Document.addObject("App::DocumentObjectGroup", "Details")
    group.Label = "Details"
    group.addProperty("App::PropertyStringList", DETAILS_MARKER, "Overview",
                      "gml:id of the city objects loaded with all details")
    group.setEditorMode(DETAILS_MARKER, ["ReadOnly"])
    root.addObject(group)
    return group


def loaded(root) -> List[str]:
    group = details_group(root, create=False)
    return list(getattr(group, DETAILS_MARKER)) if group is not None else []


def load_details(root, tops: Iterable[str], options: Optional[Options] = None) -> List[object]:
    """Build the city objects ``tops`` (gml:id of top-level objects) of the model ``root``.

    Returns the created feature groups. Objects that are already loaded are skipped.
    """
    already = set(loaded(root))
    wanted = [t for t in dict.fromkeys(tops) if t and t not in already]
    if not wanted:
        return []
    index = open_index(root)
    try:
        groups = index.read_members(wanted)
        findings: Dict[str, Dict[str, List[str]]] = {}
        for top in groups:
            by_feature: Dict[str, List[str]] = {}
            for part in index.parts(top):
                messages = [f["message"] for f in index.findings(part["gml_id"])]
                if messages:
                    by_feature[part["gml_id"]] = messages
            findings[top] = by_feature
    finally:
        index.close()

    builder = ModelBuilder.for_root(root)
    target = details_group(root)
    stats = PlanStats()
    created = []
    for top in wanted:
        group = groups.get(top)
        if group is None:
            continue
        for node in plan_group(group, builder.origin, options or Options(), stats):
            builder.add(node, parent=target, findings=findings.get(top))
            created.append(root.Document.getObject(builder.objects[node.feature_id]))
    done = [t for t in wanted if t in groups]
    setattr(target, DETAILS_MARKER, loaded(root) + done)
    for obj in root.Group:
        if fc_overview.is_overview(obj):
            fc_overview.remove_features(obj, done)
    root.Document.recompute()
    return created


def picked_features(selection, direction) -> Dict[str, List[str]]:
    """Root group name -> top-level gml:ids for the picked points of a GUI selection.

    ``selection`` is ``FreeCADGui.Selection.getSelectionEx()``, ``direction`` the viewing
    direction of the 3D view the points were picked in.
    """
    from .links import model_root
    out: Dict[str, List[str]] = {}
    for item in selection:
        obj = item.Object
        if not fc_overview.is_overview(obj):
            continue
        root = model_root(obj)
        if root is None:
            continue
        for point in item.PickedPoints:
            gml_id = fc_overview.feature_at_point(obj, (point.x, point.y, point.z), direction)
            if gml_id and gml_id not in out.setdefault(root.Name, []):
                out[root.Name].append(gml_id)
    return out

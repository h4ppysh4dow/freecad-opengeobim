# SPDX-License-Identifier: LGPL-2.1-or-later
"""Load the full semantic model of single city objects into an overview.

An overview shows a file as a few meshes. ``load_details`` reads chosen city
objects again from the source file (through the index, only their part of the
file), builds them as CAD objects with all attributes below a "Details" group,
and removes their facets from the overview meshes so nothing is drawn twice.
"""
from __future__ import annotations

import os
from typing import Dict, Iterable, List, Optional

import FreeCAD

from . import fc_overview
from .citygml.index import Index, build_index, open_if_current
from .fc_document import INDEX_PROPERTY, INDEX_STAMP_PROPERTY, MEMBERS_PROPERTY, ModelBuilder
from .scene import Options, PlanStats, plan_group

DETAILS_MARKER = "LoadedDetails"


class DetailsError(Exception):
    """Details cannot be loaded; the message says why in plain words."""


def is_overview_model(root) -> bool:
    return any(fc_overview.is_overview(o) for o in root.Group)


def open_index(root) -> Index:
    """The index of the model ``root``; it is created first if the model has none yet
    (models imported completely as CAD objects)."""
    from .importer import check_settings_from_preferences, index_path
    if INDEX_PROPERTY not in root.PropertiesList:
        source = root.SourceFile
        if not os.path.isfile(source):
            raise DetailsError("The source file %s is no longer there." % source)
        path = index_path(source)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        index = build_index(source, path, check_settings_from_preferences())
        ModelBuilder.for_root(root).set_index_file(path, index.stamp())
        return index
    index = open_if_current(getattr(root, INDEX_PROPERTY), root.SourceFile)
    # The index is shared by all documents that imported the file. If the file was replaced
    # and imported again elsewhere, the index is current but describes another state than
    # the model in this document.
    if index is not None and index.stamp() != getattr(root, INDEX_STAMP_PROPERTY, None):
        index.close()
        index = None
    if index is None:
        raise DetailsError(
            "The source file %s was moved or changed since the import (or its index was "
            "deleted). Import the file again." % root.SourceFile)
    return index


def members(root) -> Optional[set]:
    """Top-level gml:ids this model contains, or ``None`` if it contains its whole file.

    A model stops being its whole file when buildings are extracted into a set: the set
    holds exactly the extracted ones, the tile they came from the rest."""
    if MEMBERS_PROPERTY not in root.PropertiesList:
        return None
    return set(getattr(root, MEMBERS_PROPERTY))


def model_features(root, index, limit: Optional[int] = None, **filters):
    """``index.features(**filters)`` restricted to what the model ``root`` contains;
    returns (rows up to ``limit``, total number)."""
    own = members(root)
    if own is None:
        return list(index.features(limit=limit, **filters)), index.count_features(**filters)
    rows = [r for r in index.features(**filters) if r["top"] in own]
    return (rows if limit is None else rows[:limit]), len(rows)


def find_object(root, gml_id: str):
    """Document object of the feature ``gml_id`` in the model ``root``, or ``None``."""
    todo = list(root.Group)
    while todo:
        obj = todo.pop()
        if getattr(obj, "GmlId", None) == gml_id and "FeatureType" in obj.PropertiesList:
            return obj
        todo.extend(getattr(obj, "Group", ()))
    return None


def show_feature(root, gml_id: str, top: str):
    """The object of a feature, loading the details of its city object ``top`` if the model
    is an overview and they are not loaded yet. ``None`` if it cannot be shown."""
    obj = find_object(root, gml_id)
    if obj is None and is_overview_model(root):
        load_details(root, [top])
        obj = find_object(root, gml_id)
    return obj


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
    if not is_overview_model(root):
        raise DetailsError("This model was imported completely; there is nothing to load.")
    already = set(loaded(root))
    own = members(root)
    wanted = [t for t in dict.fromkeys(tops)
              if t and t not in already and (own is None or t in own)]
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
    done: List[str] = []
    complete: List[str] = []                 # every polygon became a CAD face
    for top in wanted:
        group = groups.get(top)
        if group is None:
            continue
        shapes = builder.shape_stats
        failed, built = shapes.faces_failed, shapes.faces_exact + shapes.faces_fitted
        for node in plan_group(group, builder.origin, options or Options(), stats):
            builder.add(node, parent=target, findings=findings.get(top))
            created.append(root.Document.getObject(builder.objects[node.feature_id]))
        done.append(top)
        if shapes.faces_failed == failed and shapes.faces_exact + shapes.faces_fitted > built:
            complete.append(top)
        else:
            # Keep the building in the overview: otherwise polygons that could not be
            # built as CAD faces would disappear from the screen.
            FreeCAD.Console.PrintWarning(
                "openGeoBIM: %s could not be built completely; it stays in the overview too.\n" % top)
    setattr(target, DETAILS_MARKER, loaded(root) + done)
    for obj in root.Group:
        if fc_overview.is_overview(obj):
            fc_overview.remove_features(obj, complete)
    root.Document.recompute()
    from . import fc_selection            # late: fc_selection builds on this module
    fc_selection.highlight(root)          # loaded buildings that are selected stay marked
    return created


def top_of(obj) -> Optional[str]:
    """gml:id of the top-level city object that a loaded object (a feature group, one of
    its surfaces, a room ...) belongs to; ``None`` for objects outside a model."""
    current, top = obj, None
    while current is not None:
        if "FeatureType" in current.PropertiesList:
            top = current.GmlId
        parent = current.getParentGroup()
        if parent is None:
            return None
        if DETAILS_MARKER in parent.PropertiesList or "OriginEasting" in parent.PropertiesList:
            return top
        current = parent
    return top


def shapes_by_top(root) -> Dict[str, List[object]]:
    """Top-level gml:id -> all shape objects of that city object among the loaded CAD
    objects of ``root`` (details of an overview, or everything of a full import)."""
    out: Dict[str, List[object]] = {}

    def walk(obj, top: Optional[str]) -> None:
        if "FeatureType" in obj.PropertiesList and top is None:
            top = obj.GmlId
        if obj.isDerivedFrom("Part::Feature") and top is not None:
            out.setdefault(top, []).append(obj)
        for child in getattr(obj, "Group", ()):
            walk(child, top)

    group = details_group(root, create=False)
    for obj in (group.Group if group is not None else root.Group):
        if not fc_overview.is_overview(obj) and DETAILS_MARKER not in obj.PropertiesList:
            walk(obj, None)
    return out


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

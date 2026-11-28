# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sets: move the selected buildings out of the imported files into a group of their own.

    Raw                      imported files
      640_5358.gml           overview meshes, Details
      642_5358.gml
    Sets
      Old town                    a set; it may take buildings from several files (a merge)
        640_5358.gml [Old town]   what the set took from this file: overview meshes, Details
        642_5358.gml [Old town]

Extracting moves, it does not copy: the buildings leave the model they were in.
Inside a set they stay grouped by source file, because details, attributes and
a later export are read from that file through its index. Hide ``Raw`` to see
a set on its own.

Extracting cannot be undone (FreeCAD's undo does not cover it). The source
files are never changed; importing a file again brings everything back.
"""
from __future__ import annotations

import os
from typing import Dict, List, Tuple

from . import details, fc_overview, fc_selection
from .fc_document import (
    CHECK_REPORT_PROPERTY, GROUP_CORE, GROUP_GEOREF, INDEX_PROPERTY, INDEX_STAMP_PROPERTY,
    MEMBERS_PROPERTY, SETS, ModelBuilder, add_property, container)
from .citygml.geometry import ProjectOrigin

SET_PROPERTY = "SetName"
GROUP_SET = "Set"


def scope(doc) -> List[Tuple[object, int]]:
    """(model, number of selected city objects) for every model with a selection: what an
    extract or export of the selection would take, also from parts that are not in view."""
    return [(root, len(fc_selection.selected(root))) for root in fc_selection.models(doc)
            if fc_selection.selected(root)]


def set_groups(doc) -> List[object]:
    return [o for o in doc.Objects if SET_PROPERTY in o.PropertiesList]


def _set_members(root, ids: List[str]) -> None:
    if MEMBERS_PROPERTY not in root.PropertiesList:
        add_property(root, "strings", MEMBERS_PROPERTY, GROUP_SET,
                     "gml:id of the top-level city objects this model contains", ids)
    else:
        setattr(root, MEMBERS_PROPERTY, ids)


def _new_model(source_root, parent, set_name: str):
    """Empty model below ``parent`` that reads from the same file as ``source_root``."""
    doc = source_root.Document
    origin = ProjectOrigin(source_root.OriginEasting, source_root.OriginNorthing,
                           source_root.OriginHeight)
    # labels are unique in a FreeCAD document: name the file and the set
    label = "%s [%s]" % (os.path.basename(source_root.SourceFile), set_name)
    builder = ModelBuilder(doc, label, source_root.SourceFile, origin, parent=parent)
    root = builder.root
    add_property(root, "string", "CityGMLVersion", GROUP_CORE, "CityGML version of the file",
                 getattr(source_root, "CityGMLVersion", ""))
    add_property(root, "string", "SrsName", GROUP_GEOREF,
                 "coordinate reference system as declared in the file",
                 getattr(source_root, "SrsName", ""))
    builder.set_index_file(getattr(source_root, INDEX_PROPERTY),
                           getattr(source_root, INDEX_STAMP_PROPERTY))
    return root


def _move(obj, target) -> None:
    parent = obj.getParentGroup()
    if parent is not None:
        parent.removeObject(obj)
    target.addObject(obj)


def extract_selection(doc, name: str):
    """Move everything that is selected into a new set called ``name``; returns its group.

    Raises ``ValueError`` (with a message for the user) if the name is empty or nothing is
    selected.
    """
    name = name.strip()
    if not name:
        raise ValueError("A set needs a name.")
    todo = scope(doc)
    if not todo:
        raise ValueError("Nothing is selected - select buildings first.")
    # the index of every model is needed below; fail before anything is moved
    universes: Dict[str, List[str]] = {}
    for root, _count in todo:
        universes[root.Name] = fc_selection.universe(root)

    group = doc.addObject("App::DocumentObjectGroup", "Set")
    group.Label = name
    add_property(group, "string", SET_PROPERTY, GROUP_SET, "name of this set", name)
    container(doc, SETS).addObject(group)

    for root, _count in todo:
        ids = fc_selection.selected(root)
        taken = set(ids)
        target = _new_model(root, group, name)
        _set_members(target, ids)
        # overview: the facets of the buildings move into meshes of the new model
        for obj in list(root.Group):
            if fc_overview.is_overview(obj):
                fc_overview.move_features(obj, ids, doc, target)
        # buildings that are loaded as CAD objects move as they are
        loaded_here = details.loaded(root)
        source_details = details.details_group(root, create=False)
        cad_parent = source_details if source_details is not None else root
        moving = [o for o in cad_parent.Group
                  if "FeatureType" in o.PropertiesList and o.GmlId in taken]
        if moving:
            destination = details.details_group(target) if source_details is not None else target
            for obj in moving:
                _move(obj, destination)
            if source_details is not None:
                moved = [i for i in loaded_here if i in taken]
                setattr(destination, details.DETAILS_MARKER, moved)
                setattr(source_details, details.DETAILS_MARKER,
                        [i for i in loaded_here if i not in taken])
        _set_members(root, [i for i in universes[root.Name] if i not in taken])
        fc_selection.select(root, [], fc_selection.REPLACE)
        fc_selection.highlight(target)
    doc.recompute()
    return group

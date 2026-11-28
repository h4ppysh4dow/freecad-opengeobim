# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sets: move the selected buildings into a model of their own.

    Raw                      imported files (attached: their data stays in the file)
      640_5358.gml
      642_5358.gml
    Sets
      Old town               a set: one flat model
        GroundSurface        one mesh per surface type, whatever file a building is from
        RoofSurface
        WallSurface
        Details              buildings of the set that were loaded as CAD objects

A set is flat: it does not show which file a building came from. It remembers
it internally (``SetSources``, ``MemberSources``), because details, attributes
and the export are read from the files. That is why a file can be detached
from the document after extracting: the set keeps working as long as the file
stays where it is. Data is copied only when a set is exported.

Extracting moves and cannot be undone (FreeCAD's undo does not cover it). The
files are never changed; importing a file again brings everything back.
"""
from __future__ import annotations

from typing import Dict, List, Tuple

from . import details, fc_overview, fc_selection, model_data
from .citygml.geometry import ProjectOrigin
from .fc_document import GROUP_CORE, RAW, SETS, ModelBuilder, add_property, container

SET_PROPERTY = "SetName"


def scope(doc) -> List[Tuple[object, int]]:
    """(model, number of selected city objects) for every model with a selection: what an
    extract or export of the selection takes, also from parts that are not in view."""
    return [(root, len(fc_selection.selected(root))) for root in fc_selection.models(doc)
            if fc_selection.selected(root)]


def set_models(doc) -> List[object]:
    return [o for o in doc.Objects if SET_PROPERTY in o.PropertiesList]


def is_raw(root) -> bool:
    parent = root.getParentGroup()
    return parent is not None and getattr(parent, "ContainerKind", None) == RAW


def _move(obj, target) -> None:
    parent = obj.getParentGroup()
    if parent is not None:
        parent.removeObject(obj)
    target.addObject(obj)


def extract_selection(doc, name: str):
    """Move everything that is selected into a new set called ``name``; returns the set.

    Raises ``ValueError`` or ``DataError`` (with a message for the user) before anything is
    changed: empty name, nothing selected, a source that cannot be read, or the same gml:id
    selected from two different files.
    """
    name = name.strip()
    if not name:
        raise ValueError("A set needs a name.")
    todo = scope(doc)
    if not todo:
        raise ValueError("Nothing is selected - select buildings first.")

    # ---- plan (nothing is changed yet)
    set_sources: List[model_data.Source] = []
    members: List[str] = []
    member_source: List[int] = []
    plans = []
    seen: Dict[str, str] = {}
    for root, _count in todo:
        ids = fc_selection.selected(root)
        own_sources = model_data.sources(root)
        mapping = model_data.member_sources(root)
        remaining = [i for i in model_data.universe(root) if i not in set(ids)]
        for gml_id in ids:
            source = own_sources[mapping[gml_id] if mapping is not None else 0]
            if gml_id in seen:
                raise ValueError(
                    "%s is selected in %s and in %s. A set cannot hold two city objects with "
                    "the same gml:id; unselect one of them." % (gml_id, seen[gml_id], root.Label))
            seen[gml_id] = root.Label
            if source not in set_sources:
                set_sources.append(source)
            members.append(gml_id)
            member_source.append(set_sources.index(source))
        plans.append((root, ids, remaining, mapping))
    first = todo[0][0]
    versions = {getattr(root, "CityGMLVersion", "") for root, _ in todo}

    # ---- the set: one flat model
    origin = ProjectOrigin(first.OriginEasting, first.OriginNorthing, first.OriginHeight)
    builder = ModelBuilder(doc, name, "", origin, parent=container(doc, SETS))
    target = builder.root
    add_property(target, "string", SET_PROPERTY, model_data.GROUP_SET, "name of this set", name)
    add_property(target, "string", "CityGMLVersion", GROUP_CORE,
                 "CityGML version of the files (empty if they differ)",
                 versions.pop() if len(versions) == 1 else "")
    model_data.set_sources(target, set_sources)
    model_data.set_members(target, members, member_source)

    # ---- overview: one mesh per surface type, facets move out of the models
    by_type: Dict[str, list] = {}
    for root, ids, _remaining, _mapping in plans:
        for obj in root.Group:
            if fc_overview.is_overview(obj):
                by_type.setdefault(obj.SurfaceType, []).append((obj, ids))
    for key in sorted(by_type):
        fc_overview.move_features(by_type[key], doc, target)

    # ---- buildings that are loaded as CAD objects move as they are
    for root, ids, remaining, mapping in plans:
        taken = set(ids)
        source_details = details.details_group(root, create=False)
        cad_parent = source_details if source_details is not None else root
        moving = [o for o in cad_parent.Group
                  if "FeatureType" in o.PropertiesList and o.GmlId in taken]
        if moving:
            destination = details.details_group(target)
            for obj in moving:
                _move(obj, destination)
            setattr(destination, details.DETAILS_MARKER,
                    details.loaded(target) + [o.GmlId for o in moving])
            if source_details is not None:
                setattr(source_details, details.DETAILS_MARKER,
                        [i for i in details.loaded(root) if i not in taken])
        model_data.set_members(
            root, remaining, None if mapping is None else [mapping[i] for i in remaining])
        fc_selection.select(root, [], fc_selection.REPLACE)
    doc.recompute()
    return target


def detach(root) -> int:
    """Remove a model and everything in it from the document; returns the number of removed
    objects. The file on disk is not touched, and sets that took buildings from it keep
    working, because a set holds its sources itself."""
    doc = root.Document
    names = []

    def collect(obj) -> None:
        for child in getattr(obj, "Group", ()):
            collect(child)
        names.append(obj.Name)
    collect(root)
    for name in names:
        doc.removeObject(name)
    doc.recompute()
    return len(names)

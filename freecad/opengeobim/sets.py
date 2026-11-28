# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sets: named groups of buildings, filled by moving buildings into them.

    Raw                      imported files (attached: their data stays in the file)
      640_5358.gml
      642_5358.gml
    Sets
      Old town               a set: one flat model
        GroundSurface        one mesh per surface type, whatever file a building is from
        RoofSurface
        WallSurface
        Details - Old town   buildings of the set that were loaded as CAD objects

Rules:

* A building is in exactly one place: in the file it was imported with, or in one set.
  Everything here **moves** buildings; nothing is copied.
* ``create_set`` moves the selection into a new set, ``add_selection`` into an existing
  one. ``remove_selection`` moves selected buildings of sets back to their file in Raw,
  ``delete_set`` moves all of a set back, ``merge_sets`` moves sets into another set.
* A set is flat: it does not show which file a building came from, but it remembers it
  (``SetSources``, ``MemberSources``), because details, attributes and the export are read
  from the files. So a file can be detached after its buildings went into a set, and a
  building that is put back gets its file in Raw again.
* FreeCAD's undo does not cover these moves; the commands that undo them are part of this
  module. The files are never changed.
"""
from __future__ import annotations

import os
from typing import Dict, List, Optional, Tuple

from . import details, fc_overview, fc_selection, model_data
from .citygml.geometry import ProjectOrigin
from .fc_document import (
    FEATURE_SOURCE_PROPERTY, GROUP_CORE, GROUP_GEOREF, RAW, SETS, ModelBuilder, add_property,
    container)

SET_PROPERTY = "SetName"


def scope(doc) -> List[Tuple[object, int]]:
    """(model, number of selected city objects) for every model with a selection: what a
    set command or an export takes, also from parts that are not in view."""
    return [(root, len(fc_selection.selected(root))) for root in fc_selection.models(doc)
            if fc_selection.selected(root)]


def set_models(doc) -> List[object]:
    return [o for o in doc.Objects if SET_PROPERTY in o.PropertiesList]


def is_set(root) -> bool:
    return SET_PROPERTY in root.PropertiesList


def is_raw(root) -> bool:
    parent = root.getParentGroup()
    return parent is not None and getattr(parent, "ContainerKind", None) == RAW


# ---------------------------------------------------------------- moving

def _origin(doc) -> ProjectOrigin:
    first = fc_selection.models(doc)[0]
    return ProjectOrigin(first.OriginEasting, first.OriginNorthing, first.OriginHeight)


def _source_of(root, ids: List[str]) -> Dict[str, model_data.Source]:
    own = model_data.sources(root)
    mapping = model_data.member_sources(root)
    return {i: own[mapping[i] if mapping is not None else 0] for i in ids}


def _transfer(doc, moves: List[Tuple[object, List[str]]], target) -> int:
    """Move the given city objects (model, gml:ids) into the model ``target``.

    ``target`` is a set, or a model in Raw that gets its own buildings back. The caller
    has checked that the move is possible; nothing is validated here."""
    target_is_set = is_set(target)
    target_sources = model_data.sources(target) if target_is_set else None
    members = list(model_data.member_ids(target) or [])
    mapping = model_data.member_sources(target) or {}
    member_source = [mapping[i] for i in members]

    by_type: Dict[str, list] = {}
    cad_moves = []
    moved = 0
    for root, ids in moves:
        if not ids or root.Name == target.Name:
            continue
        taken = set(ids)
        origin = _source_of(root, ids)
        for gml_id in ids:
            members.append(gml_id)
            if target_is_set:
                if origin[gml_id] not in target_sources:
                    target_sources.append(origin[gml_id])
                member_source.append(target_sources.index(origin[gml_id]))
        for obj in root.Group:
            if fc_overview.is_overview(obj):
                by_type.setdefault(obj.SurfaceType, []).append((obj, ids))
        source_details = details.details_group(root, create=False)
        cad_parent = source_details if source_details is not None else root
        moving = [o for o in cad_parent.Group
                  if "FeatureType" in o.PropertiesList and o.GmlId in taken]
        cad_moves.append((root, source_details, moving, taken, origin))
        moved += len(ids)

    if target_is_set:
        model_data.set_sources(target, target_sources)
        model_data.set_members(target, members, member_source)
    else:
        model_data.set_members(target, members)

    existing = {o.SurfaceType: o for o in target.Group if fc_overview.is_overview(o)}
    for key in sorted(by_type):
        fc_overview.move_features(by_type[key], doc, target, into=existing.get(key))

    for root, source_details, moving, taken, origin in cad_moves:
        if moving:
            destination = details.details_group(target)
            for obj in moving:
                if FEATURE_SOURCE_PROPERTY not in obj.PropertiesList:
                    add_property(obj, "string", FEATURE_SOURCE_PROPERTY, GROUP_GEOREF,
                                 "CityGML file this city object was read from",
                                 origin[obj.GmlId].path)
                parent = obj.getParentGroup()
                if parent is not None:
                    parent.removeObject(obj)
                destination.addObject(obj)
            setattr(destination, details.DETAILS_MARKER,
                    details.loaded(target) + [o.GmlId for o in moving])
            if source_details is not None:
                setattr(source_details, details.DETAILS_MARKER,
                        [i for i in details.loaded(root) if i not in taken])
        old_mapping = model_data.member_sources(root)
        remaining = [i for i in model_data.universe(root) if i not in taken]
        model_data.set_members(
            root, remaining, [old_mapping[i] for i in remaining] if is_set(root) else None)
        fc_selection.select(root, [], fc_selection.REPLACE)
    fc_selection.highlight(target)
    doc.recompute()
    return moved


def _check_no_collision(moves: List[Tuple[object, List[str]]], target=None) -> None:
    """A model cannot hold two city objects with the same gml:id (from different files)."""
    seen: Dict[str, str] = {}
    if target is not None:
        seen = {i: target.Label for i in model_data.universe(target)}
    for root, ids in moves:
        if target is not None and root.Name == target.Name:
            continue
        for gml_id in ids:
            if gml_id in seen:
                raise ValueError(
                    "%s is in %s and in %s. A set cannot hold two city objects with the same "
                    "gml:id; unselect one of them." % (gml_id, seen[gml_id], root.Label))
            seen[gml_id] = root.Label


def _selected_moves(doc) -> List[Tuple[object, List[str]]]:
    return [(root, fc_selection.selected(root)) for root, _ in scope(doc)]


# ---------------------------------------------------------------- sets

def create_set(doc, name: str):
    """Move everything that is selected into a new set called ``name``; returns the set.

    Raises ``ValueError`` or ``DataError`` (with a message for the user) before anything is
    changed: empty or used name, nothing selected, a file that cannot be read, or the same
    gml:id selected from two different files."""
    name = name.strip()
    if not name:
        raise ValueError("A set needs a name.")
    if name in [s.Label for s in set_models(doc)]:
        raise ValueError("There is already a set called %s." % name)
    moves = _selected_moves(doc)
    if not moves:
        raise ValueError("Nothing is selected - select buildings first.")
    _check_no_collision(moves)
    for root, ids in moves:
        _source_of(root, ids)                      # every file must be readable
    versions = {getattr(root, "CityGMLVersion", "") for root, _ in moves}

    builder = ModelBuilder(doc, name, "", _origin(doc), parent=container(doc, SETS))
    target = builder.root
    add_property(target, "string", SET_PROPERTY, model_data.GROUP_SET, "name of this set", name)
    add_property(target, "string", "CityGMLVersion", GROUP_CORE,
                 "CityGML version of the files (empty if they differ)",
                 versions.pop() if len(versions) == 1 else "")
    model_data.set_sources(target, [])
    model_data.set_members(target, [], [])
    _transfer(doc, moves, target)
    return target


def add_selection(doc, target) -> int:
    """Move everything that is selected (outside ``target``) into the set ``target``;
    returns the number of moved city objects."""
    moves = [(root, ids) for root, ids in _selected_moves(doc) if root.Name != target.Name]
    if not moves:
        raise ValueError("Nothing outside %s is selected - select buildings first." % target.Label)
    _check_no_collision(moves, target)
    for root, ids in moves:
        _source_of(root, ids)
    return _transfer(doc, moves, target)


def _raw_model_for(doc, source: model_data.Source):
    """The model in Raw that shows ``source``; it is attached again (empty) if the file was
    detached."""
    for root in fc_selection.models(doc):
        if not is_set(root) and model_data.sources(root)[0] == source:
            return root
    with model_data.open_source(source) as index:
        version, srs = index.source["citygml_version"], index.source["srs_name"]
    builder = ModelBuilder(doc, os.path.basename(source.path), source.path, _origin(doc))
    root = builder.root
    add_property(root, "string", "CityGMLVersion", GROUP_CORE, "CityGML version of the file",
                 version or "")
    add_property(root, "string", "SrsName", GROUP_GEOREF,
                 "coordinate reference system as declared in the file", srs or "")
    builder.set_index_file(source.index_file, source.stamp)
    model_data.set_members(root, [])
    return root


def _put_back(doc, set_root, ids: List[str]) -> int:
    origin = _source_of(set_root, ids)
    by_source: Dict[model_data.Source, List[str]] = {}
    for gml_id in ids:
        by_source.setdefault(origin[gml_id], []).append(gml_id)
    for source in by_source:
        model_data.open_source(source).close()     # fail before anything is moved
    moved = 0
    for source, own in by_source.items():
        moved += _transfer(doc, [(set_root, own)], _raw_model_for(doc, source))
    _drop_unused_sources(set_root)
    return moved


def _drop_unused_sources(set_root) -> None:
    mapping = model_data.member_sources(set_root) or {}
    old = model_data.sources(set_root)
    used = [s for k, s in enumerate(old) if k in set(mapping.values())]
    members = model_data.universe(set_root)
    model_data.set_sources(set_root, used)
    model_data.set_members(set_root, members, [used.index(old[mapping[i]]) for i in members])


def remove_selection(doc) -> int:
    """Move the selected city objects that are in sets back to their files in Raw; returns
    the number of moved city objects."""
    todo = [(root, ids) for root, ids in _selected_moves(doc) if is_set(root)]
    if not todo:
        raise ValueError("Nothing in a set is selected - select buildings of a set first.")
    return sum(_put_back(doc, root, ids) for root, ids in todo)


def delete_set(doc, set_root) -> int:
    """Move all city objects of a set back to their files in Raw and remove the set; returns
    the number of city objects that were put back."""
    ids = model_data.universe(set_root)
    moved = _put_back(doc, set_root, ids) if ids else 0
    detach(set_root)
    return moved


def merge_sets(doc, target, others: List[object]) -> int:
    """Move all city objects of the sets ``others`` into the set ``target`` and remove the
    emptied sets; returns the number of moved city objects."""
    moves = [(s, model_data.universe(s)) for s in others if s.Name != target.Name]
    if not moves:
        raise ValueError("Choose at least one other set to merge into %s." % target.Label)
    _check_no_collision(moves, target)
    moved = _transfer(doc, moves, target)
    for set_root, _ids in moves:
        detach(set_root)
    return moved


def detach(root) -> int:
    """Remove a model and everything in it from the document; returns the number of removed
    objects. Files on disk are not touched, and sets that took buildings from a file keep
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

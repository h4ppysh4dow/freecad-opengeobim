# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a model in the document contains and where its data comes from.

A model shows city objects, but their data stays in the CityGML files: the
files are attached, not copied. A model imported from a file has one source
and contains the whole file until buildings are extracted. A set contains
chosen buildings and can have several sources; it remembers for each building
which file it comes from. Everything that needs data (table, selection by
area, details, export) asks through this module, so it works the same for
both.

Properties on the model's root group:

* ``SourceFile``, ``IndexFile``, ``IndexStamp`` - the one source of an import
* ``SetSources`` (JSON) - the sources of a set
* ``MemberIds`` - gml:ids of the top-level city objects the model contains
  (absent: the whole file); ``MemberSources`` - for sets, the source of each
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, Iterable, List, NamedTuple, Optional, Tuple

from .citygml.index import Index, build_index, open_if_current
from .citygml.model import Feature
from .fc_document import (
    INDEX_PROPERTY, INDEX_STAMP_PROPERTY, MEMBERS_PROPERTY, ModelBuilder, add_property)

SOURCES_PROPERTY = "SetSources"
MEMBER_SOURCES_PROPERTY = "MemberSources"
GROUP_SET = "Set"


class DataError(Exception):
    """The data of a model cannot be read; the message says why in plain words."""


class Source(NamedTuple):
    path: str
    index_file: str
    stamp: str


# ---------------------------------------------------------------- sources

def sources(root) -> List[Source]:
    """The files the model ``root`` reads from. A model imported completely as CAD objects
    has no index yet; it is created here on first use."""
    if SOURCES_PROPERTY in root.PropertiesList:
        return [Source(*entry) for entry in json.loads(getattr(root, SOURCES_PROPERTY))]
    if INDEX_PROPERTY not in root.PropertiesList:
        from .importer import check_settings_from_preferences, index_path
        source = root.SourceFile
        if not os.path.isfile(source):
            raise DataError("The source file %s is no longer there." % source)
        path = index_path(source)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        index = build_index(source, path, check_settings_from_preferences())
        stamp = index.stamp()
        index.close()
        ModelBuilder.for_root(root).set_index_file(path, stamp)
    return [Source(root.SourceFile, getattr(root, INDEX_PROPERTY),
                   getattr(root, INDEX_STAMP_PROPERTY))]


def open_source(source: Source) -> Index:
    """The index of a source, checked against the state the model was built from."""
    index = open_if_current(source.index_file, source.path)
    # The index is shared by all documents that use the file. If the file was replaced and
    # imported again elsewhere, the index is current but describes another state than the
    # model in this document.
    if index is not None and index.stamp() != source.stamp:
        index.close()
        index = None
    if index is None:
        raise DataError(
            "The source file %s was moved or changed since the import (or its index was "
            "deleted). Import the file again." % source.path)
    return index


def set_sources(root, items: List[Source]) -> None:
    text = json.dumps([list(s) for s in items], ensure_ascii=False)
    if SOURCES_PROPERTY not in root.PropertiesList:
        add_property(root, "string", SOURCES_PROPERTY, GROUP_SET,
                     "files this set reads from (JSON: path, index file, state)", text)
    else:
        setattr(root, SOURCES_PROPERTY, text)


# ---------------------------------------------------------------- members

def member_ids(root) -> Optional[List[str]]:
    """gml:ids of the top-level city objects of the model, or ``None`` for "the whole file"."""
    if MEMBERS_PROPERTY not in root.PropertiesList:
        return None
    return list(getattr(root, MEMBERS_PROPERTY))


def member_sources(root) -> Optional[Dict[str, int]]:
    """gml:id -> position of its source in ``sources(root)``; ``None`` for "the whole file"."""
    ids = member_ids(root)
    if ids is None:
        return None
    if SOURCES_PROPERTY in root.PropertiesList:     # a set: one entry per member
        return dict(zip(ids, getattr(root, MEMBER_SOURCES_PROPERTY)))
    return {i: 0 for i in ids}                      # an imported file has one source


def set_members(root, ids: List[str], source_of: Optional[List[int]] = None) -> None:
    if MEMBERS_PROPERTY not in root.PropertiesList:
        add_property(root, "strings", MEMBERS_PROPERTY, GROUP_SET,
                     "gml:id of the top-level city objects this model contains", ids)
    else:
        setattr(root, MEMBERS_PROPERTY, ids)
    if source_of is not None:
        if MEMBER_SOURCES_PROPERTY not in root.PropertiesList:
            add_property(root, "App::PropertyIntegerList", MEMBER_SOURCES_PROPERTY, GROUP_SET,
                         "for each member the position of its file in the sources", source_of)
        else:
            setattr(root, MEMBER_SOURCES_PROPERTY, source_of)


def universe(root) -> List[str]:
    """All top-level city objects of the model, in order."""
    ids = member_ids(root)
    if ids is not None:
        return ids
    with open_source(sources(root)[0]) as index:
        return [f["gml_id"] for f in index.features(top_level_only=True)]


def _per_source(root) -> List[Tuple[int, Source, Optional[set]]]:
    """(position, source, members from that source or None for all) for sources with members."""
    mapping = member_sources(root)
    out = []
    for k, source in enumerate(sources(root)):
        if mapping is None:
            out.append((k, source, None))
        else:
            own = {i for i, s in mapping.items() if s == k}
            if own:
                out.append((k, source, own))
    return out


# ---------------------------------------------------------------- queries

def features(root, limit: Optional[int] = None, **filters) -> Tuple[List[Dict[str, Any]], int]:
    """Features of the model that pass ``filters`` (see ``Index.features``): the rows up to
    ``limit`` and the total number. Every row carries ``source``, the position of its file."""
    rows: List[Dict[str, Any]] = []
    total = 0
    for k, source, own in _per_source(root):
        with open_source(source) as index:
            if own is None:
                room = None if limit is None else max(0, limit - len(rows))
                found = list(index.features(limit=room, **filters)) if room != 0 else []
                total += index.count_features(**filters)
            else:
                found = [r for r in index.features(**filters) if r["top"] in own]
                total += len(found)
        for r in found:
            r["source"] = k
        rows.extend(found)
    return (rows if limit is None else rows[:limit]), total


def types(root) -> Dict[str, Optional[int]]:
    """Feature types of the model with their count (``None`` where counting would mean
    reading everything: models that contain only part of their files)."""
    out: Dict[str, Optional[int]] = {}
    for _k, source, own in _per_source(root):
        with open_source(source) as index:
            for name, n in index.types().items():
                out[name] = None if own is not None else (out.get(name) or 0) + n
    return dict(sorted(out.items()))


def extent(root) -> Optional[Tuple[float, float, float, float]]:
    """(xmin, ymin, xmax, ymax) of the files of the model, or ``None`` if they declare none."""
    boxes = []
    for _k, source, _own in _per_source(root):
        with open_source(source) as index:
            src = index.source
        if src["xmin"] is not None:
            boxes.append((src["xmin"], src["ymin"], src["xmax"], src["ymax"]))
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def read_members(root, tops: Iterable[str]):
    """Full geometry of the given top-level city objects, read from their files; the check
    findings of each (top gml:id -> feature gml:id -> messages); and the file each was read
    from (top gml:id -> path)."""
    wanted = list(dict.fromkeys(tops))
    mapping = member_sources(root)
    groups: Dict[str, List[Feature]] = {}
    findings: Dict[str, Dict[str, List[str]]] = {}
    origin: Dict[str, str] = {}
    for k, source, own in _per_source(root):
        mine = [t for t in wanted if (own is None or t in own) and
                (mapping is None or mapping.get(t) == k)]
        if not mine:
            continue
        with open_source(source) as index:
            found = index.read_members(mine)
            for top in found:
                by_feature: Dict[str, List[str]] = {}
                for part in index.parts(top):
                    messages = [f["message"] for f in index.findings(part["gml_id"])]
                    if messages:
                        by_feature[part["gml_id"]] = messages
                findings[top] = by_feature
                origin[top] = source.path
        groups.update(found)
    return groups, findings, origin


def source_paths(root) -> List[str]:
    """Paths of the files of a model, read from its properties only (no index is opened)."""
    if SOURCES_PROPERTY in root.PropertiesList:
        return [entry[0] for entry in json.loads(getattr(root, SOURCES_PROPERTY))]
    return [root.SourceFile]


def held_from(doc_models, path: str, stamp: str) -> Optional[set]:
    """gml:ids the given models already hold from the file ``path`` in the state ``stamp``;
    ``None`` if one of them holds the whole file."""
    held: set = set()
    for root in doc_models:
        if SOURCES_PROPERTY in root.PropertiesList:
            entries = json.loads(getattr(root, SOURCES_PROPERTY))
            mapping = member_sources(root) or {}
            for k, entry in enumerate(entries):
                if entry[0] == path and entry[2] == stamp:
                    held.update(i for i, s in mapping.items() if s == k)
        elif root.SourceFile == path and \
                getattr(root, INDEX_STAMP_PROPERTY, stamp) == stamp:
            ids = member_ids(root)
            if ids is None:
                return None
            held.update(ids)
    return held


def export(root, target: str) -> dict:
    """Write all city objects of the model ``root`` (a set or an imported file) to the new
    CityGML file ``target``; returns the export report. The objects are copied from their
    files; see ``citygml.export``."""
    from .citygml.export import export_members
    mapping = member_sources(root)
    opened = []
    try:
        items = []
        for k, source, own in _per_source(root):
            index = open_source(source)
            opened.append(index)
            if own is None:
                ids = [f["gml_id"] for f in index.features(top_level_only=True)]
            else:
                ids = [i for i in member_ids(root) if mapping[i] == k]
            items.append((index, ids))
        return export_members(target, items)
    finally:
        for index in opened:
            index.close()

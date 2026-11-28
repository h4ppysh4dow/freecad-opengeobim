# SPDX-License-Identifier: LGPL-2.1-or-later
"""The selection: a set of top-level city objects per imported model.

The selection is the central tool of the workbench. It is filled by dragging
an area, clicking single buildings, a filter of the data table, or by
inverting; details, extracts and exports then work on what is selected.

A selection is stored on the root group of its model (``SelectedIds``), so it
is saved with the document; named copies are kept as collections. In an
overview the selected buildings are highlighted in the meshes.
"""
from __future__ import annotations

import json
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import FreeCAD

from . import details, fc_overview, fc_view
from .fc_document import add_property

SELECTION_PROPERTY = "SelectedIds"
COLLECTIONS_PROPERTY = "Collections"
GROUP_SELECTION = "Selection"
HIGHLIGHT = (1.0, 0.82, 0.10)             # selected buildings in an overview
ADD, REMOVE, REPLACE, TOGGLE = "add", "remove", "replace", "toggle"


def models(doc) -> List[object]:
    """Root groups of all imported models of a document."""
    return [o for o in doc.Objects if "OriginEasting" in o.PropertiesList]


# ---------------------------------------------------------------- per model

def selected(root) -> List[str]:
    return list(getattr(root, SELECTION_PROPERTY, []))


def combine(current: Sequence[str], ids: Iterable[str], mode: str) -> List[str]:
    """New selection from the current one and ``ids`` (order of first selection is kept)."""
    ids = [i for i in dict.fromkeys(ids) if i]
    if mode == REPLACE:
        return ids
    if mode == ADD:
        return list(dict.fromkeys(list(current) + ids))
    drop = set(ids)
    if mode == REMOVE:
        return [i for i in current if i not in drop]
    if mode == TOGGLE:
        have = set(current)
        return [i for i in current if i not in drop] + [i for i in ids if i not in have]
    raise ValueError("unknown selection mode: %r" % mode)


def select(root, ids: Iterable[str], mode: str = REPLACE) -> List[str]:
    """Change the selection of the model ``root`` and update the highlighting."""
    new = combine(selected(root), ids, mode)
    own = details.members(root)
    if own is not None:
        new = [i for i in new if i in own]    # a model can only select what it contains
    _store(root, new)
    highlight(root)
    return new


def _store(root, ids: List[str]) -> None:
    if SELECTION_PROPERTY not in root.PropertiesList:
        add_property(root, "strings", SELECTION_PROPERTY, GROUP_SELECTION,
                     "gml:id of the selected top-level city objects", ids)
    else:
        setattr(root, SELECTION_PROPERTY, ids)


def universe(root) -> List[str]:
    """All top-level city objects of the model, in file order."""
    with details.open_index(root) as index:
        rows, _ = details.model_features(root, index, top_level_only=True)
    return [f["gml_id"] for f in rows]


def invert(root) -> List[str]:
    have = set(selected(root))
    return select(root, [i for i in universe(root) if i not in have], REPLACE)


def highlight(root) -> None:
    """Show the selection of ``root``: in the overview meshes and on loaded CAD objects.

    Everything that is selected is marked, whether a building is still part of the
    overview or was loaded with details (colours need the GUI; the selection itself
    does not)."""
    chosen = set(selected(root))
    for obj in root.Group:
        if fc_overview.is_overview(obj):
            fc_overview.highlight_features(obj, chosen, HIGHLIGHT)
    for top, shapes in details.shapes_by_top(root).items():
        for obj in shapes:
            fc_view.tint(obj, HIGHLIGHT if top in chosen else None)


def highlighted_objects(root) -> List[str]:
    """Names of the loaded shape objects that belong to selected city objects."""
    chosen = set(selected(root))
    return sorted(obj.Name for top, shapes in details.shapes_by_top(root).items()
                  if top in chosen for obj in shapes)


# ---------------------------------------------------------------- whole document

def select_area_in_model(root, bbox: Tuple[float, float, float, float], mode: str = ADD,
                         inside_only: bool = False) -> int:
    """Select the top-level city objects of ``root`` in ``bbox`` = (xmin, ymin, xmax, ymax),
    given in the coordinates of the file. A city object counts if its bounding box touches
    the area, or with ``inside_only`` if it lies completely inside. Returns the hit count."""
    with details.open_index(root) as index:
        rows, _ = details.model_features(root, index, top_level_only=True, bbox=bbox)
    if inside_only:
        rows = [r for r in rows if r["xmin"] >= bbox[0] and r["ymin"] >= bbox[1]
                and r["xmax"] <= bbox[2] and r["ymax"] <= bbox[3]]
    ids = [r["gml_id"] for r in rows]
    if ids or mode == REPLACE:
        select(root, ids, mode)
    return len(ids)


def select_area(doc, bbox: Tuple[float, float, float, float], mode: str = ADD,
                inside_only: bool = False) -> int:
    """``select_area_in_model`` for every model of the document; returns the hit count."""
    return sum(select_area_in_model(root, bbox, mode, inside_only) for root in models(doc))


def clear(doc) -> None:
    for root in models(doc):
        if selected(root):
            select(root, [], REPLACE)


def invert_all(doc) -> None:
    for root in models(doc):
        invert(root)


def count(doc) -> int:
    return sum(len(selected(root)) for root in models(doc))


def world_bbox(root, p1, p2) -> Tuple[float, float, float, float]:
    """Area in file coordinates (metres) from two document points (millimetres, local)."""
    xs = sorted((p1[0] / 1000.0 + root.OriginEasting, p2[0] / 1000.0 + root.OriginEasting))
    ys = sorted((p1[1] / 1000.0 + root.OriginNorthing, p2[1] / 1000.0 + root.OriginNorthing))
    return xs[0], ys[0], xs[1], ys[1]


# ---------------------------------------------------------------- collections

def collections(doc) -> Dict[str, int]:
    """Names of the saved collections and their size (over all models)."""
    out: Dict[str, int] = {}
    for root in models(doc):
        for name, ids in _collections(root).items():
            out[name] = out.get(name, 0) + len(ids)
    return dict(sorted(out.items()))


def _collections(root) -> Dict[str, List[str]]:
    text = getattr(root, COLLECTIONS_PROPERTY, "")
    return json.loads(text) if text else {}


def _store_collections(root, data: Dict[str, List[str]]) -> None:
    text = json.dumps(data, ensure_ascii=False, sort_keys=True)
    if COLLECTIONS_PROPERTY not in root.PropertiesList:
        add_property(root, "string", COLLECTIONS_PROPERTY, GROUP_SELECTION,
                     "named selections (JSON: name -> gml:ids)", text)
    else:
        setattr(root, COLLECTIONS_PROPERTY, text)


def save_collection(doc, name: str) -> int:
    """Save the current selection under ``name`` (replacing a collection of that name)."""
    name = name.strip()
    if not name:
        raise ValueError("A collection needs a name.")
    total = 0
    for root in models(doc):
        data = _collections(root)
        ids = selected(root)
        if ids:
            data[name] = ids
        else:
            data.pop(name, None)
        _store_collections(root, data)
        total += len(ids)
    return total


def recall_collection(doc, name: str, mode: str = REPLACE) -> int:
    """Make the collection ``name`` the selection (or add/remove it); returns its size."""
    total = 0
    for root in models(doc):
        ids = _collections(root).get(name, [])
        total += len(ids)
        if ids or mode == REPLACE:
            select(root, ids, mode)
    return total


def delete_collection(doc, name: str) -> None:
    for root in models(doc):
        data = _collections(root)
        if data.pop(name, None) is not None:
            _store_collections(root, data)

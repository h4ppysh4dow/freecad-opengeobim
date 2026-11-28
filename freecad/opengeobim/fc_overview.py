# SPDX-License-Identifier: LGPL-2.1-or-later
"""Lightweight overview: a whole file as one triangle mesh per surface type.

One CAD object per surface needs gigabytes for a few city tiles. The overview
draws the same polygons as a handful of ``Mesh::Feature`` objects (roofs,
walls, ground …) and remembers which facets belong to which top-level city
object, so a picked facet still leads to its building.

Facet bookkeeping: the facets of one mesh are stored city object by city
object. ``FeatureIds[i]`` owns the facets ``FacetStarts[i]`` up to (not
including) ``FacetStarts[i + 1]``; the last one runs to the end of the mesh.
"""
from __future__ import annotations

from array import array
from bisect import bisect_right
from typing import Dict, Iterable, List, Optional, Tuple

import FreeCAD
import Mesh

from . import fc_view
from .citygml.triangulate import triangle_area, triangulate_checked
from .fc_document import add_property
from .scene import FeatureNode, ShapeNode

MM_PER_M = 1000.0
MIN_TRIANGLE_M2 = 1e-10                 # smaller triangles would be dropped by the mesh kernel
GROUP_OVERVIEW = "Overview"
UNTYPED = "Geometry"                    # polygons that belong to no thematic surface
RAY_BACK_OFF_MM = 50.0                  # start the pick ray this far in front of the hit point
MARKER = "FacetStarts"                  # property that identifies an overview mesh


def single_precision(triangles) -> List[Tuple[float, ...]]:
    """Corner points in millimetres as the mesh kernel will store them (three per facet).

    The kernel keeps single-precision coordinates and silently drops a facet whose corners
    coincide after rounding. One dropped facet would shift every later facet index, so such
    facets are removed here, before the bookkeeping counts them.
    """
    flat = array("f")
    for a, b, c in triangles:
        flat.extend((a[0] * MM_PER_M, a[1] * MM_PER_M, a[2] * MM_PER_M,
                     b[0] * MM_PER_M, b[1] * MM_PER_M, b[2] * MM_PER_M,
                     c[0] * MM_PER_M, c[1] * MM_PER_M, c[2] * MM_PER_M))
    values = flat.tolist()
    points = []
    for i in range(0, len(values), 9):
        a, b, c = tuple(values[i:i + 3]), tuple(values[i + 3:i + 6]), tuple(values[i + 6:i + 9])
        if a != b and b != c and a != c:
            points.extend((a, b, c))
    return points


class _Layer:
    """Facets of one surface type."""

    def __init__(self) -> None:
        self.points: List[Tuple[float, ...]] = []     # three per facet, millimetres
        self.ids: List[str] = []
        self.starts: List[int] = []

    def add(self, feature_id: str, triangles) -> int:
        points = single_precision(triangles)
        if points:
            self.ids.append(feature_id)
            self.starts.append(len(self.points) // 3)
            self.points.extend(points)
        return len(points) // 3


def _walk(node: FeatureNode) -> Iterable[FeatureNode]:
    yield node
    for child in node.children:
        yield from _walk(child)


class OverviewBuilder:
    def __init__(self) -> None:
        self.layers: Dict[str, _Layer] = {}
        self.triangles = 0
        self.failed_polygons = 0          # polygons that could not be triangulated
        self.approximate_polygons = 0     # not simple (rings cross or touch): shown approximately

    def add(self, root: FeatureNode) -> None:
        """Collect the visible polygons of one top-level city object and its parts."""
        by_type: Dict[str, list] = {}
        for node in _walk(root):
            for shape in node.shapes:
                if not shape.visible:
                    continue              # lower LoD or a solid that repeats the surfaces
                key = shape.semantic_type if shape.role == "surface" else UNTYPED
                out = by_type.setdefault(key, [])
                for rings in shape.polygons:
                    tris, exact = triangulate_checked(rings[0], rings[1:])
                    tris = [t for t in tris if triangle_area(t) > MIN_TRIANGLE_M2]
                    if not tris:
                        self.failed_polygons += 1
                    elif not exact:
                        self.approximate_polygons += 1
                    out.extend(tris)
        for key, tris in by_type.items():
            self.triangles += self.layers.setdefault(key, _Layer()).add(root.feature_id, tris)

    def build(self, doc, parent) -> List[object]:
        """Create one mesh object per surface type below ``parent``."""
        objects = []
        for key in sorted(self.layers):
            layer = self.layers[key]
            mesh = Mesh.Mesh(layer.points)
            objects.append(make_layer(doc, parent, key, mesh, layer.ids, layer.starts,
                                      mesh.CountFacets * 3 == len(layer.points)))
            layer.points = []             # free the collected coordinates early
        self.layers.clear()
        return objects


def make_layer(doc, parent, key: str, mesh, ids: List[str], starts: List[int], valid: bool):
    """One overview mesh object for the surface type ``key`` with its bookkeeping."""
    obj = doc.addObject("Mesh::Feature", "Overview_" + key)
    obj.Label = "%s (%d objects)" % (key, len(ids))
    obj.Mesh = mesh
    add_property(obj, "string", "SurfaceType", GROUP_OVERVIEW, "CityGML class", key)
    add_property(obj, "strings", "FeatureIds", GROUP_OVERVIEW,
                 "gml:id of the top-level city objects, in facet order", ids)
    add_property(obj, "App::PropertyIntegerList", MARKER, GROUP_OVERVIEW,
                 "index of the first facet of each city object", starts)
    add_property(obj, "bool", "FacetIndexValid", GROUP_OVERVIEW,
                 "the mesh kept all facets in order, so facets map to city objects", valid)
    fc_view.style_overview(obj, key)
    parent.addObject(obj)
    return obj


def is_overview(obj) -> bool:
    return MARKER in obj.PropertiesList


def feature_at(obj, facet_index: int) -> Optional[str]:
    """gml:id of the city object that owns facet ``facet_index`` of an overview mesh."""
    if not is_overview(obj) or not obj.FacetIndexValid or facet_index < 0:
        return None
    starts = obj.FacetStarts
    i = bisect_right(starts, facet_index) - 1
    if i < 0 or facet_index >= obj.Mesh.CountFacets:
        return None
    return obj.FeatureIds[i]


def facet_range(obj, feature_id: str) -> Optional[Tuple[int, int]]:
    """Facets ``[first, end)`` of a city object in an overview mesh, or ``None``."""
    try:
        i = obj.FeatureIds.index(feature_id)
    except ValueError:
        return None
    starts = obj.FacetStarts
    end = starts[i + 1] if i + 1 < len(starts) else obj.Mesh.CountFacets
    return starts[i], end


def feature_at_point(obj, point, direction) -> Optional[str]:
    """gml:id of the city object hit at ``point`` (document coordinates) of an overview mesh.

    The 3D view reports where a mesh was hit but not which facet. The facet is found again
    by a short ray through the hit point along the viewing ``direction``.
    """
    if not is_overview(obj):
        return None
    length = (direction[0] ** 2 + direction[1] ** 2 + direction[2] ** 2) ** 0.5
    if length == 0.0:
        return None
    d = (direction[0] / length, direction[1] / length, direction[2] / length)
    start = (point[0] - d[0] * RAY_BACK_OFF_MM, point[1] - d[1] * RAY_BACK_OFF_MM,
             point[2] - d[2] * RAY_BACK_OFF_MM)
    hits = obj.Mesh.nearestFacetOnRay(start, d)
    if not hits:
        return None
    facet = min(hits, key=lambda i: sum((hits[i][k] - point[k]) ** 2 for k in range(3)))
    return feature_at(obj, facet)


def remove_features(obj, feature_ids) -> int:
    """Take the facets of the given city objects out of an overview mesh; returns how many
    facets were removed. The remaining facets keep their order, and the bookkeeping is
    updated to match.

    The mesh is rebuilt from the facets that stay. Deleting facets in place
    (``Mesh.removeFacets``) crashed FreeCAD 1.1.4 on meshes that had been merged and edited
    before; building from a list of facets has no such history to trip over. The rebuilt
    mesh has no highlight segments: callers refresh the highlighting afterwards.
    """
    if not is_overview(obj) or not obj.FacetIndexValid:
        return 0
    drop = set(feature_ids)
    ids, starts = obj.FeatureIds, obj.FacetStarts
    total = obj.Mesh.CountFacets
    keep: List[int] = []
    new_ids: List[str] = []
    new_starts: List[int] = []
    removed = 0
    for i, gml_id in enumerate(ids):
        first = starts[i]
        end = starts[i + 1] if i + 1 < len(starts) else total
        if not 0 <= first <= end <= total:
            raise ValueError("facet bookkeeping of %s is inconsistent at %s" % (obj.Label, gml_id))
        if gml_id in drop:
            removed += end - first
        else:
            new_ids.append(gml_id)
            new_starts.append(len(keep))
            keep.extend(range(first, end))
    if removed == 0:
        return 0
    mesh = obj.Mesh.meshFromSegment(keep) if keep else Mesh.Mesh()
    obj.Mesh = mesh
    obj.FeatureIds = new_ids
    obj.FacetStarts = new_starts
    obj.FacetIndexValid = mesh.CountFacets == len(keep)
    obj.Label = "%s (%d objects)" % (obj.SurfaceType, len(new_ids))
    return removed


def highlight_features(obj, feature_ids, color) -> int:
    """Draw the facets of the given city objects in ``color``; returns the facet count.

    The mesh view colours "segments" (lists of facets) stored in the mesh. A mesh cannot
    drop a segment again, so the mesh is rebuilt without segments first; the facets keep
    their order. Without GUI only the segment is stored.
    """
    if not is_overview(obj) or not obj.FacetIndexValid:
        return 0
    chosen = set(feature_ids)
    ids, starts = obj.FeatureIds, obj.FacetStarts
    total = obj.Mesh.CountFacets
    facets: List[int] = []
    for i, gml_id in enumerate(ids):
        if gml_id in chosen:
            facets.extend(range(starts[i], starts[i + 1] if i + 1 < len(starts) else total))
    mesh = obj.Mesh
    if not facets and mesh.countSegments() == 0:
        return 0                          # nothing highlighted before or now
    if mesh.countSegments():
        mesh = mesh.meshFromSegment(list(range(total)))
        if mesh.CountFacets != total:
            return 0                      # never trade the facet order for a highlight
    else:
        mesh = mesh.copy()
    if facets:
        # Two segments that cover the whole mesh: the view only gives defined colours to
        # facets that belong to a segment (others showed random colours in FreeCAD 1.1).
        picked = set(facets)
        mesh.addSegment(facets)
        mesh.addSegment([i for i in range(total) if i not in picked])
    obj.Mesh = mesh
    view = obj.ViewObject if FreeCAD.GuiUp else None
    if view is not None:
        fc_view.style_overview(obj, obj.SurfaceType)          # base colour
        if facets:
            view.highlightSegments([tuple(color), tuple(view.ShapeColor[:3])])
    return len(facets)


def move_features(parts, doc, parent, into=None):
    """Move city objects out of overview meshes into one overview mesh below ``parent``.

    ``parts`` is a list of (overview mesh object, gml:ids to take from it); the objects must
    show the same surface type. The facets go into the existing mesh object ``into`` if given,
    else into a new one. Returns that object, or ``None`` if nothing was taken.
    Nothing is copied: the facets leave their meshes. Facets keep their order.
    """
    merged = None
    key = None
    ids: List[str] = []
    starts: List[int] = []
    count = 0
    if into is not None:
        total = into.Mesh.CountFacets
        merged = into.Mesh.meshFromSegment(list(range(total))) if into.Mesh.countSegments() \
            else into.Mesh.copy()                      # without highlight segments
        if merged.CountFacets != total or not into.FacetIndexValid:
            return None
        key, ids, starts, count = into.SurfaceType, list(into.FeatureIds), list(into.FacetStarts), total
    taken = []
    for obj, feature_ids in parts:
        if not is_overview(obj) or not obj.FacetIndexValid or obj is into:
            continue
        wanted = set(feature_ids)
        own_ids, own_starts = obj.FeatureIds, obj.FacetStarts
        total = obj.Mesh.CountFacets
        facets: List[int] = []
        moved: List[str] = []
        for i, gml_id in enumerate(own_ids):
            if gml_id in wanted:
                first = own_starts[i]
                end = own_starts[i + 1] if i + 1 < len(own_starts) else total
                moved.append(gml_id)
                starts.append(count + len(facets))
                facets.extend(range(first, end))
        if not facets:
            continue
        part = obj.Mesh.meshFromSegment(facets)       # same order, no segments
        if merged is None:
            merged, key = part, obj.SurfaceType
        else:
            merged.addMesh(part)
        ids.extend(moved)
        count += len(facets)
        taken.append((obj, moved))
    if not taken:
        return None
    valid = merged.CountFacets == count
    if into is None:
        result = make_layer(doc, parent, key, merged, ids, starts, valid)
    else:
        result = into
        result.Mesh = merged
        result.FeatureIds = ids
        result.FacetStarts = starts
        result.FacetIndexValid = valid
        result.Label = "%s (%d objects)" % (key, len(ids))
    for obj, moved in taken:
        remove_features(obj, moved)
    return result

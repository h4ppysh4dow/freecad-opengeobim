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

from bisect import bisect_right
from typing import Dict, Iterable, List, Optional, Tuple

import Mesh

from . import fc_view
from .citygml.triangulate import triangle_area, triangulate
from .fc_document import add_property
from .scene import FeatureNode, ShapeNode

MM_PER_M = 1000.0
MIN_TRIANGLE_M2 = 1e-10                 # smaller triangles would be dropped by the mesh kernel
GROUP_OVERVIEW = "Overview"
UNTYPED = "Geometry"                    # polygons that belong to no thematic surface
MARKER = "FacetStarts"                  # property that identifies an overview mesh


class _Layer:
    """Facets of one surface type."""

    def __init__(self) -> None:
        self.points: List[Tuple[float, float, float]] = []     # three per facet, millimetres
        self.ids: List[str] = []
        self.starts: List[int] = []

    def add(self, feature_id: str, triangles) -> None:
        if not triangles:
            return
        self.ids.append(feature_id)
        self.starts.append(len(self.points) // 3)
        for a, b, c in triangles:
            self.points.append((a[0] * MM_PER_M, a[1] * MM_PER_M, a[2] * MM_PER_M))
            self.points.append((b[0] * MM_PER_M, b[1] * MM_PER_M, b[2] * MM_PER_M))
            self.points.append((c[0] * MM_PER_M, c[1] * MM_PER_M, c[2] * MM_PER_M))


def _walk(node: FeatureNode) -> Iterable[FeatureNode]:
    yield node
    for child in node.children:
        yield from _walk(child)


class OverviewBuilder:
    def __init__(self) -> None:
        self.layers: Dict[str, _Layer] = {}
        self.triangles = 0
        self.failed_polygons = 0          # polygons that could not be triangulated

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
                    tris = [t for t in triangulate(rings[0], rings[1:])
                            if triangle_area(t) > MIN_TRIANGLE_M2]
                    if tris:
                        out.extend(tris)
                    else:
                        self.failed_polygons += 1
        for key, tris in by_type.items():
            self.layers.setdefault(key, _Layer()).add(root.feature_id, tris)
            self.triangles += len(tris)

    def build(self, doc, parent) -> List[object]:
        """Create one mesh object per surface type below ``parent``."""
        objects = []
        for key in sorted(self.layers):
            layer = self.layers[key]
            mesh = Mesh.Mesh(layer.points)
            obj = doc.addObject("Mesh::Feature", "Overview_" + key)
            obj.Label = "%s (%d objects)" % (key, len(layer.ids))
            obj.Mesh = mesh
            add_property(obj, "string", "SurfaceType", GROUP_OVERVIEW, "CityGML class", key)
            add_property(obj, "strings", "FeatureIds", GROUP_OVERVIEW,
                         "gml:id of the top-level city objects, in facet order", layer.ids)
            add_property(obj, "App::PropertyIntegerList", MARKER, GROUP_OVERVIEW,
                         "index of the first facet of each city object", layer.starts)
            add_property(obj, "bool", "FacetIndexValid", GROUP_OVERVIEW,
                         "the mesh kept all facets in order, so facets map to city objects",
                         mesh.CountFacets * 3 == len(layer.points))
            fc_view.style_overview(obj, key)
            parent.addObject(obj)
            objects.append(obj)
            layer.points = []             # free the collected coordinates early
        self.layers.clear()
        return objects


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

# SPDX-License-Identifier: LGPL-2.1-or-later
"""Host-independent build plan: CityGML features -> tree of nodes to create.

This module decides *what* is created (tree, labels, typed properties, local
coordinates, visibility); the ``fc_*`` modules only carry that plan out with
the FreeCAD API. It imports nothing from FreeCAD and is covered by plain
pytest tests.

Coordinates in the plan are metres relative to the project origin, in float64.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .citygml import Feature, GenericAttribute, Polygon, Surface, polygon_index
from .citygml.geometry import ProjectOrigin, planarity_deviation, polygon_area
from .naming import UniqueNames, identifier, property_name

LocalRing = List[Tuple[float, float, float]]
LocalPolygon = List[LocalRing]          # [exterior, *interiors]

INT32_MAX = 2 ** 31 - 1

# FreeCAD's property editor splits group and property names at capital letters
# ("CityGML" would read "City GML"), so the names are plain words.
GROUP_CORE = "Semantics"
GROUP_ATTRIBUTES = "Attributes"
GROUP_GENERIC = "Generic attributes"
GROUP_RELATIONS = "Relations"


@dataclass
class Options:
    """What the import creates.

    ``merge_surfaces``: one object per surface type and LoD of a feature instead
    of one object per thematic surface. Much fewer objects for whole tiles, but
    per-surface attributes are dropped (the surface ids are kept).
    ``overview``: draw the file as a few triangle meshes (one per surface type)
    instead of CAD objects per feature. Needs a fraction of the memory; the
    semantics of a feature are loaded when it is picked.
    ``solids``: also build closed solids for ``lodXSolid`` geometries whose
    faces are already shown as thematic surfaces (created hidden).
    """

    merge_surfaces: bool = False
    solids: bool = False
    overview: bool = False


@dataclass
class Prop:
    """One property to create. ``kind``: string, int, float, bool or strings."""

    name: str
    kind: str
    value: Any
    group: str = GROUP_CORE
    doc: str = ""


@dataclass
class ShapeNode:
    """Something with geometry: a thematic surface, merged surfaces or a LoD geometry."""

    name: str
    label: str
    role: str                              # "surface" | "geometry"
    semantic_type: str                     # RoofSurface …; geometries: GML type
    lod: Optional[int]
    polygons: List[LocalPolygon] = field(default_factory=list)
    props: List[Prop] = field(default_factory=list)
    solid: bool = False                    # try to sew the faces into a closed solid
    visible: bool = True
    encloses: bool = False                 # features with geometry lie inside (rooms …)


@dataclass
class FeatureNode:
    name: str
    label: str
    feature_id: str
    type: str
    props: List[Prop] = field(default_factory=list)
    shapes: List[ShapeNode] = field(default_factory=list)
    children: List["FeatureNode"] = field(default_factory=list)


@dataclass
class PlanStats:
    features: Dict[str, int] = field(default_factory=dict)
    surfaces: Dict[str, int] = field(default_factory=dict)
    polygons: int = 0
    degenerate_rings: int = 0              # dropped: fewer than 3 distinct points
    unresolved_refs: int = 0               # xlinks to polygons missing in the object
    max_planarity_deviation_m: float = 0.0


# ---------------------------------------------------------------- values

def _prop(names: UniqueNames, raw_name: str, value: Any, group: str,
          uom: Optional[str] = None,
          kind_hint: Optional[str] = None) -> Optional[Prop]:
    """Typed property for an attribute value; ``None`` values are skipped."""
    if value is None:
        return None
    doc = raw_name if uom is None else "%s [%s]" % (raw_name, uom)
    if kind_hint:
        doc += " (%s)" % kind_hint
    if isinstance(value, bool):
        kind, out = "bool", value
    elif isinstance(value, int):
        if abs(value) <= INT32_MAX:
            kind, out = "int", value
        else:                               # PropertyInteger is a C long (32 bit on Windows)
            kind, out = "string", str(value)
    elif isinstance(value, float):
        kind, out = "float", value
    elif isinstance(value, str):
        kind, out = "string", value
    elif isinstance(value, (list, tuple)) and all(
            isinstance(v, (str, int, float, bool)) for v in value):
        kind, out = "strings", [_scalar_text(v) for v in value]
    else:                                   # nested structure: keep it losslessly as JSON
        kind, out = "string", json.dumps(_plain(value), ensure_ascii=False, sort_keys=True)
    return Prop(names.claim(property_name(raw_name)), kind, out, group, doc)


def _scalar_text(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v)


def _plain(value: Any) -> Any:
    """JSON-ready copy of nested attribute values (GenericAttribute sets, dicts, lists)."""
    if isinstance(value, GenericAttribute):
        inner = _plain(value.value)
        return inner if value.uom is None else {"value": inner, "uom": value.uom}
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


def _common_props(obj, names: UniqueNames, type_prop: str) -> List[Prop]:
    """Properties shared by features and thematic surfaces."""
    props: List[Optional[Prop]] = [
        Prop(names.claim("GmlId"), "string", obj.id, GROUP_CORE,
             "gml:id" + (" (generated, the file has none)" if obj.id_generated else "")),
        Prop(names.claim(type_prop), "string",
             "%s:%s" % (obj.module, obj.type) if obj.module else obj.type, GROUP_CORE,
             "CityGML module and class"),
    ]
    if obj.identifier:
        props.append(_prop(names, "Identifier", obj.identifier, GROUP_CORE,
                           uom=None, kind_hint=obj.identifier_codespace))
    if obj.names:
        props.append(Prop(names.claim("GmlNames"), "strings", list(obj.names), GROUP_CORE, "gml:name"))
    if obj.description:
        props.append(Prop(names.claim("Description"), "string", obj.description, GROUP_CORE,
                          "gml:description"))
    for key, value in obj.attributes.items():
        props.append(_prop(names, key, value, GROUP_ATTRIBUTES, uom=obj.uoms.get(key)))
    for key, ga in obj.generic_attributes.items():
        props.append(_prop(names, key, ga.value, GROUP_GENERIC, uom=ga.uom,
                           kind_hint="generic " + ga.type))
    if obj.external_references:
        refs = [" | ".join(x for x in (r.information_system, r.relation_type, r.target) if x)
                for r in obj.external_references]
        props.append(Prop(names.claim("ExternalReferences"), "strings", refs, GROUP_CORE,
                          "core:externalReference (information system | relation | target)"))
    return [p for p in props if p is not None]


def _address_text(a) -> str:
    street = " ".join(x for x in (a.street, a.house_number) if x)
    town = " ".join(x for x in (a.postal_code, a.locality) if x)
    return ", ".join(x for x in (street, town, a.country) if x)


# ---------------------------------------------------------------- geometry

def clean_ring(ring: Iterable[Sequence[float]], origin: ProjectOrigin) -> LocalRing:
    """Local ring without repeated consecutive points (and without closing point)."""
    out: LocalRing = []
    for p in origin.ring_to_local(ring):
        if not out or p != out[-1]:
            out.append(p)
    if len(out) > 1 and out[0] == out[-1]:
        out.pop()
    return out


def _local_polygons(polygons: Iterable[Polygon], origin: ProjectOrigin, stats: PlanStats,
                    count: bool = True) -> Tuple[List[LocalPolygon], float]:
    """Local polygons and their summed area in m²; degenerate rings are dropped.

    ``count=False`` for polygons that are planned a second time (faces of a
    solid that are also thematic surfaces), so the statistics count each once.
    """
    out: List[LocalPolygon] = []
    area = 0.0
    for poly in polygons:
        exterior = clean_ring(poly.exterior, origin)
        if len(exterior) < 3:
            stats.degenerate_rings += count
            continue
        rings = [exterior]
        for interior in poly.interiors:
            ring = clean_ring(interior, origin)
            if len(ring) < 3:
                stats.degenerate_rings += count
                continue
            rings.append(ring)
        dev = planarity_deviation(rings[0], rings[1:])
        if dev is not None and dev > stats.max_planarity_deviation_m:
            stats.max_planarity_deviation_m = dev
        area += polygon_area(rings[0], rings[1:])
        out.append(rings)
        stats.polygons += count
    return out, area


# ---------------------------------------------------------------- nodes

def _surface_node(s: Surface, origin: ProjectOrigin, stats: PlanStats) -> ShapeNode:
    names = UniqueNames()
    polygons, area = _local_polygons(s.polygons, origin, stats)
    props = _common_props(s, names, "SurfaceType")
    if s.lod is not None:
        props.append(Prop(names.claim("Lod"), "int", s.lod, GROUP_CORE, "level of detail"))
    props.append(Prop(names.claim("ComputedArea"), "float", area, GROUP_CORE,
                      "area in m², computed from the geometry"))
    if s.parent_surface:
        props.append(Prop(names.claim("ParentSurface"), "string", s.parent_surface, GROUP_CORE,
                          "gml:id of the surface this opening fills"))
    stats.surfaces[s.type] = stats.surfaces.get(s.type, 0) + 1
    stats.unresolved_refs += len(s.unresolved)
    label = s.type if s.id_generated else "%s %s" % (s.type, s.id)
    return ShapeNode(identifier(s.id, s.type), label, "surface", s.type, s.lod, polygons, props)


def _merged_surface_nodes(f: Feature, origin: ProjectOrigin, stats: PlanStats) -> List[ShapeNode]:
    buckets: Dict[Tuple[str, Optional[int]], List[Surface]] = {}
    for s in f.surfaces:
        buckets.setdefault((s.type, s.lod), []).append(s)
        stats.surfaces[s.type] = stats.surfaces.get(s.type, 0) + 1
        stats.unresolved_refs += len(s.unresolved)
    nodes = []
    for (stype, lod), surfaces in buckets.items():
        names = UniqueNames()
        polygons, area = _local_polygons((p for s in surfaces for p in s.polygons), origin, stats)
        props = [
            Prop(names.claim("SurfaceType"), "string", stype, GROUP_CORE, "CityGML class"),
            Prop(names.claim("SurfaceIds"), "strings", [s.id for s in surfaces], GROUP_CORE,
                 "gml:id of the merged surfaces"),
            Prop(names.claim("ComputedArea"), "float", area, GROUP_CORE,
                 "area in m², computed from the geometry"),
        ]
        if lod is not None:
            props.append(Prop(names.claim("Lod"), "int", lod, GROUP_CORE, "level of detail"))
        suffix = "" if lod is None else "_lod%d" % lod
        nodes.append(ShapeNode(identifier("%s_%s%s" % (f.id, stype, suffix)),
                               "%s (%d)" % (stype, len(surfaces)), "surface", stype, lod,
                               polygons, props))
    return nodes


def _geometry_nodes(f: Feature, origin: ProjectOrigin, stats: PlanStats, options: Options,
                    index: Dict[str, Polygon]) -> List[ShapeNode]:
    nodes = []
    for g in f.geometries:
        is_solid = "Solid" in g.type
        shared = []                          # polygons shown elsewhere as thematic surfaces
        for ref in g.refs:
            poly = index.get(ref)
            if poly is None:
                stats.unresolved_refs += 1
            else:
                shared.append(poly)
        if not g.polygons and not (is_solid and options.solids and shared):
            continue                         # nothing of its own to show
        polygons, area = _local_polygons(g.polygons, origin, stats)
        if is_solid and shared:              # a solid needs all its faces to close
            more, more_area = _local_polygons(shared, origin, stats, count=False)
            polygons += more
            area += more_area
        names = UniqueNames()
        props = [
            Prop(names.claim("GeometryProperty"), "string", g.name, GROUP_CORE,
                 "CityGML geometry property"),
            Prop(names.claim("GeometryType"), "string", g.type, GROUP_CORE, "GML geometry type"),
            Prop(names.claim("ComputedArea"), "float", area, GROUP_CORE,
                 "surface area in m², computed from the geometry"),
        ]
        if g.id:
            props.insert(0, Prop(names.claim("GmlId"), "string", g.id, GROUP_CORE, "gml:id"))
        if g.lod is not None:
            props.append(Prop(names.claim("Lod"), "int", g.lod, GROUP_CORE, "level of detail"))
        nodes.append(ShapeNode(identifier("%s_%s" % (f.id, g.name)), g.name, "geometry",
                               g.type, g.lod, polygons, props, solid=is_solid,
                               visible=bool(g.polygons)))   # hidden if it only repeats surfaces
    return nodes


def _feature_node(f: Feature, origin: ProjectOrigin, stats: PlanStats, options: Options,
                  index: Dict[str, Polygon]) -> FeatureNode:
    names = UniqueNames()
    props = _common_props(f, names, "FeatureType")
    if f.lod is not None:
        props.append(Prop(names.claim("Lod"), "int", f.lod, GROUP_CORE,
                          "highest level of detail of this feature's own geometry"))
    if f.addresses:
        props.append(Prop(names.claim("Addresses"), "strings",
                          [_address_text(a) for a in f.addresses], GROUP_CORE, "core:address"))
    for rel, targets in f.relations.items():
        props.append(Prop(names.claim(property_name(rel)), "strings", list(targets),
                          GROUP_RELATIONS, "%s (gml:id of the referenced objects)" % rel))

    if options.merge_surfaces:
        shapes = _merged_surface_nodes(f, origin, stats)
    else:
        shapes = [_surface_node(s, origin, stats) for s in f.surfaces]
    shapes += _geometry_nodes(f, origin, stats, options, index)

    # Only the most detailed representation of a feature is visible at first.
    lods = [n.lod for n in shapes if n.lod is not None and n.polygons]
    if lods:
        top = max(lods)
        for n in shapes:
            if n.lod is not None and n.lod < top:
                n.visible = False

    stats.features[f.type] = stats.features.get(f.type, 0) + 1
    title = f.names[0] if f.names else (None if f.id_generated else f.id)
    if not title:
        label = f.type
    elif title.lower().startswith(f.type.lower()):
        label = title                        # "Building A", not "Building Building A"
    else:
        label = "%s %s" % (f.type, title)
    return FeatureNode(identifier(f.id, f.type), label, f.id, f.type, props, shapes)


def plan_group(group: Sequence[Feature], origin: ProjectOrigin, options: Optional[Options] = None,
               stats: Optional[PlanStats] = None) -> List[FeatureNode]:
    """Plan one top-level city object as delivered by ``citygml.stream``.

    ``group`` is ``[root, *contained features]`` with parents before children.
    Returns the root nodes (normally one; features whose parent is not part of
    the group become roots as well, so nothing is dropped).
    """
    options = options or Options()
    stats = stats if stats is not None else PlanStats()
    index = polygon_index(group)
    nodes: Dict[str, FeatureNode] = {}
    roots: List[FeatureNode] = []
    for f in group:
        node = _feature_node(f, origin, stats, options, index)
        nodes[f.id] = node
        parent = nodes.get(f.parent) if f.parent else None
        (parent.children if parent is not None else roots).append(node)
    for root in roots:
        _mark_enclosing(root)
    return roots


def _mark_enclosing(node: FeatureNode) -> bool:
    """Flag the shapes of features that contain other geometry; returns "has geometry".

    A building's outer shell would hide its storeys and rooms, so the view
    draws enclosing shapes transparent.
    """
    inside = False
    for child in node.children:
        inside = _mark_enclosing(child) or inside
    if inside:
        for shape in node.shapes:
            shape.encloses = True
    return inside or any(shape.polygons for shape in node.shapes)


def first_point(group: Sequence[Feature]) -> Optional[Tuple[float, float, float]]:
    """First coordinate of a group, to derive an origin when the file has no envelope."""
    for f in group:
        for _, poly in f.iter_polygons():
            if poly.exterior:
                return poly.exterior[0]
    return None

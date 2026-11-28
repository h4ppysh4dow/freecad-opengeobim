# SPDX-License-Identifier: LGPL-2.1-or-later
"""Checks on the neutral model: each finding names a rule and the object it concerns.

Standard library only. The checks work on the stream of city objects, so a
whole tile is checked without keeping it in memory::

    checker = Checker()
    for group in stream(path, model):
        findings += checker.add_group(group)
    findings += checker.finish(model)      # rules that need the whole file

These are consistency checks of what the reader understood. They do not
replace validation against the XML schema (for example ``citygml-tools
validate``) or a full geometric validation.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, NamedTuple, Optional, Sequence, Set, Tuple

from .geometry import planarity_deviation, polygon_area
from .model import CityModel, Feature, Polygon, polygon_index

ERROR, WARNING = "error", "warning"


class Rule(NamedTuple):
    severity: str
    title: str
    explanation: str


RULES: Dict[str, Rule] = {
    "unresolved-xlink": Rule(
        ERROR, "Unresolved geometry reference",
        "A surface or geometry refers (xlink) to a polygon that is not part of the same "
        "city object, so that part of the geometry is missing."),
    "degenerate-polygon": Rule(
        ERROR, "Degenerate polygon",
        "A polygon has fewer than three distinct points or no area."),
    "non-planar-polygon": Rule(
        WARNING, "Polygon is not planar",
        "The corner points deviate from the best-fit plane by more than the tolerance."),
    "open-solid": Rule(
        WARNING, "Solid is not closed",
        "The faces of a solid do not form a closed shell: some edges are not shared by "
        "exactly two faces."),
    "duplicate-id": Rule(
        ERROR, "Duplicate gml:id",
        "Two features carry the same gml:id; references to it are ambiguous."),
    "unknown-version-member": Rule(
        ERROR, "Version member not found",
        "A version lists a feature that is not part of the file."),
    "unknown-version": Rule(
        ERROR, "Version of a transition not found",
        "A version transition refers to a version that is not part of the file."),
    "unknown-relation-target": Rule(
        WARNING, "Related object not found",
        "A feature refers to another object (for example a building unit to a room) that "
        "is not part of the file."),
    "area-attribute-mismatch": Rule(
        WARNING, "Area attribute differs from the geometry",
        "The area stored as an attribute differs from the area computed from the polygons."),
}


@dataclass
class Finding:
    rule: str
    feature_id: str            # feature the finding belongs to ("" for file-level findings)
    object_id: str             # surface, geometry, version … the finding is about
    message: str
    value: Optional[float] = None

    @property
    def severity(self) -> str:
        return RULES[self.rule].severity


@dataclass
class Settings:
    planarity_tolerance_m: float = 0.01
    area_attribute: Optional[str] = None       # generic attribute holding a surface area in m²
    area_tolerance_m2: float = 0.05
    area_tolerance_relative: float = 0.01


def open_edges(polygons: Iterable[Polygon]) -> int:
    """Number of edges that are not shared by exactly two polygons (0 = closed shell)."""
    count: Dict[frozenset, int] = {}
    for poly in polygons:
        for ring in [poly.exterior] + list(poly.interiors):
            n = len(ring)
            for i in range(n):
                a, b = ring[i], ring[(i + 1) % n]
                if a != b:
                    key = frozenset((a, b))
                    count[key] = count.get(key, 0) + 1
    return sum(1 for c in count.values() if c != 2)


def _distinct(ring: Sequence[Tuple[float, float, float]]) -> int:
    return len(set(ring))


class Checker:
    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or Settings()
        self._ids: Set[str] = set()
        self._relations: List[Tuple[str, str, str]] = []     # (feature id, relation, target)

    # ------------------------------------------------------------ per city object

    def add_group(self, group: Sequence[Feature]) -> List[Finding]:
        """Check one top-level city object (``[root, *contained features]``)."""
        out: List[Finding] = []
        index = polygon_index(group)
        for f in group:
            if f.id in self._ids:
                out.append(Finding("duplicate-id", f.id, f.id,
                                   "%s %s occurs more than once" % (f.type, f.id)))
            self._ids.add(f.id)
            for name, targets in f.relations.items():
                self._relations.extend((f.id, name, t) for t in targets)
            for s in f.surfaces:
                for ref in s.unresolved:
                    out.append(Finding("unresolved-xlink", f.id, s.id,
                                       "%s %s: polygon %s not found" % (s.type, s.id, ref)))
                area = self._polygons(f.id, "%s %s" % (s.type, s.id), s.id, s.polygons, out)
                self._area_attribute(f.id, s, area, out)
            for g in f.geometries:
                label = "%s of %s" % (g.name, f.id)
                self._polygons(f.id, label, g.id or g.name, g.polygons, out)
                shared = []
                for ref in g.refs:
                    poly = index.get(ref)
                    if poly is None:
                        out.append(Finding("unresolved-xlink", f.id, g.id or g.name,
                                           "%s: polygon %s not found" % (label, ref)))
                    else:
                        shared.append(poly)
                if "Solid" in g.type:
                    edges = open_edges(list(g.polygons) + shared)
                    if edges:
                        out.append(Finding("open-solid", f.id, g.id or g.name,
                                           "%s: %d edges are not shared by exactly two faces"
                                           % (label, edges), float(edges)))
        return out

    def _polygons(self, feature_id: str, label: str, object_id: str,
                  polygons: Iterable[Polygon], out: List[Finding]) -> float:
        area = 0.0
        for poly in polygons:
            a = polygon_area(poly.exterior, poly.interiors)
            if _distinct(poly.exterior) < 3 or a == 0.0:
                out.append(Finding("degenerate-polygon", feature_id, object_id,
                                   "%s: polygon %s has no area" % (label, poly.id or "(no id)")))
                continue
            area += a
            dev = planarity_deviation(poly.exterior, poly.interiors)
            if dev is not None and dev > self.settings.planarity_tolerance_m:
                out.append(Finding("non-planar-polygon", feature_id, object_id,
                                   "%s: polygon %s deviates %.1f mm from its plane"
                                   % (label, poly.id or "(no id)", dev * 1000.0), dev))
        return area

    def _area_attribute(self, feature_id: str, surface, area: float, out: List[Finding]) -> None:
        name = self.settings.area_attribute
        if not name or not surface.polygons:
            return
        try:
            stated = float(surface.gen(name))
        except (TypeError, ValueError):
            return
        diff = abs(stated - area)
        limit = max(self.settings.area_tolerance_m2,
                    self.settings.area_tolerance_relative * max(area, stated))
        if diff > limit:
            out.append(Finding("area-attribute-mismatch", feature_id, surface.id,
                               "%s %s: attribute %s = %.3f m², geometry = %.3f m²"
                               % (surface.type, surface.id, name, stated, area), diff))

    # ------------------------------------------------------------ whole file

    def finish(self, model: CityModel) -> List[Finding]:
        """Rules that need all objects: versions, transitions and relations."""
        out: List[Finding] = []
        version_ids = {v.id for v in model.versions}
        for v in model.versions:
            for member in v.members:
                if member not in self._ids:
                    out.append(Finding("unknown-version-member", "", v.id,
                                       "Version %s: member %s not found" % (v.id, member)))
        for t in model.transitions:
            for role, ref in (("from", t.from_version), ("to", t.to_version)):
                if ref and ref not in version_ids:
                    out.append(Finding("unknown-version", "", t.id,
                                       "Transition %s: %s-version %s not found" % (t.id, role, ref)))
        for feature_id, name, target in self._relations:
            if target not in self._ids:
                out.append(Finding("unknown-relation-target", feature_id, feature_id,
                                   "%s: %s refers to %s, which is not in the file"
                                   % (feature_id, name, target)))
        return out


def check(source, settings: Optional[Settings] = None) -> List[Finding]:
    """All findings for a file (path or file object)."""
    from .reader import stream
    model = CityModel()
    checker = Checker(settings)
    findings: List[Finding] = []
    for group in stream(source, model):
        findings.extend(checker.add_group(group))
    findings.extend(checker.finish(model))
    return findings


def count_by_rule(findings: Iterable[Finding]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for f in findings:
        counts[f.rule] = counts.get(f.rule, 0) + 1
    return counts

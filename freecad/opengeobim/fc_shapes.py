# SPDX-License-Identifier: LGPL-2.1-or-later
"""Planned polygons -> OpenCascade shapes (FreeCAD ``Part``).

Rules, learned from real LoD2 data:

* Vertices are never moved. Neighbouring faces share exact corner points, and
  sewing them into a solid only works while that stays true.
* About a third of real-world polygons are not planar enough for OpenCascade's
  default tolerance. Such a face is built on the best-fit plane (Newell normal
  through the vertex centroid) and its tolerance is raised to cover the
  measured deviation - the geometry is kept, the tolerance is made honest.
* FreeCAD works in millimetres; the plan is in metres.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

import FreeCAD
import Part

from .citygml.geometry import newell_normal
from .scene import LocalPolygon, ShapeNode

MM_PER_M = 1000.0
MIN_TOLERANCE_MM = 1e-3


@dataclass
class ShapeStats:
    faces_exact: int = 0        # planar within OpenCascade's default tolerance
    faces_fitted: int = 0       # built on the best-fit plane with raised tolerance
    faces_failed: int = 0
    max_fit_deviation_mm: float = 0.0
    solids_closed: int = 0
    solids_open: int = 0


def _vector(p) -> FreeCAD.Vector:
    return FreeCAD.Vector(p[0] * MM_PER_M, p[1] * MM_PER_M, p[2] * MM_PER_M)


def _best_fit_plane(points: List[FreeCAD.Vector], rings: LocalPolygon):
    """(plane, largest vertex distance in mm) or (None, 0) for a degenerate ring."""
    nx, ny, nz = newell_normal(rings[0])
    normal = FreeCAD.Vector(nx, ny, nz)
    if normal.Length == 0.0:
        return None, 0.0
    normal.normalize()
    centre = FreeCAD.Vector(0, 0, 0)
    for p in points:
        centre += p
    centre.multiply(1.0 / len(points))
    deviation = max(abs((p - centre).dot(normal)) for p in points)
    return Part.Plane(centre, normal), deviation


def make_face(rings: LocalPolygon, stats: ShapeStats) -> Optional[Part.Face]:
    """Face with exterior ``rings[0]`` and holes ``rings[1:]``; ``None`` if impossible."""
    try:
        vectors = [[_vector(p) for p in ring] for ring in rings]
        wires = [Part.makePolygon(v + [v[0]]) for v in vectors]
    except Part.OCCError:
        stats.faces_failed += 1
        return None
    try:
        face = Part.Face(wires)
        if face.isValid() and face.Area > 0.0:
            stats.faces_exact += 1
            return face
    except Part.OCCError:
        pass
    plane, deviation = _best_fit_plane([p for ring in vectors for p in ring], rings)
    if plane is None:
        stats.faces_failed += 1
        return None
    try:
        face = Part.Face(plane, wires)
        face.fixTolerance(max(deviation * 1.5, MIN_TOLERANCE_MM))
        if face.isValid() and face.Area > 0.0:
            stats.faces_fitted += 1
            stats.max_fit_deviation_mm = max(stats.max_fit_deviation_mm, deviation)
            return face
    except Part.OCCError:
        pass
    stats.faces_failed += 1
    return None


def _solid(faces: List[Part.Face]) -> Optional[Part.Solid]:
    """Closed, valid solid sewn from ``faces`` or ``None``."""
    try:
        sewn = Part.makeCompound(faces)
        sewn.sewShape()
        shells = sewn.Shells
        if len(shells) != 1 or not shells[0].isClosed():
            return None
        solid = Part.Solid(shells[0])
        if solid.Volume < 0.0:
            solid.reverse()
        if solid.isValid() and solid.Volume > 0.0:
            return solid
    except Part.OCCError:
        pass
    return None


def make_shape(node: ShapeNode, stats: ShapeStats) -> Tuple[Part.Shape, Optional[float]]:
    """Shape for a plan node and, for solid nodes, the volume in m³ (``None`` = not closed).

    One face stays a face; several become a compound, so every polygon of a
    thematic surface remains an individually selectable face.
    """
    faces = [f for f in (make_face(rings, stats) for rings in node.polygons) if f is not None]
    if not faces:
        return Part.Shape(), None
    if node.solid:
        solid = _solid(faces)
        if solid is not None:
            stats.solids_closed += 1
            return solid, solid.Volume / MM_PER_M ** 3
        stats.solids_open += 1
    if len(faces) == 1:
        return faces[0], None
    return Part.makeCompound(faces), None

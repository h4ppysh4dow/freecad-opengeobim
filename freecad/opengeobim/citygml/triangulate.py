# SPDX-License-Identifier: LGPL-2.1-or-later
"""Triangulate planar 3D polygons with holes (standard library only).

Used for the lightweight overview: a city tile is shown as a few triangle
meshes instead of one CAD face per polygon.

Method: project the polygon onto the coordinate plane that is most parallel to
it, connect every hole to the outer ring by a bridge between two mutually
visible vertices, then clip ears. City model polygons are small (mostly 4 to
20 vertices), so the simple O(n²) method is fast enough and easy to verify:
the triangle areas must add up to the polygon area.

The triangles keep the orientation of the polygon (same normal direction).
"""
from __future__ import annotations

from typing import List, Sequence, Tuple

from .geometry import newell_normal

Point = Tuple[float, float, float]
Triangle = Tuple[Point, Point, Point]
P2 = Tuple[float, float]


def _cross(o: P2, a: P2, b: P2) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _area2(ring: Sequence[P2]) -> float:
    """Twice the signed area of a 2D ring (positive = counter-clockwise)."""
    s = 0.0
    n = len(ring)
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        s += a[0] * b[1] - b[0] * a[1]
    return s


def _segments_cross(p: P2, q: P2, a: P2, b: P2) -> bool:
    """True if the open segments p-q and a-b intersect properly or overlap in a point."""
    d1, d2 = _cross(a, b, p), _cross(a, b, q)
    d3, d4 = _cross(p, q, a), _cross(p, q, b)
    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and \
            ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)):
        return True
    # a vertex of one segment lying strictly inside the other also blocks the view
    for r, s, t, d in ((a, b, p, d1), (a, b, q, d2), (p, q, a, d3), (p, q, b, d4)):
        if d == 0.0 and min(r[0], s[0]) <= t[0] <= max(r[0], s[0]) \
                and min(r[1], s[1]) <= t[1] <= max(r[1], s[1]) and t != r and t != s:
            return True
    return False


def _inside(p: P2, a: P2, b: P2, c: P2) -> bool:
    """Point in the closed counter-clockwise triangle a, b, c."""
    return _cross(a, b, p) >= 0.0 and _cross(b, c, p) >= 0.0 and _cross(c, a, p) >= 0.0


def _bridge(outer: List[int], hole: List[int], pts: List[P2], blockers: List[List[int]]) -> List[int]:
    """Outer ring with ``hole`` spliced in through a bridge between two visible vertices."""
    best = None
    for hi, h in enumerate(hole):
        for oi, o in enumerate(outer):
            if pts[h] == pts[o]:
                continue
            d = (pts[h][0] - pts[o][0]) ** 2 + (pts[h][1] - pts[o][1]) ** 2
            if best is not None and d >= best[0]:
                continue
            visible = True
            for ring in blockers:
                n = len(ring)
                for k in range(n):
                    a, b = ring[k], ring[(k + 1) % n]
                    if a in (h, o) or b in (h, o):
                        continue
                    if _segments_cross(pts[h], pts[o], pts[a], pts[b]):
                        visible = False
                        break
                if not visible:
                    break
            if visible:
                best = (d, hi, oi)
    if best is None:                         # no visible pair (invalid polygon): closest pair
        best = min(((pts[h][0] - pts[o][0]) ** 2 + (pts[h][1] - pts[o][1]) ** 2, hi, oi)
                   for hi, h in enumerate(hole) for oi, o in enumerate(outer))
    _, hi, oi = best
    return outer[:oi + 1] + hole[hi:] + hole[:hi + 1] + outer[oi:]


def _clip_ears(ring: List[int], pts: List[P2]) -> List[Tuple[int, int, int]]:
    """Triangles (index triples) of a counter-clockwise ring that may repeat bridge vertices."""
    out: List[Tuple[int, int, int]] = []
    ring = list(ring)
    while len(ring) > 3:
        n = len(ring)
        clipped = False
        flattest = None
        for i in range(n):
            ia, ib, ic = ring[i - 1], ring[i], ring[(i + 1) % n]
            a, b, c = pts[ia], pts[ib], pts[ic]
            turn = _cross(a, b, c)
            if turn == 0.0 and (a == c or ia == ic or
                                (min(a[0], c[0]) <= b[0] <= max(a[0], c[0]) and
                                 min(a[1], c[1]) <= b[1] <= max(a[1], c[1]))):
                del ring[i]                  # collinear vertex or spike: no triangle needed
                clipped = True
                break
            if flattest is None or abs(turn) < flattest[0]:
                flattest = (abs(turn), i)
            if turn <= 0.0:
                continue                     # reflex corner
            if any(_inside(pts[j], a, b, c) for j in ring
                   if j not in (ia, ib, ic) and pts[j] not in (a, b, c)):
                continue
            out.append((ia, ib, ic))
            del ring[i]
            clipped = True
            break
        if not clipped:                      # numerically stuck (self-touching or invalid input)
            i = flattest[1]
            ia, ib, ic = ring[i - 1], ring[i], ring[(i + 1) % len(ring)]
            if _cross(pts[ia], pts[ib], pts[ic]) > 0.0:
                out.append((ia, ib, ic))
            del ring[i]
    if len(ring) == 3 and _cross(pts[ring[0]], pts[ring[1]], pts[ring[2]]) > 0.0:
        out.append((ring[0], ring[1], ring[2]))
    return out


def triangulate(exterior: Sequence[Point], interiors: Sequence[Sequence[Point]] = ()) -> List[Triangle]:
    """Triangles covering the polygon; empty for a degenerate polygon.

    Rings are open or closed lists of (x, y, z). The result has the polygon's
    orientation. Rings are assumed to be planar and simple; for other input
    the result still covers the polygon approximately and never raises.
    """
    nx, ny, nz = newell_normal(exterior)
    ax, ay, az = abs(nx), abs(ny), abs(nz)
    if ax == 0.0 and ay == 0.0 and az == 0.0:
        return []
    if az >= ax and az >= ay:                # drop the axis the polygon is most perpendicular to
        u, v, flip = 0, 1, nz < 0.0
    elif ax >= ay:
        u, v, flip = 1, 2, nx < 0.0
    else:
        u, v, flip = 2, 0, ny < 0.0

    points3: List[Point] = []
    pts: List[P2] = []
    rings: List[List[int]] = []
    for ring in [exterior] + list(interiors):
        ring = list(ring)
        if len(ring) > 1 and ring[0] == ring[-1]:
            ring.pop()
        idx = []
        for p in ring:
            if idx and points3[idx[-1]] == tuple(p):
                continue                     # repeated point
            idx.append(len(points3))
            points3.append((p[0], p[1], p[2]))
            pts.append((-p[u], p[v]) if flip else (p[u], p[v]))
        if len(idx) >= 3:
            rings.append(idx)
        elif not rings:
            return []                        # degenerate exterior
    outer, holes = rings[0], rings[1:]
    if _area2([pts[i] for i in outer]) < 0.0:
        outer.reverse()
    for hole in holes:
        if _area2([pts[i] for i in hole]) > 0.0:
            hole.reverse()                   # holes run clockwise
    # rightmost hole first: its bridge cannot cross a hole that is still unconnected
    holes.sort(key=lambda h: max(pts[i][0] for i in h), reverse=True)
    for k, hole in enumerate(holes):
        outer = _bridge(outer, hole, pts, [outer] + holes[k:])

    return [(points3[a], points3[b], points3[c]) for a, b, c in _clip_ears(outer, pts)]


def triangle_area(t: Triangle) -> float:
    a, b, c = t
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    cx, cy, cz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    return 0.5 * (cx * cx + cy * cy + cz * cz) ** 0.5

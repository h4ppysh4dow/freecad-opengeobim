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


def _in_cone(apex: P2, left: P2, right: P2, q: P2) -> bool:
    """True if ``q`` lies strictly inside the corner of the counter-clockwise triangle
    (apex, left, right) at ``apex``: an edge from the apex towards ``q`` enters the triangle."""
    return _cross(apex, left, q) > 0.0 and _cross(apex, q, right) > 0.0


def _leaves_into_interior(pts: List[P2], ring: List[int], k: int, target: P2) -> bool:
    """True if the segment from position ``k`` of ``ring`` to ``target`` starts inside the
    polygon. The polygon's interior is on the left of the ring (outer ring counter-clockwise,
    holes clockwise). A ring that was already bridged visits some vertices twice; each visit
    has its own corner, and a bridge must leave through the corner of the visit it is
    attached to. Leaving along a ring edge does not count as inside."""
    v = pts[ring[k]]
    before, after = pts[ring[k - 1]], pts[ring[(k + 1) % len(ring)]]
    left_of_in, left_of_out = _cross(before, v, target) > 0.0, _cross(v, after, target) > 0.0
    if _cross(before, v, after) >= 0.0:      # convex or straight corner
        return left_of_in and left_of_out
    return left_of_in or left_of_out         # reflex corner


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
            if not (_leaves_into_interior(pts, hole, hi, pts[o]) and
                    _leaves_into_interior(pts, outer, oi, pts[h])):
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


def _clip_ears(ring: List[int], pts: List[P2]) -> Tuple[List[Tuple[int, int, int]], int]:
    """Triangles (index triples) of a counter-clockwise ring, and how often it got stuck.

    After bridging, the ring visits the bridge vertices twice. Such a repeated
    vertex must be able to block an ear although it coincides with one of the
    ear's corners, so vertices are told apart by their position in the ring,
    not by their coordinates: a second visit of a corner blocks the ear if the
    ring continues from there into the triangle. Any other vertex blocks it if
    it lies inside the triangle or on the new edge.
    """
    out: List[Tuple[int, int, int]] = []
    ring = list(ring)
    stuck = 0
    while len(ring) > 3:
        n = len(ring)
        clipped = False
        flattest = None
        for i in range(n):
            ia, ib, ic = ring[i - 1], ring[i], ring[(i + 1) % n]
            a, b, c = pts[ia], pts[ib], pts[ic]
            turn = _cross(a, b, c)
            if turn == 0.0:
                if any(pts[ring[j]] == b for j in range(n) if j != i):
                    continue                 # the ring touches itself here: keep the vertex
                spike = a == c or not (min(a[0], c[0]) <= b[0] <= max(a[0], c[0]) and
                                       min(a[1], c[1]) <= b[1] <= max(a[1], c[1]))
                if not spike and a != b and b != c:
                    # Straight in the projection, but possibly not in 3D (real polygons are
                    # slightly non-planar): keep the sliver so shared edges stay closed.
                    out.append((ia, ib, ic))
                del ring[i]
                clipped = True
                break
            if flattest is None or abs(turn) < flattest[0]:
                flattest = (abs(turn), i)
            if turn < 0.0:
                continue                     # reflex corner
            blocked = False
            for j in range(n):
                if j == i or j == (i - 1) % n or j == (i + 1) % n:
                    continue
                p = pts[ring[j]]
                if p == a or p == b or p == c:
                    # the ring passes through a corner of the ear a second time
                    q1, q2 = pts[ring[j - 1]], pts[ring[(j + 1) % n]]
                    if p == a:
                        blocked = _in_cone(a, b, c, q1) or _in_cone(a, b, c, q2)
                    elif p == b:
                        blocked = _in_cone(b, c, a, q1) or _in_cone(b, c, a, q2)
                    else:
                        blocked = _in_cone(c, a, b, q1) or _in_cone(c, a, b, q2)
                else:
                    d1, d2, d3 = _cross(a, b, p), _cross(b, c, p), _cross(c, a, p)
                    if d1 > 0.0 and d2 > 0.0 and d3 >= 0.0:
                        blocked = True       # inside, or on the new edge c-a
                    elif d3 > 0.0 and ((d1 == 0.0 and d2 > 0.0) or (d2 == 0.0 and d1 > 0.0)):
                        # the ring touches the edge a-b or b-c: it blocks the ear if it
                        # continues from there to the inner side of that edge
                        e1, e2 = (a, b) if d1 == 0.0 else (b, c)
                        q1, q2 = pts[ring[j - 1]], pts[ring[(j + 1) % n]]
                        blocked = _cross(e1, e2, q1) > 0.0 or _cross(e1, e2, q2) > 0.0
                if blocked:
                    break
            if blocked:
                continue
            out.append((ia, ib, ic))
            del ring[i]
            clipped = True
            break
        if not clipped and flattest is None:
            break                            # only a bridge walked back and forth is left: no area
        if not clipped:                      # self-touching or invalid input: result is approximate
            stuck += 1
            i = flattest[1]
            ia, ib, ic = ring[i - 1], ring[i], ring[(i + 1) % len(ring)]
            if _cross(pts[ia], pts[ib], pts[ic]) > 0.0:
                out.append((ia, ib, ic))
            del ring[i]
    if len(ring) == 3 and _cross(pts[ring[0]], pts[ring[1]], pts[ring[2]]) >= 0.0:
        out.append((ring[0], ring[1], ring[2]))
    return out, stuck


def triangulate(exterior: Sequence[Point], interiors: Sequence[Sequence[Point]] = ()) -> List[Triangle]:
    """Triangles covering the polygon; empty for a degenerate polygon.

    Rings are open or closed lists of (x, y, z). The result has the polygon's
    orientation. Rings are assumed to be planar and simple; for other input
    the result still covers the polygon approximately and never raises.
    """
    return triangulate_checked(exterior, interiors)[0]


def triangulate_checked(exterior: Sequence[Point],
                        interiors: Sequence[Sequence[Point]] = ()) -> Tuple[List[Triangle], bool]:
    """Like ``triangulate``; the flag is ``False`` if the result is only approximate
    (the polygon is not simple, for example rings that cross or touch)."""
    nx, ny, nz = newell_normal(exterior)
    ax, ay, az = abs(nx), abs(ny), abs(nz)
    if ax == 0.0 and ay == 0.0 and az == 0.0:
        return [], True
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
            return [], True                  # degenerate exterior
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

    expected = sum(abs(_area2([pts[i] for i in ring])) * (1.0 if k == 0 else -1.0)
                   for k, ring in enumerate(rings))
    indices, stuck = _clip_ears(outer, pts)
    covered = sum(_cross(pts[a], pts[b], pts[c]) for a, b, c in indices)
    exact = stuck == 0 and abs(covered - expected) <= 1e-9 * max(abs(expected), 1e-12)
    triangles = [(points3[a], points3[b], points3[c]) for a, b, c in indices]
    return [t for t in triangles if triangle_area(t) > 0.0], exact


def triangle_area(t: Triangle) -> float:
    a, b, c = t
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    cx, cy, cz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    return 0.5 * (cx * cx + cy * cy + cz * cz) ** 0.5

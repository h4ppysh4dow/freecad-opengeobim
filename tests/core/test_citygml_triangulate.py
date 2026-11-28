# SPDX-License-Identifier: LGPL-2.1-or-later
import math
import random
from pathlib import Path

import pytest

from freecad.opengeobim.citygml import read
from freecad.opengeobim.citygml.geometry import newell_normal, polygon_area
from freecad.opengeobim.citygml.triangulate import (
    triangle_area, triangulate, triangulate_checked)

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "citygml"


def total(triangles):
    return sum(triangle_area(t) for t in triangles)


def normal_sum(triangles):
    n = [0.0, 0.0, 0.0]
    for t in triangles:
        for i, c in enumerate(newell_normal(t)):
            n[i] += c
    return n


def test_square_and_orientation():
    square = [(0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0)]
    up = triangulate(square)
    assert len(up) == 2 and total(up) == pytest.approx(4.0)
    assert normal_sum(up)[2] > 0
    down = triangulate(list(reversed(square)))
    assert normal_sum(down)[2] < 0                          # orientation is kept
    assert triangulate(square + [square[0]]) == up          # closed ring is accepted


def test_vertical_wall_with_window_hole():
    wall = [(0, 0, 0), (10, 0, 0), (10, 0, 6), (0, 0, 6)]
    hole = [(2, 0, 1), (2, 0, 2.5), (4, 0, 2.5), (4, 0, 1)]
    tris = triangulate(wall, [hole])
    assert total(tris) == pytest.approx(60.0 - 3.0)
    ny = normal_sum(tris)[1]
    assert ny * newell_normal(wall)[1] > 0
    centre = (3.0, 0.0, 1.75)                               # no triangle covers the hole
    for a, b, c in tris:
        assert not _contains_xz(centre, a, b, c)


def _contains_xz(p, a, b, c):
    def s(u, v, w):
        return (v[0] - u[0]) * (w[2] - u[2]) - (v[2] - u[2]) * (w[0] - u[0])
    d = [s(a, b, p), s(b, c, p), s(c, a, p)]
    return all(x > 1e-9 for x in d) or all(x < -1e-9 for x in d)


def test_concave_polygon_two_holes_and_collinear_points():
    outer = [(0, 0, 5), (4, 0, 5), (8, 0, 5), (8, 8, 5), (4, 8, 5), (4, 4, 5), (0, 4, 5)]
    holes = [[(1, 1, 5), (1, 2, 5), (2, 2, 5), (2, 1, 5)], [(5, 5, 5), (5, 7, 5), (7, 7, 5), (7, 5, 5)]]
    tris = triangulate(outer, holes)
    assert total(tris) == pytest.approx(8 * 4 + 4 * 4 - 1 - 4)
    assert all(triangle_area(t) > 0 for t in tris)


def test_degenerate_input_gives_no_triangles():
    assert triangulate([(0, 0, 0), (1, 0, 0), (2, 0, 0)]) == []
    assert triangulate([(0, 0, 0), (1, 1, 1)]) == []
    assert triangulate([]) == []


def test_random_star_polygons_in_tilted_planes():
    rng = random.Random(7)
    tested = 0
    for _ in range(400):
        n = rng.randint(3, 14)
        angles = sorted(rng.uniform(0, 2 * math.pi) for _ in range(n))
        gaps = [b - a for a, b in zip(angles, angles[1:])] + [angles[0] + 2 * math.pi - angles[-1]]
        if max(gaps) > 2.4 or min(gaps) < 1e-3:             # keep the origin (and the hole) inside
            continue
        tested += 1
        radii = [rng.uniform(1, 5) for _ in angles]
        ring2 = [(r * math.cos(a), r * math.sin(a)) for r, a in zip(radii, angles)]
        hole2 = [(0.3 * math.cos(a), 0.3 * math.sin(a)) for a in (0.0, 2.0, 4.0)]
        ex, ey = (rng.uniform(-1, 1) for _ in range(2))     # plane z = ex*x + ey*y, rotated axes
        axes = rng.choice([(0, 1, 2), (1, 2, 0), (2, 0, 1)])

        def lift(p):
            q = (p[0], p[1], ex * p[0] + ey * p[1] + 100.0)
            return tuple(q[axes.index(i)] for i in range(3))
        ring, hole = [lift(p) for p in ring2], [lift(p) for p in hole2]
        tris = triangulate(ring, [hole])
        assert total(tris) == pytest.approx(polygon_area(ring, [hole]), rel=1e-9)
        n_poly, n_tris = newell_normal(ring), normal_sum(tris)
        assert sum(a * b for a, b in zip(n_poly, n_tris)) > 0
    assert tested > 100


@pytest.mark.parametrize("name", ["v1_lod2_xlink_solid.gml", "v2_lod3_opening_room.gml",
                                  "v3_versions_interior.gml", "ogc/BuildingUnits_Storeys_xlink.gml",
                                  "ogc/historicalSuccession_CityGML_3.0_LOD2_Versioning.gml"])
def test_all_fixture_polygons_keep_their_area(name):
    model = read(str(FIX / name))
    count = 0
    for f in model.features:
        for _, poly in f.iter_polygons():
            tris = triangulate(poly.exterior, poly.interiors)
            # real polygons are slightly non-planar: the folded triangles are a bit larger
            assert total(tris) == pytest.approx(polygon_area(poly.exterior, poly.interiors), rel=2e-3)
            count += 1
    assert count > 0


def _rect(x0, y0, x1, y1, clockwise=False):
    ring = [(x0, y0, 0.0), (x1, y0, 0.0), (x1, y1, 0.0), (x0, y1, 0.0)]
    return ring[::-1] if clockwise else ring


def _covers(tris, x, y):
    for a, b, c in tris:
        d = [(q[0] - p[0]) * (y - p[1]) - (q[1] - p[1]) * (x - p[0])
             for p, q in ((a, b), (b, c), (c, a))]
        if all(v > 1e-12 for v in d) or all(v < -1e-12 for v in d):
            return True
    return False


def test_two_holes_whose_bridges_run_along_ring_edges():
    # Found in review: a bridge between the holes is collinear with their edges, and the
    # repeated bridge vertices used to let an ear cover the small hole (90.5 instead of 87 m2).
    outer = _rect(0, 0, 10, 10)
    big, small = _rect(4, 3, 7, 7, True), _rect(6, 8, 7, 9, True)
    for r1 in range(4):
        for r2 in range(4):
            a, b = big[r1:] + big[:r1], small[r2:] + small[:r2]
            for holes in ([a, b], [b, a], [a[::-1], b[::-1]]):
                tris, exact = triangulate_checked(outer, holes)
                assert exact
                assert total(tris) == pytest.approx(100 - 12 - 1)
                assert not _covers(tris, 6.5, 8.5) and not _covers(tris, 5.5, 5.0)
                assert _covers(tris, 1.03, 1.11) and _covers(tris, 6.37, 7.53)   # generic points, not on edges


def test_grid_of_holes_with_many_collinear_bridges():
    outer = _rect(0, 0, 20, 20)
    holes = [_rect(2 + 4 * i, 2 + 4 * j, 4 + 4 * i, 4 + 4 * j, True)
             for i in range(4) for j in range(4)]
    random.Random(3).shuffle(holes)
    tris, exact = triangulate_checked(outer, holes)
    assert exact and total(tris) == pytest.approx(400 - 16 * 4)
    assert not any(_covers(tris, 3 + 4 * i, 3 + 4 * j) for i in range(4) for j in range(4))


def test_vertex_on_a_straight_edge_is_kept_when_it_leaves_the_plane():
    # Roof and wall share the edge (0,0,0)-(1,0,0.03)-(2,0,0). In the roof's projection the
    # middle point is collinear; dropping it would open a gap to the wall.
    roof = [(0, 0, 0), (1, 0, 0.03), (2, 0, 0), (2, 2, 0), (0, 2, 0)]
    wall = [(0, 0, 0), (0, 0, -3), (2, 0, -3), (2, 0, 0), (1, 0, 0.03)]
    middle = (1, 0, 0.03)
    for shift in range(5):
        ring = roof[shift:] + roof[:shift]
        assert any(middle in t for t in triangulate(ring)), shift
    assert any(middle in t for t in triangulate(wall))


def test_invalid_polygon_is_reported_as_approximate():
    bow_tie = [(0, 0, 0), (2, 2, 0), (2, 0, 0), (0, 2, 0), (1, 3, 0)]
    tris, exact = triangulate_checked(bow_tie)
    assert not exact and isinstance(tris, list)


def test_random_grid_aligned_holes():
    # Grid-aligned rectangles produce every kind of collinear and touching configuration.
    rng = random.Random(11)
    for _ in range(300):
        cells = [(i, j) for i in range(5) for j in range(5)]
        rng.shuffle(cells)
        holes = []
        for i, j in cells[:rng.randint(1, 8)]:
            x0, y0 = 1 + 4 * i, 1 + 4 * j
            w, h = rng.choice([1, 2, 3]), rng.choice([1, 2, 3])
            ring = _rect(x0, y0, x0 + w, y0 + h, rng.random() < 0.5)
            k = rng.randint(0, 3)
            holes.append(ring[k:] + ring[:k])
        outer = _rect(0, 0, 21, 21, rng.random() < 0.5)
        tris, exact = triangulate_checked(outer, holes)
        expected = 21 * 21 - sum(polygon_area(h) for h in holes)
        assert exact and total(tris) == pytest.approx(expected)
        for hole in holes:
            xs, ys = [p[0] for p in hole], [p[1] for p in hole]
            assert not _covers(tris, sum(xs) / 4, sum(ys) / 4)

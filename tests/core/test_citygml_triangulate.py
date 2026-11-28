# SPDX-License-Identifier: LGPL-2.1-or-later
import math
import random
from pathlib import Path

import pytest

from freecad.opengeobim.citygml import read
from freecad.opengeobim.citygml.geometry import newell_normal, polygon_area
from freecad.opengeobim.citygml.triangulate import triangle_area, triangulate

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

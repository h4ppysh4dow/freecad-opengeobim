"""AP03.1 Geometrie-Hilfen: Newell-Fläche, Ebenheit, fester Projektursprung."""

import math
import struct

import pytest

from freecad.opengeobim.citygml.geometry import (
    Bounds,
    ProjectOrigin,
    float32_step,
    newell_normal,
    planarity_deviation,
    polygon_area,
    ring_area,
    snap_origin,
)

X0, Y0, Z0 = 642500.0, 5357000.0, 480.0


def _f32(v: float) -> float:
    return struct.unpack("f", struct.pack("f", v))[0]


def test_area_of_axis_aligned_and_tilted_rectangles():
    floor = [(0, 0, 0), (4, 0, 0), (4, 3, 0), (0, 3, 0)]
    assert ring_area(floor) == pytest.approx(12.0)
    # Dachfläche 45°: Grundriss 4 × 3, Fläche 4 × 3·√2
    roof = [(0, 0, 0), (4, 0, 0), (4, 3, 3), (0, 3, 3)]
    assert ring_area(roof) == pytest.approx(12.0 * math.sqrt(2))
    # closed ring (GML-style) gives the same result
    assert ring_area(floor + [floor[0]]) == pytest.approx(12.0)


def test_area_with_hole_independent_of_hole_orientation():
    ext = [(0, 0, 0), (10, 0, 0), (10, 0, 6), (0, 0, 6)]
    hole = [(2, 0, 1), (4, 0, 1), (4, 0, 2.5), (2, 0, 2.5)]
    assert polygon_area(ext, [hole]) == pytest.approx(57.0)
    assert polygon_area(ext, [hole[::-1]]) == pytest.approx(57.0)


def test_newell_at_utm_coordinates_is_exact():
    """Rechnen relativ zum ersten Punkt: 0,2 m² bei UTM-Werten ohne Auslöschung."""
    ring = [(X0, Y0, Z0), (X0 + 0.5, Y0, Z0), (X0 + 0.5, Y0 + 0.4, Z0), (X0, Y0 + 0.4, Z0)]
    assert ring_area(ring) == pytest.approx(0.2, rel=1e-9)
    nx, ny, nz = newell_normal(ring)
    assert nx == pytest.approx(0) and ny == pytest.approx(0) and nz > 0


def test_degenerate_ring():
    assert polygon_area([(0, 0, 0), (1, 1, 1)]) == 0.0
    assert planarity_deviation([(0, 0, 0), (1, 0, 0), (2, 0, 0)]) is None


def test_planarity_deviation():
    flat = [(0, 0, 0), (4, 0, 0), (4, 3, 0), (0, 3, 0)]
    assert planarity_deviation(flat) == pytest.approx(0.0)
    warped = [(0, 0, 0), (4, 0, 0), (4, 3, 0.02), (0, 3, 0)]   # eine Ecke 2 cm angehoben
    dev = planarity_deviation(warped)
    assert 0.004 < dev < 0.02
    utm = [(X0 + x, Y0 + y, Z0 + z) for x, y, z in warped]
    assert planarity_deviation(utm) == pytest.approx(dev, abs=1e-9)


def test_project_origin_roundtrip_and_float32_gain():
    origin = ProjectOrigin(642000.0, 5356000.0, 0.0)
    p = (642150.787, 5357331.375, 482.87)
    local = origin.to_local(p)
    assert local == pytest.approx((150.787, 1331.375, 482.87))
    assert origin.to_world(local) == pytest.approx(p, abs=1e-9)
    # float32: Weltkoordinate verliert ~0,5 m in y, lokale nur < 0,1 mm
    assert abs(_f32(p[1]) - p[1]) > 0.1
    assert max(abs(_f32(v) - v) for v in local) < 1e-4
    assert origin.ring_to_local([p, p]) == [local, local]


def test_snap_origin_and_float32_step():
    o = snap_origin((641967.81, 5356003.053, 470.307))
    assert o.as_tuple() == (641000.0, 5356000.0, 0.0)
    assert float32_step(5357331.375) == 0.5
    assert float32_step(1331.375) < 1e-3


def test_bounds():
    b = Bounds()
    assert b.empty and b.as_tuple() is None
    b.add_ring([(1, 2, 3), (-1, 5, 0)])
    assert b.as_tuple() == ((-1, 2, 0), (1, 5, 3))

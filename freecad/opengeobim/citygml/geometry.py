"""AP03.1 Geometrie-Hilfen für den CityGML-Kern (nur Standardbibliothek, float64).

- Fläche eines 3D-Polygons über die Newell-Normale (Innenringe werden abgezogen).
- Ebenheit: größter Abstand eines Eckpunkts von der Ausgleichsebene
  (Newell-Normale durch den Schwerpunkt der Eckpunkte).
- Fester Projektursprung: UTM-Koordinaten (≈ 6·10⁵ / 5·10⁶ m) verlieren in
  float32 (Anzeige in FreeCAD/Rhino/WebGL) Zentimeter. Darum vor der Anzeige
  einen festen Ursprung abziehen – einmal je Projekt festlegen, nie je Kachel,
  sonst passen benachbarte Kacheln nicht mehr zusammen.

Ringe sind offen (ohne wiederholten Schlusspunkt); geschlossene Ringe stören
die Formeln aber nicht.
"""

from __future__ import annotations

import math
from typing import Iterable, List, Optional, Sequence, Tuple

Vec = Tuple[float, float, float]


def newell_normal(ring: Sequence[Sequence[float]]) -> Vec:
    """Newell-Vektor eines Rings; Länge = 2 × Fläche, Richtung nach Umlaufsinn.

    Rechnet relativ zum ersten Punkt, damit große UTM-Werte keine Auslöschung
    verursachen.
    """
    n = len(ring)
    if n < 3:
        return (0.0, 0.0, 0.0)
    x0, y0, z0 = ring[0][0], ring[0][1], ring[0][2]
    nx = ny = nz = 0.0
    px, py, pz = 0.0, 0.0, 0.0
    for i in range(1, n + 1):
        q = ring[i % n]
        qx, qy, qz = q[0] - x0, q[1] - y0, q[2] - z0
        nx += (py - qy) * (pz + qz)
        ny += (pz - qz) * (px + qx)
        nz += (px - qx) * (py + qy)
        px, py, pz = qx, qy, qz
    return (nx, ny, nz)


def _norm(v: Vec) -> float:
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def ring_area(ring: Sequence[Sequence[float]]) -> float:
    """Fläche eines (ebenen) 3D-Rings."""
    return 0.5 * _norm(newell_normal(ring))


def polygon_area(exterior: Sequence[Sequence[float]],
                 interiors: Iterable[Sequence[Sequence[float]]] = ()) -> float:
    """Fläche eines 3D-Polygons: Außenring minus Innenringe (projiziert auf die Außennormale)."""
    ne = newell_normal(exterior)
    le = _norm(ne)
    if le == 0.0:
        return 0.0
    u = (ne[0] / le, ne[1] / le, ne[2] / le)
    area = le
    for ring in interiors:
        ni = newell_normal(ring)
        area -= abs(ni[0] * u[0] + ni[1] * u[1] + ni[2] * u[2])
    return 0.5 * area


def surface_area(polygons) -> float:
    """Summe der Polygonflächen (Objekte mit ``exterior``/``interiors``)."""
    return sum(polygon_area(p.exterior, p.interiors) for p in polygons)


def planarity_deviation(exterior: Sequence[Sequence[float]],
                        interiors: Iterable[Sequence[Sequence[float]]] = ()) -> Optional[float]:
    """Größter Abstand (m) eines Eckpunkts von der Ausgleichsebene; None bei entartetem Ring."""
    ne = newell_normal(exterior)
    le = _norm(ne)
    if le == 0.0:
        return None
    u = (ne[0] / le, ne[1] / le, ne[2] / le)
    pts: List[Sequence[float]] = list(exterior)
    for ring in interiors:
        pts.extend(ring)
    x0, y0, z0 = pts[0][0], pts[0][1], pts[0][2]
    d = [(p[0] - x0) * u[0] + (p[1] - y0) * u[1] + (p[2] - z0) * u[2] for p in pts]
    c = sum(d) / len(d)
    return max(abs(v - c) for v in d)


class Bounds:
    """Achsparalleler Hüllquader, inkrementell erweiterbar."""

    __slots__ = ("min", "max")

    def __init__(self) -> None:
        self.min = [math.inf, math.inf, math.inf]
        self.max = [-math.inf, -math.inf, -math.inf]

    def add_ring(self, ring: Iterable[Sequence[float]]) -> None:
        lo, hi = self.min, self.max
        for p in ring:
            x, y, z = p[0], p[1], p[2]
            if x < lo[0]:
                lo[0] = x
            if x > hi[0]:
                hi[0] = x
            if y < lo[1]:
                lo[1] = y
            if y > hi[1]:
                hi[1] = y
            if z < lo[2]:
                lo[2] = z
            if z > hi[2]:
                hi[2] = z

    @property
    def empty(self) -> bool:
        return self.min[0] > self.max[0]

    def as_tuple(self) -> Optional[Tuple[Vec, Vec]]:
        if self.empty:
            return None
        return (tuple(self.min), tuple(self.max))  # type: ignore[return-value]


class ProjectOrigin:
    """Fester Projektursprung (Weltkoordinaten in float64).

    ``local = world − origin``; ``world = local + origin``. Der Ursprung wird
    übergeben (z. B. aus der Projektkonfiguration) und als Georeferenz mit in
    die Zieldatei geschrieben.
    """

    __slots__ = ("x", "y", "z")

    def __init__(self, x: float, y: float, z: float = 0.0) -> None:
        self.x, self.y, self.z = float(x), float(y), float(z)

    def __repr__(self) -> str:
        return "ProjectOrigin(%r, %r, %r)" % (self.x, self.y, self.z)

    def as_tuple(self) -> Vec:
        return (self.x, self.y, self.z)

    def to_local(self, p: Sequence[float]) -> Vec:
        return (p[0] - self.x, p[1] - self.y, p[2] - self.z)

    def to_world(self, p: Sequence[float]) -> Vec:
        return (p[0] + self.x, p[1] + self.y, p[2] + self.z)

    def ring_to_local(self, ring: Iterable[Sequence[float]]) -> List[Vec]:
        x0, y0, z0 = self.x, self.y, self.z
        return [(p[0] - x0, p[1] - y0, p[2] - z0) for p in ring]


def snap_origin(point: Sequence[float], grid: float = 1000.0, z: float = 0.0) -> ProjectOrigin:
    """Vorschlag für einen Projektursprung: Punkt auf ``grid`` m abgerundet, z fest.

    Nur zum einmaligen Festlegen je Projekt gedacht (z. B. aus der Südwestecke
    des Untersuchungsgebiets), nicht je Kachel aufrufen.
    """
    return ProjectOrigin(math.floor(point[0] / grid) * grid,
                         math.floor(point[1] / grid) * grid, z)


def float32_step(value: float) -> float:
    """Abstand benachbarter float32-Werte bei ``value`` (Auflösung der Anzeige)."""
    if value == 0.0:
        return 2.0 ** -149
    _, e = math.frexp(abs(value))
    return 2.0 ** (e - 24)

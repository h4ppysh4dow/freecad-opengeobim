"""Programmunabhängiger CityGML-Kern (AP03): lesen, Zwischenmodell, Geometrie-Hilfen.

Nur Standardbibliothek, Python ≥ 3.9 (FreeCAD 1.1: 3.11, Rhino 8: CPython 3.9).
Die Module importieren sich gegenseitig relativ, damit das Paket auch als
eigenständiges ``citygml`` in FreeCAD oder Rhino eingebunden werden kann.
"""

from .model import (  # noqa: F401
    Address,
    CityModel,
    ExternalReference,
    Feature,
    GenericAttribute,
    Geometry,
    Polygon,
    Surface,
    Transaction,
    Version,
    VersionTransition,
    polygon_index,
)
from .reader import detect_version, read, stream  # noqa: F401

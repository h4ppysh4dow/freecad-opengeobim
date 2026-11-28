"""AP03.1 Neutrales Zwischenmodell für CityGML 1.0/2.0/3.0.

Nur Standardbibliothek und Python-3.9-Syntax, damit derselbe Kern im Container,
in FreeCAD (Python 3.11) und in Rhino 8 (CPython 3.9) läuft.

Aufbau
------
``CityModel``
    Kopfdaten (Version, CRS, Envelope), alle Objekte flach in Dokumentreihenfolge
    (``features``), Versionen und Versionsübergänge (nur 3.0).
``Feature``
    Ein Stadtobjekt (Building, BuildingPart, Storey, BuildingRoom, BuildingUnit,
    BuildingConstructiveElement, BuildingInstallation, Window, Door …).
    Enthaltene Objekte stehen als eigene Features in ``CityModel.features``;
    ``parent``/``children`` verweisen über die IDs. Reine XLink-Beziehungen
    (z. B. BuildingUnit → BuildingRoom) stehen in ``relations``.
``Surface``
    Eine thematische Fläche (RoofSurface, WallSurface, …, WindowSurface) in
    einer LoD. Füllflächen (3.0 ``con:fillingSurface``; 1.0/2.0 ``bldg:opening``)
    sind eigene Surfaces mit ``parent_surface``.
``Geometry``
    Eine LoD-Geometrie direkt am Feature (``lod2Solid``, ``lod1Solid``,
    ``lod0MultiSurface`` …).
``Polygon``
    Außenring und Innenringe als Listen von (x, y, z) in float64.

Eigentum an Polygonen (keine Doppelzählung)
-------------------------------------------
Jedes Polygon gehört genau einem Ort: der ersten thematischen Fläche, die es
enthält (direkt oder per XLink), sonst der Geometrie, in der es steht.
``Geometry.refs`` nennt die IDs der Polygone, die woanders liegen. Ein
``lod2Solid`` aus lauter XLinks (bayerische LoD2-Kacheln) hat daher leere
``polygons`` und 6 ``refs``; ein Solid mit eingebetteten Polygonen, auf das
eine WallSurface per XLink zeigt (Beispiel E/A/B), gibt dieses eine Polygon an
die Fläche ab und führt es danach nur noch in ``refs``.

Ringe sind offen gespeichert: Der in GML wiederholte Schlusspunkt fehlt; ein
Writer hängt ihn wieder an.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, NamedTuple, Optional, Tuple

Point = Tuple[float, float, float]
Ring = List[Point]

# Thematische Flächen aus 1.0/2.0 (bldg:opening) heißen im Modell wie in 3.0.
OPENING_SURFACE = {"Window": "WindowSurface", "Door": "DoorSurface"}


class GenericAttribute(NamedTuple):
    """Wert eines generischen Attributs (gen:*Attribute).

    ``type``: string, int, double, date, uri, measure, code oder set.
    Bei ``set`` ist ``value`` ein dict Name → GenericAttribute.
    """

    value: Any
    type: str = "string"
    uom: Optional[str] = None


@dataclass
class ExternalReference:
    """core:externalReference (1.0/2.0: externalObject/name|uri; 3.0: targetResource)."""

    information_system: Optional[str] = None
    target: Optional[str] = None
    relation_type: Optional[str] = None


@dataclass
class Address:
    """Adresse aus xAL 2 (CityGML 1.0/2.0) oder xAL 3 (CityGML 3.0).

    ``street`` enthält in bayerischen Daten bereits die Hausnummer.
    ``fields`` hält alle Blattwerte mit ihrem lokalen Pfad (verlustarm).
    """

    id: Optional[str] = None
    country: Optional[str] = None
    locality: Optional[str] = None
    street: Optional[str] = None
    house_number: Optional[str] = None
    postal_code: Optional[str] = None
    fields: Dict[str, str] = field(default_factory=dict)


@dataclass
class Polygon:
    id: Optional[str] = None
    exterior: Ring = field(default_factory=list)
    interiors: List[Ring] = field(default_factory=list)


@dataclass
class CityObject:
    """Gemeinsame Felder von Feature und Surface (beide sind in CityGML Features)."""

    id: str = ""
    type: str = ""
    module: str = ""                     # bldg, con, gen, core … (Namensraum-Kürzel)
    id_generated: bool = False           # True: Datei hatte keine gml:id
    identifier: Optional[str] = None     # gml:identifier
    identifier_codespace: Optional[str] = None
    names: List[str] = field(default_factory=list)   # gml:name (0..n)
    description: Optional[str] = None
    attributes: Dict[str, Any] = field(default_factory=dict)   # thematische Attribute
    uoms: Dict[str, str] = field(default_factory=dict)         # Einheit je thematischem Attribut
    generic_attributes: Dict[str, GenericAttribute] = field(default_factory=dict)
    external_references: List[ExternalReference] = field(default_factory=list)

    def gen(self, name: str, default: Any = None) -> Any:
        """Wert eines generischen Attributs oder ``default``."""
        ga = self.generic_attributes.get(name)
        return default if ga is None else ga.value


@dataclass
class Surface(CityObject):
    """Thematische Fläche in einer LoD."""

    feature: str = ""                    # ID des Features, an dem die Fläche hängt
    parent_surface: Optional[str] = None  # Füllfläche: ID der umgebenden Fläche
    lod: Optional[int] = None
    polygons: List[Polygon] = field(default_factory=list)
    unresolved: List[str] = field(default_factory=list)   # XLinks außerhalb des Objekts

    @property
    def exterior(self) -> Ring:
        """Außenring des ersten Polygons (Bequemlichkeit für 1-Polygon-Flächen)."""
        return self.polygons[0].exterior if self.polygons else []

    @property
    def interiors(self) -> List[Ring]:
        return self.polygons[0].interiors if self.polygons else []


@dataclass
class Geometry:
    """LoD-Geometrie direkt am Feature, z. B. ``lod2Solid``."""

    name: str = ""                       # Name der Eigenschaft, z. B. lod2Solid
    lod: Optional[int] = None
    type: str = ""                       # GML-Typ: Solid, MultiSurface, CompositeSurface …
    id: Optional[str] = None             # gml:id des GML-Elements
    polygons: List[Polygon] = field(default_factory=list)  # nur Polygone, die keiner Fläche gehören
    refs: List[str] = field(default_factory=list)          # Polygon-IDs, die woanders liegen


@dataclass
class Feature(CityObject):
    parent: Optional[str] = None
    children: List[str] = field(default_factory=list)
    relations: Dict[str, List[str]] = field(default_factory=dict)  # XLink-Eigenschaften
    addresses: List[Address] = field(default_factory=list)
    surfaces: List[Surface] = field(default_factory=list)
    geometries: List[Geometry] = field(default_factory=list)
    lod: Optional[int] = None            # höchste LoD der eigenen Geometrie/Flächen

    def iter_polygons(self) -> Iterator[Tuple[Optional[str], Polygon]]:
        """(Flächentyp oder None, Polygon) – jedes eigene Polygon genau einmal."""
        for s in self.surfaces:
            for p in s.polygons:
                yield s.type, p
        for g in self.geometries:
            for p in g.polygons:
                yield None, p


@dataclass
class Transaction:
    type: Optional[str] = None           # insert, delete, replace
    old_feature: Optional[str] = None
    new_feature: Optional[str] = None


@dataclass
class Version:
    id: str = ""
    tags: List[str] = field(default_factory=list)
    members: List[str] = field(default_factory=list)       # Feature-IDs
    names: List[str] = field(default_factory=list)
    description: Optional[str] = None
    attributes: Dict[str, Any] = field(default_factory=dict)

    @property
    def tag(self) -> Optional[str]:
        return self.tags[0] if self.tags else None


@dataclass
class VersionTransition:
    id: str = ""
    from_version: Optional[str] = None
    to_version: Optional[str] = None
    type: Optional[str] = None           # planned, realized, historicalSuccession, fork, merge
    reason: Optional[str] = None
    clone_predecessor: Optional[bool] = None
    transactions: List[Transaction] = field(default_factory=list)


@dataclass
class CityModel:
    version: Optional[str] = None        # "1.0", "2.0", "3.0"
    srs_name: Optional[str] = None
    srs_dimension: Optional[int] = None
    envelope: Optional[Tuple[Point, Point]] = None   # (lowerCorner, upperCorner) laut Datei
    names: List[str] = field(default_factory=list)
    description: Optional[str] = None
    namespaces: Dict[str, str] = field(default_factory=dict)   # Präfix → URI (Wurzel)
    features: List[Feature] = field(default_factory=list)
    versions: List[Version] = field(default_factory=list)
    transitions: List[VersionTransition] = field(default_factory=list)
    skipped: Dict[str, int] = field(default_factory=dict)      # nicht ausgewertete Elemente
    unresolved_refs: int = 0             # XLinks auf Polygone, die im selben Objekt fehlen

    def feature_index(self) -> Dict[str, Feature]:
        return {f.id: f for f in self.features}

    def top_level(self) -> List[Feature]:
        return [f for f in self.features if f.parent is None]

    def iter_surfaces(self) -> Iterator[Surface]:
        for f in self.features:
            for s in f.surfaces:
                yield s


def polygon_index(features) -> Dict[str, Polygon]:
    """gml:id → Polygon über Flächen und Geometrien, um ``Geometry.refs`` aufzulösen."""
    idx: Dict[str, Polygon] = {}
    for f in features:
        for _, p in f.iter_polygons():
            if p.id and p.id not in idx:
                idx[p.id] = p
    return idx

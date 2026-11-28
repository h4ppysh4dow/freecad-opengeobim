"""AP03.1 CityGML 1.0/2.0/3.0 lesen (Streaming, nur Standardbibliothek).

    from src.citygml.reader import read, stream
    model = read("kachel.gml")                    # alles im Speicher
    model = CityModel()
    for group in stream("kachel.gml", model):     # je Stadtobjekt, speicherschonend
        root = group[0]                           # oberstes Feature, danach alle enthaltenen

Vorgehen
--------
``xml.etree.ElementTree.iterparse`` liest die Datei einmal. Jedes Kind der
Wurzel (``cityObjectMember``, ``versionMember`` …) wird nach seinem Ende
ausgewertet und sofort aus dem Baum entfernt; im Speicher liegt also nur ein
Gebäude zur Zeit. XLinks auf Polygone werden innerhalb dieses Stadtobjekts
aufgelöst (Regel siehe ``model``); Verweise zwischen Objekten (BuildingUnit →
BuildingRoom, Version → Building) bleiben IDs.

Die Elemente werden über (Modul, lokaler Name) erkannt, z. B. ("bldg",
"Building") oder ("con", "WallSurface"); die Versionsnummer im Namensraum
spielt dafür keine Rolle. Unbekannte einfache Eigenschaften landen als Text in
``attributes``, unbekannte komplexe als verschachteltes dict.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any, Dict, Iterator, List, Optional, Tuple

from .model import (
    OPENING_SURFACE,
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
)

XLINK = "http://www.w3.org/1999/xlink"
XLINK_HREF = "{%s}href" % XLINK
GML_NS = ("http://www.opengis.net/gml", "http://www.opengis.net/gml/3.2")
GML_ID = tuple("{%s}id" % ns for ns in GML_NS)
CITYGML = "http://www.opengis.net/citygml/"
VERSIONS = ("1.0", "2.0", "3.0")
GENERATED_ID_MARK = "#auto"

# Namensraum-Pfad nach ".../citygml/" → übliches Präfix
MODULE_PREFIX = {
    "building": "bldg", "construction": "con", "generics": "gen", "versioning": "vers",
    "appearance": "app", "bridge": "brid", "tunnel": "tun", "cityfurniture": "frn",
    "vegetation": "veg", "waterbody": "wtr", "landuse": "luse", "transportation": "tran",
    "relief": "dem", "cityobjectgroup": "grp", "dynamizer": "dyn", "pointcloud": "pcl",
    "texturedsurface": "tex", "profiles": "base",
}

LOD_RE = re.compile(r"^lod([0-4])([A-Z]\w*)$")
BOUNDARY_PROPS = ("boundedBy", "boundary")          # 1.0/2.0 bldg:boundedBy, 3.0 core:boundary
FILLING_SURFACE_PROPS = ("opening", "fillingSurface")  # 1.0/2.0 bldg:opening, 3.0 con:fillingSurface
SKIP_PROPS = ("appearance", "dynamizer", "pointCloud", "generalizesTo")
POLYGON_TYPES = ("Polygon", "PolygonPatch", "Triangle", "Rectangle")
CURVE_TYPES = ("LineString", "MultiCurve", "CompositeCurve", "Curve", "OrientableCurve",
               "Point", "MultiPoint", "MultiGeometry")

# Bekannte Feature-Typen; andere Kinder zählen als Feature, wenn sie eine gml:id tragen.
FEATURE_TYPES = frozenset((
    "Building", "BuildingPart", "Storey", "BuildingRoom", "BuildingUnit",
    "BuildingConstructiveElement", "BuildingInstallation", "BuildingFurniture",
    "Room", "IntBuildingInstallation", "Window", "Door", "OtherConstruction",
    "GenericCityObject", "GenericOccupiedSpace", "GenericUnoccupiedSpace", "GenericLogicalSpace",
    "CityObjectGroup", "Bridge", "BridgePart", "Tunnel", "TunnelPart",
))

INT_ATTRS = frozenset(("storeysAboveGround", "storeysBelowGround", "yearOfConstruction",
                       "yearOfDemolition"))
FLOAT_ATTRS = frozenset(("measuredHeight", "sortKey", "value"))
BOOL_ATTRS = frozenset(("isStructuralElement", "clonePredecessor"))

GEN_V2 = {"stringAttribute": "string", "intAttribute": "int", "doubleAttribute": "double",
          "dateAttribute": "date", "uriAttribute": "uri", "measureAttribute": "measure",
          "genericAttributeSet": "set"}
GEN_V3 = {"StringAttribute": "string", "IntAttribute": "int", "DoubleAttribute": "double",
          "DateAttribute": "date", "UriAttribute": "uri", "MeasureAttribute": "measure",
          "CodeAttribute": "code", "GenericAttributeSet": "set"}


# --------------------------------------------------------------------------- Namen


def _module(uri: str) -> str:
    if uri.startswith(CITYGML):
        head = uri[len(CITYGML):].split("/", 1)[0]
        if head in VERSIONS:
            return "core"
        return MODULE_PREFIX.get(head, head)
    if uri in GML_NS:
        return "gml"
    if uri == XLINK:
        return "xlink"
    if uri.startswith("urn:oasis:names:tc:ciq:"):
        return "xal"
    return "other"


class _Names(dict):
    """Cache: Element-Tag → (Modul, lokaler Name)."""

    def __missing__(self, tag: str) -> Tuple[str, str]:
        if tag[:1] == "{":
            uri, local = tag[1:].split("}", 1)
        else:
            uri, local = "", tag
        value = (_module(uri), local)
        self[tag] = value
        return value


NAMES = _Names()


def citygml_version_of(uri: str) -> Optional[str]:
    """'1.0'/'2.0'/'3.0' für einen CityGML-Namensraum, sonst None."""
    if not uri.startswith(CITYGML):
        return None
    last = uri.rstrip("/").rsplit("/", 1)[-1]
    return last if last in VERSIONS else None


def _detect(root_tag: str, uris) -> Optional[str]:
    """Version aus dem Namensraum der Wurzel, sonst aus den deklarierten Modulen."""
    if root_tag[:1] == "{":
        v = citygml_version_of(root_tag[1:].split("}", 1)[0])
        if v:
            return v
    found = sorted({v for v in (citygml_version_of(u) for u in uris) if v})
    return found[-1] if found else None


def detect_version(source) -> Optional[str]:
    """Liest nur den Kopf der Datei bis zum Wurzelelement."""
    uris: List[str] = []
    for event, item in ET.iterparse(source, events=("start-ns", "start")):
        if event == "start-ns":
            uris.append(item[1])
        else:
            return _detect(item.tag, uris)
    return None


# --------------------------------------------------------------------------- kleine Helfer


def _gml_id(el) -> Optional[str]:
    for key in GML_ID:
        v = el.get(key)
        if v:
            return v
    return None


def _ref(href: str) -> str:
    return href[1:] if href.startswith("#") else href


def _text(el) -> str:
    t = el.text
    return t.strip() if t else ""


def _typed(name: str, text: str) -> Any:
    try:
        if name in INT_ATTRS:
            return int(text)
        if name in FLOAT_ATTRS:
            return float(text)
    except ValueError:
        return text
    if name in BOOL_ATTRS:
        low = text.lower()
        if low in ("true", "1"):
            return True
        if low in ("false", "0"):
            return False
    return text


def _put(d: Dict[str, Any], key: str, value: Any) -> None:
    """Wiederholte Eigenschaften (z. B. mehrere bldg:function) werden zur Liste."""
    if key in d:
        old = d[key]
        if isinstance(old, list):
            old.append(value)
        else:
            d[key] = [old, value]
    else:
        d[key] = value


def _data(el) -> Any:
    """Unbekanntes Element verlustarm als Text bzw. verschachteltes dict.

    Blattwerte mit ``uom`` werden zu float; die Einheit steht unter ``<name>_uom``.
    """
    if len(el) == 0:
        href = el.get(XLINK_HREF)
        if href is not None:
            return {"href": _ref(href)}
        return _text(el)
    out: Dict[str, Any] = {}
    for c in el:
        key = NAMES[c.tag][1]
        uom = c.get("uom") if len(c) == 0 else None
        if uom is not None:
            t = _text(c)
            try:
                _put(out, key, float(t))
            except ValueError:
                _put(out, key, t)
            out[key + "_uom"] = uom
        else:
            _put(out, key, _data(c))
    return out


def _points(text: Optional[str], dim: int) -> List[Tuple[float, float, float]]:
    if not text:
        return []
    it = map(float, text.split())
    if dim == 3:
        return list(zip(it, it, it))
    vals = list(it)
    if dim == 2:
        return [(vals[i], vals[i + 1], 0.0) for i in range(0, len(vals) - 1, 2)]
    out = []
    for i in range(0, len(vals) - dim + 1, dim):
        chunk = vals[i:i + dim] + [0.0, 0.0]
        out.append((chunk[0], chunk[1], chunk[2]))
    return out


def _coordinates(el) -> List[Tuple[float, float, float]]:
    """gml:coordinates (GML 3.1.1, veraltet): Tupeltrenner ts, Koordinatentrenner cs."""
    cs, ts, dec = el.get("cs", ","), el.get("ts", " "), el.get("decimal", ".")
    out = []
    for tup in _text(el).split(ts if ts.strip() else None):
        if not tup:
            continue
        vals = [float(v.replace(dec, ".")) for v in tup.split(cs)] + [0.0]
        out.append((vals[0], vals[1], vals[2]))
    return out


class _Member:
    """Sammelstelle für ein oberstes Stadtobjekt (für die XLink-Auflösung)."""

    __slots__ = ("out", "polys", "aggregates", "surface_items", "geom_items")

    def __init__(self) -> None:
        self.out: List[Feature] = []
        self.polys: Dict[str, Polygon] = {}
        self.aggregates: Dict[str, list] = {}
        self.surface_items: List[Tuple[Surface, list]] = []
        self.geom_items: List[Tuple[Geometry, list]] = []


# --------------------------------------------------------------------------- Parser


class _Parser:
    def __init__(self, model: CityModel) -> None:
        self.model = model
        self.dim = 3
        self.auto = 0
        self.top: Optional[str] = None      # id of the city object being read (None: outside)
        self.local = 0

    # ---- Bookkeeping
    def skip(self, what: str) -> None:
        s = self.model.skipped
        s[what] = s.get(what, 0) + 1

    def set_id(self, obj, gid: Optional[str]) -> None:
        # Generated ids of contained objects are numbered within their city object
        # ("<top id>#auto<n>"), so they do not depend on what else is in the file and a
        # city object read on its own gets the same ids as when the whole file is read.
        # "#" cannot occur in a gml:id (an XML NCName), so a generated id never equals
        # an id from the file.
        if gid:
            obj.id = gid
        elif self.top is not None:
            self.local += 1
            obj.id = "%s%s%d" % (self.top, GENERATED_ID_MARK, self.local)
            obj.id_generated = True
        else:
            self.auto += 1
            obj.id = "%s%d" % (GENERATED_ID_MARK, self.auto)
            obj.id_generated = True

    # ---- Kopf
    def envelope(self, prop) -> None:
        for env in prop:
            if NAMES[env.tag][1] != "Envelope":
                continue
            m = self.model
            m.srs_name = env.get("srsName") or m.srs_name
            d = env.get("srsDimension")
            if d:
                m.srs_dimension = int(d)
                self.dim = m.srs_dimension
            corners = []
            for c in env:
                loc = NAMES[c.tag][1]
                if loc in ("lowerCorner", "upperCorner", "pos"):
                    corners.extend(_points(c.text, len(_text(c).split())))
                elif loc == "coordinates":
                    corners.extend(_coordinates(c))
            if len(corners) >= 2:
                m.envelope = (corners[0], corners[1])

    def header_child(self, el) -> List[List[Feature]]:
        """Kind der Wurzel: Kopf-Eigenschaft oder Member mit Objekten."""
        mod, loc = NAMES[el.tag]
        if mod == "gml":
            if loc == "name":
                self.model.names.append(_text(el))
                return []
            if loc == "description":
                self.model.description = _text(el)
                return []
            if loc == "boundedBy":
                self.envelope(el)
                return []
            if loc not in ("featureMember", "featureMembers"):
                self.skip("gml:" + loc)
                return []
        if loc == "engineeringCRS":
            self.skip("core:engineeringCRS")
            return []
        groups: List[List[Feature]] = []
        if len(el) == 0:
            self.skip(("xlink " if el.get(XLINK_HREF) else "leer ") + loc)
            return groups
        for obj in el:
            groups.extend(self.top_object(obj))
        return groups

    def top_object(self, obj) -> List[List[Feature]]:
        mod, loc = NAMES[obj.tag]
        if mod == "vers" and loc == "Version":
            return self.version(obj)
        if mod == "vers" and loc == "VersionTransition":
            self.transition(obj)
            return []
        if mod == "app":
            self.skip("app:" + loc)
            return []
        return [self.member(obj)]

    # ---- Stadtobjekt mit allem, was darin steckt
    def member(self, el) -> List[Feature]:
        m = _Member()
        self.top, self.local = None, 0
        try:
            self.feature(el, None, m)
        finally:
            self.top = None
        self.resolve(m)
        for f in m.out:
            lods = [g.lod for g in f.geometries if g.lod is not None]
            lods.extend(s.lod for s in f.surfaces if s.lod is not None)
            f.lod = max(lods) if lods else None
        return m.out

    def common(self, obj, prop, pmod: str, pl: str) -> bool:
        """Eigenschaften, die Features und Flächen gemeinsam haben."""
        if pmod == "gml":
            if pl == "name":
                obj.names.append(_text(prop))
            elif pl == "identifier":
                obj.identifier = _text(prop)
                obj.identifier_codespace = prop.get("codeSpace")
            elif pl == "description":
                obj.description = _text(prop)
            elif pl != "boundedBy":
                self.skip("gml:" + pl)
            return True
        if pl == "genericAttribute":                       # 3.0
            for c in prop:
                self.generic_v3(c, obj.generic_attributes)
            return True
        if pmod == "gen" and pl in GEN_V2:                 # 1.0/2.0
            self.generic_v2(prop, obj.generic_attributes)
            return True
        if pl == "externalReference":
            obj.external_references.append(self.external_reference(prop))
            return True
        return False

    def attribute(self, obj, pl: str, prop) -> None:
        """Einfache Eigenschaft typisiert, komplexe als dict."""
        if len(prop) == 0:
            uom = prop.get("uom")
            if uom is not None and hasattr(obj, "uoms"):
                obj.uoms[pl] = uom
            _put(obj.attributes, pl, _typed(pl, _text(prop)))
            return
        inner = prop[0] if len(prop) == 1 and NAMES[prop[0].tag][1][:1].isupper() else prop
        _put(obj.attributes, pl, _data(inner))

    def feature(self, el, parent: Optional[str], m: _Member) -> Feature:
        mod, typ = NAMES[el.tag]
        f = Feature(type=typ, module=mod, parent=parent)
        self.set_id(f, _gml_id(el))
        if self.top is None:
            self.top = f.id                  # everything below belongs to this city object
        m.out.append(f)
        for prop in el:
            pmod, pl = NAMES[prop.tag]
            if self.common(f, prop, pmod, pl):
                continue
            n_children = len(prop)
            href = prop.get(XLINK_HREF)
            if pl in BOUNDARY_PROPS:
                for s in prop:
                    self.surface(s, f, None, m, False)
                if n_children == 0 and href is not None:
                    f.relations.setdefault(pl, []).append(_ref(href))
                continue
            lm = LOD_RE.match(pl)
            if lm:
                self.geometry(prop, pl, int(lm.group(1)), f, m)
                continue
            if pl == "address":
                if n_children:
                    for a in prop:
                        f.addresses.append(self.address(a))
                elif href is not None:
                    f.relations.setdefault(pl, []).append(_ref(href))
                continue
            if pl in SKIP_PROPS:
                self.skip(pl)
                continue
            if n_children == 0 and href is not None:
                f.relations.setdefault(pl, []).append(_ref(href))
                continue
            if n_children and self.is_feature(prop[0]):
                for c in prop:
                    f.children.append(self.feature(c, f.id, m).id)
                continue
            self.attribute(f, pl, prop)
        return f

    @staticmethod
    def is_feature(el) -> bool:
        mod, loc = NAMES[el.tag]
        if mod in ("gml", "app", "xal", "xlink"):
            return False
        return loc in FEATURE_TYPES or _gml_id(el) is not None

    def surface(self, el, f: Feature, parent_sid: Optional[str], m: _Member,
                opening: bool) -> None:
        mod, typ = NAMES[el.tag]
        if opening:
            typ = OPENING_SURFACE.get(typ, typ)
        s = Surface(type=typ, module=mod, feature=f.id, parent_surface=parent_sid)
        self.set_id(s, _gml_id(el))
        f.surfaces.append(s)
        by_lod: Dict[int, list] = {}
        for prop in el:
            pmod, pl = NAMES[prop.tag]
            if self.common(s, prop, pmod, pl):
                continue
            lm = LOD_RE.match(pl)
            if lm:
                if lm.group(2) == "ImplicitRepresentation":
                    self.skip("ImplicitGeometry")
                    continue
                items = by_lod.setdefault(int(lm.group(1)), [])
                href = prop.get(XLINK_HREF)
                if len(prop) == 0 and href is not None:
                    items.append(_ref(href))
                for g in prop:
                    self.collect(g, self.dim, items, m, False)
                continue
            if pl in FILLING_SURFACE_PROPS:
                for c in prop:
                    self.surface(c, f, s.id, m, pl == "opening")
                if len(prop) == 0:
                    self.skip("xlink " + pl)
                continue
            if pl in SKIP_PROPS:
                self.skip(pl)
                continue
            self.attribute(s, pl, prop)
        first = True
        for lod, items in by_lod.items():
            if first:
                s.lod = lod
                m.surface_items.append((s, items))
                first = False
            else:   # dieselbe Fläche in weiterer LoD: eigene Surface mit gleicher ID
                extra = Surface(id=s.id, type=s.type, module=s.module, id_generated=s.id_generated,
                                identifier=s.identifier, identifier_codespace=s.identifier_codespace,
                                names=s.names, description=s.description, attributes=s.attributes,
                                uoms=s.uoms, generic_attributes=s.generic_attributes,
                                external_references=s.external_references, feature=f.id,
                                parent_surface=parent_sid, lod=lod)
                f.surfaces.append(extra)
                m.surface_items.append((extra, items))

    # ---- Geometrie
    def geometry(self, prop, name: str, lod: int, f: Feature, m: _Member) -> None:
        g = Geometry(name=name, lod=lod)
        items: list = []
        href = prop.get(XLINK_HREF)
        if len(prop) == 0:
            g.type = "xlink" if href is not None else ""
            if href is not None:
                items.append(_ref(href))
        else:
            child = prop[0]
            g.type = NAMES[child.tag][1]
            g.id = _gml_id(child)
            if g.type == "ImplicitGeometry":
                self.skip("ImplicitGeometry")
            else:
                self.collect(child, self.dim, items, m, False)
        f.geometries.append(g)
        m.geom_items.append((g, items))

    def collect(self, el, dim: int, items: list, m: _Member, rev: bool) -> None:
        """Polygone (Objekte) und XLinks (IDs) eines GML-Teilbaums in Dokumentreihenfolge."""
        loc = NAMES[el.tag][1]
        d = el.get("srsDimension")
        if d:
            dim = int(d)
        if loc in POLYGON_TYPES:
            p = self.polygon(el, dim, rev)
            items.append(p)
            if p.id and p.id not in m.polys:
                m.polys[p.id] = p
            return
        if loc in CURVE_TYPES:
            self.skip("gml:" + loc)
            return
        if loc == "OrientableSurface" and el.get("orientation") == "-":
            rev = not rev
        gid = _gml_id(el)
        start = len(items)
        for c in el:
            if len(c) == 0:
                href = c.get(XLINK_HREF)
                if href is not None:
                    items.append(_ref(href))
                continue
            self.collect(c, dim, items, m, rev)
        if gid:
            m.aggregates[gid] = items[start:]

    def polygon(self, el, dim: int, rev: bool) -> Polygon:
        p = Polygon(id=_gml_id(el))
        for c in el:
            loc = NAMES[c.tag][1]
            if loc in ("exterior", "outerBoundaryIs"):
                p.exterior = self.ring(c, dim)
            elif loc in ("interior", "innerBoundaryIs"):
                p.interiors.append(self.ring(c, dim))
        if rev:
            p.exterior.reverse()
            for r in p.interiors:
                r.reverse()
        return p

    def ring(self, boundary, dim: int) -> List[Tuple[float, float, float]]:
        for r in boundary:
            if NAMES[r.tag][1] != "LinearRing":
                self.skip("gml:" + NAMES[r.tag][1])
                return []
            d = r.get("srsDimension")
            if d:
                dim = int(d)
            pts: List[Tuple[float, float, float]] = []
            for c in r:
                loc = NAMES[c.tag][1]
                if loc == "posList":
                    pts.extend(_points(c.text, int(c.get("srsDimension") or dim)))
                elif loc == "pos":
                    pts.extend(_points(c.text, len(_text(c).split())))
                elif loc == "coordinates":
                    pts.extend(_coordinates(c))
                elif loc in ("pointProperty", "pointRep"):
                    for pos in c.iter():
                        if NAMES[pos.tag][1] == "pos":
                            pts.extend(_points(pos.text, len(_text(pos).split())))
            if len(pts) > 1 and pts[0] == pts[-1]:
                pts.pop()
            return pts
        return []

    # ---- XLinks innerhalb eines Stadtobjekts
    def expand(self, ref: str, m: _Member, seen) -> Optional[List[Polygon]]:
        p = m.polys.get(ref)
        if p is not None:
            return [p]
        agg = m.aggregates.get(ref)
        if agg is None or ref in seen:
            return None
        seen.add(ref)
        out: List[Polygon] = []
        for it in agg:
            if isinstance(it, Polygon):
                out.append(it)
            else:
                sub = self.expand(it, m, seen)
                if sub:
                    out.extend(sub)
        return out

    def resolve(self, m: _Member) -> None:
        claimed = set()
        for s, items in m.surface_items:
            for it in items:
                if isinstance(it, Polygon):
                    s.polygons.append(it)
                    claimed.add(id(it))
                    continue
                targets = self.expand(it, m, set())
                if targets is None:
                    s.unresolved.append(it)
                    self.model.unresolved_refs += 1
                    continue
                for p in targets:
                    s.polygons.append(p)
                    claimed.add(id(p))
        for g, items in m.geom_items:
            for it in items:
                if isinstance(it, Polygon):
                    if id(it) in claimed:
                        g.refs.append(it.id)
                    else:
                        g.polygons.append(it)
                    continue
                if it in m.polys:
                    g.refs.append(it)
                    continue
                targets = self.expand(it, m, set())
                if targets is None:
                    g.refs.append(it)
                    self.model.unresolved_refs += 1
                    continue
                for p in targets:   # Verweis auf ein ganzes MultiSurface/Solid → Polygon-IDs
                    if p.id:
                        g.refs.append(p.id)
                    elif id(p) not in claimed:
                        g.polygons.append(p)

    # ---- Attribute
    def generic_v2(self, el, target: Dict[str, GenericAttribute]) -> None:
        loc = NAMES[el.tag][1]
        kind = GEN_V2.get(loc)
        name = el.get("name")
        if kind is None or name is None:
            self.skip("gen:" + loc)
            return
        if kind == "set":
            sub: Dict[str, GenericAttribute] = {}
            for c in el:
                self.generic_v2(c, sub)
            self.put_generic(target, name, GenericAttribute(sub, "set"))
            return
        value_el = None
        for c in el:
            if NAMES[c.tag][1] == "value":
                value_el = c
                break
        text = _text(value_el) if value_el is not None else ""
        uom = value_el.get("uom") if value_el is not None else None
        self.put_generic(target, name, GenericAttribute(_generic_value(kind, text), kind, uom))

    def generic_v3(self, el, target: Dict[str, GenericAttribute]) -> None:
        loc = NAMES[el.tag][1]
        kind = GEN_V3.get(loc)
        if kind is None:
            self.skip("gen:" + loc)
            return
        name = None
        value_el = None
        sub: Dict[str, GenericAttribute] = {}
        for c in el:
            cl = NAMES[c.tag][1]
            if cl == "name":
                name = _text(c)
            elif cl == "value":
                value_el = c
            elif cl == "genericAttribute":
                for cc in c:
                    self.generic_v3(cc, sub)
        if name is None:
            self.skip("gen:" + loc + " ohne Namen")
            return
        if kind == "set":
            self.put_generic(target, name, GenericAttribute(sub, "set"))
            return
        text = _text(value_el) if value_el is not None else ""
        uom = value_el.get("uom") if value_el is not None else None
        self.put_generic(target, name, GenericAttribute(_generic_value(kind, text), kind, uom))

    def put_generic(self, target, name: str, ga: GenericAttribute) -> None:
        if name in target:
            self.skip("gen:doppelter Name")
        target[name] = ga

    @staticmethod
    def external_reference(prop) -> ExternalReference:
        r = ExternalReference()
        node = prop
        if len(prop) == 1 and NAMES[prop[0].tag][1] == "ExternalReference":   # 3.0
            node = prop[0]
        for c in node:
            loc = NAMES[c.tag][1]
            if loc == "informationSystem":
                r.information_system = _text(c)
            elif loc == "targetResource":
                r.target = _text(c)
            elif loc == "relationType":
                r.relation_type = _text(c)
            elif loc == "externalObject":                # 1.0/2.0: name oder uri
                for cc in c:
                    r.target = _text(cc)
        return r

    def address(self, el) -> Address:
        a = Address(id=_gml_id(el))
        for c in el:
            loc = NAMES[c.tag][1]
            if loc == "xalAddress":
                for x in c:
                    self._xal(x, [], a)
            elif loc == "multiPoint":
                self.skip("Address/multiPoint")
        return a

    def _xal(self, el, path: List[str], a: Address) -> None:
        loc = NAMES[el.tag][1]
        path = path + [loc]
        if len(el) == 0:
            text = _text(el)
            if not text:
                return
            key = "/".join(path)
            k, i = key, 1
            while k in a.fields:
                i += 1
                k = "%s[%d]" % (key, i)
            a.fields[k] = text
            parent = path[-2] if len(path) > 1 else ""
            if loc == "CountryName" or (loc == "NameElement" and parent == "Country"):
                a.country = a.country or text
            elif loc == "LocalityName" or (loc == "NameElement" and parent == "Locality"):
                a.locality = a.locality or text
            elif loc == "ThoroughfareName" or (loc == "NameElement" and parent == "Thoroughfare"):
                a.street = a.street or text
            elif loc == "ThoroughfareNumber" or (loc == "Number" and parent == "Thoroughfare"):
                a.house_number = a.house_number or text
            elif loc == "PostalCodeNumber" or (loc == "Identifier" and parent == "PostCode"):
                a.postal_code = a.postal_code or text
            return
        for c in el:
            self._xal(c, path, a)

    # ---- Versioning (3.0)
    def version(self, el) -> List[List[Feature]]:
        v = Version()
        self.set_id(v, _gml_id(el))
        groups: List[List[Feature]] = []
        for prop in el:
            pmod, pl = NAMES[prop.tag]
            if pmod == "gml":
                if pl == "name":
                    v.names.append(_text(prop))
                elif pl == "description":
                    v.description = _text(prop)
                continue
            if pl == "tag":
                v.tags.append(_text(prop))
            elif pl == "versionMember":
                href = prop.get(XLINK_HREF)
                if href is not None:
                    v.members.append(_ref(href))
                for c in prop:                              # eingebettetes Feature
                    group = self.member(c)
                    v.members.append(group[0].id)
                    groups.append(group)
            else:
                self.attribute(v, pl, prop)
        self.model.versions.append(v)
        return groups

    def transition(self, el) -> None:
        t = VersionTransition()
        self.set_id(t, _gml_id(el))
        for prop in el:
            loc = NAMES[prop.tag][1]
            href = prop.get(XLINK_HREF)
            if loc == "from":
                t.from_version = _ref(href) if href else None
            elif loc == "to":
                t.to_version = _ref(href) if href else None
            elif loc == "type":
                t.type = _text(prop)
            elif loc == "reason":
                t.reason = _text(prop)
            elif loc == "clonePredecessor":
                t.clone_predecessor = _typed("clonePredecessor", _text(prop))
            elif loc == "transaction":
                for tr in prop:
                    t.transactions.append(self._transaction(tr))
        self.model.transitions.append(t)

    @staticmethod
    def _transaction(el) -> Transaction:
        tr = Transaction()
        for c in el:
            loc = NAMES[c.tag][1]
            href = c.get(XLINK_HREF)
            if loc == "type":
                tr.type = _text(c)
            elif loc == "oldFeature":
                tr.old_feature = _ref(href) if href else _gml_id(c[0]) if len(c) else None
            elif loc == "newFeature":
                tr.new_feature = _ref(href) if href else _gml_id(c[0]) if len(c) else None
        return tr


def _generic_value(kind: str, text: str) -> Any:
    try:
        if kind == "int":
            return int(text)
        if kind in ("double", "measure"):
            return float(text)
    except ValueError:
        pass
    return text


# --------------------------------------------------------------------------- öffentliche API


def stream(source, model: Optional[CityModel] = None) -> Iterator[List[Feature]]:
    """Liest ``source`` (Pfad oder Dateiobjekt) in einem Durchgang.

    Liefert je oberstem Stadtobjekt eine Liste ``[Wurzel, *enthaltene Features]``
    (Eltern vor Kindern). Kopf, Versionen und Übergänge werden in ``model``
    eingetragen, sobald sie gelesen sind (Versionen stehen meist am Dateiende);
    ``model.features`` bleibt unberührt.
    """
    if model is None:
        model = CityModel()
    parser = _Parser(model)
    uris: List[str] = []
    root = None
    root_is_feature = False
    depth = 0
    for event, el in ET.iterparse(source, events=("start-ns", "start", "end")):
        if event == "start":
            depth += 1
            if root is None:
                root = el
                model.version = _detect(el.tag, uris)
                root_is_feature = NAMES[el.tag][1] not in ("CityModel", "FeatureCollection")
            continue
        if event == "end":
            if depth == 2 and not root_is_feature:
                groups = parser.header_child(el)
                root.remove(el)
                for g in groups:
                    yield g
            elif depth == 1 and root_is_feature:
                yield parser.member(el)
            depth -= 1
            continue
        prefix, uri = el                                     # start-ns
        uris.append(uri)
        if root is None:
            model.namespaces[prefix] = uri


def read(source) -> CityModel:
    """Ganze Datei in ein ``CityModel`` lesen."""
    model = CityModel()
    for group in stream(source, model):
        model.features.extend(group)
    return model

"""AP03.1 Semantischer Inspektor für CityGML 1.0/2.0/3.0.

    python -m freecad.opengeobim.citygml.inspect <datei.gml> [--json]

Liest die Datei im Streaming (ein Stadtobjekt zur Zeit) und fasst zusammen:
Version, CRS, Anzahl je Objekt- und Flächentyp, Hierarchie (z. B.
Building > Storey > BuildingRoom), Attributnamen mit Füllgrad, Versionen und
Übergänge, Hüllquader. Dazu zwei Prüfungen: Ebenheit der Polygone und – wenn
die Flächen ein Attribut ``Flaeche`` tragen (AdV-Profil) – Polygonfläche gegen
``Flaeche``.

Die Ausgabe auf stdout ist deterministisch; die Laufzeit steht auf stderr.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter
from typing import Any, Dict, List, Optional

from .geometry import Bounds, planarity_deviation, polygon_area
from .model import CityModel
from .reader import stream

AREA_ATTRIBUTE = "Flaeche"     # AdV-Profil: Fläche je thematischer Fläche in m²
ROUNDING = 0.0005              # Flaeche ist auf 3 Nachkommastellen gerundet


def _percentile(sorted_vals: List[float], q: float) -> Optional[float]:
    if not sorted_vals:
        return None
    k = min(len(sorted_vals) - 1, max(0, int(round(q * (len(sorted_vals) - 1)))))
    return sorted_vals[k]


def _sorted(counter) -> Dict[str, Any]:
    return {k: counter[k] for k in sorted(counter)}


class _AttrStats:
    __slots__ = ("n", "thematic", "generic")

    def __init__(self) -> None:
        self.n = 0
        self.thematic: Counter = Counter()
        self.generic: Counter = Counter()

    def add(self, obj, extra=()) -> None:
        self.n += 1
        self.thematic.update(obj.attributes.keys())
        self.generic.update(obj.generic_attributes.keys())
        pseudo = list(extra)
        if obj.names:
            pseudo.append("gml:name")
        if obj.identifier:
            pseudo.append("gml:identifier")
        if obj.external_references:
            pseudo.append("externalReference")
        self.thematic.update(pseudo)

    def result(self) -> Dict[str, Any]:
        def rates(c: Counter) -> Dict[str, Any]:
            return {k: {"count": c[k], "fill": round(c[k] / self.n, 4)} for k in sorted(c)}
        return {"count": self.n, "thematic": rates(self.thematic), "generic": rates(self.generic)}


class Summary:
    """Sammelt die Kennzahlen gruppenweise (siehe ``reader.stream``)."""

    def __init__(self, geometry_checks: bool = True) -> None:
        self.geometry_checks = geometry_checks
        self.top = Counter()
        self.features = Counter()
        self.surfaces = Counter()
        self.surface_area: Dict[str, float] = {}
        self.geometries: Dict[str, Counter] = {}
        self.feature_lod = Counter()
        self.surface_lod = Counter()
        self.hierarchy = Counter()
        self.relations = Counter()
        self.feature_attrs: Dict[str, _AttrStats] = {}
        self.surface_attrs: Dict[str, _AttrStats] = {}
        self.info_systems = Counter()
        self.polygons = 0
        self.interior_rings = 0
        self.vertices = 0
        self.addresses = 0
        self.external_refs = 0
        self.generated_ids = 0
        self.degenerate = 0
        self.bounds = Bounds()
        self.planarity: List[float] = []
        self.area_rel: List[float] = []
        self.area_rel_rounding = 0

    def add(self, group) -> None:
        types = {f.id: f.type for f in group}
        for f in group:
            self.features[f.type] += 1
            if f.parent is None:
                self.top[f.type] += 1
            else:
                self.hierarchy["%s > %s" % (types.get(f.parent, "?"), f.type)] += 1
            for prop, ids in f.relations.items():
                self.relations["%s.%s" % (f.type, prop)] += len(ids)
            if f.lod is not None:
                self.feature_lod[str(f.lod)] += 1
            self.generated_ids += f.id_generated
            self.addresses += len(f.addresses)
            self.external_refs += len(f.external_references)
            for r in f.external_references:
                self.info_systems[r.information_system or "?"] += 1
            self.feature_attrs.setdefault(f.type, _AttrStats()).add(
                f, ["address"] if f.addresses else ())
            for g in f.geometries:
                c = self.geometries.setdefault("%s (%s)" % (g.name, g.type or "-"), Counter())
                c["count"] += 1
                c["own_polygons"] += len(g.polygons)
                c["refs"] += len(g.refs)
                for p in g.polygons:
                    self._polygon(p)
            for s in f.surfaces:
                self.surfaces[s.type] += 1
                self.generated_ids += s.id_generated
                if s.lod is not None:
                    self.surface_lod[str(s.lod)] += 1
                self.surface_attrs.setdefault(s.type, _AttrStats()).add(s)
                area = 0.0
                for p in s.polygons:
                    area += self._polygon(p)
                self.surface_area[s.type] = self.surface_area.get(s.type, 0.0) + area
                ref = s.gen(AREA_ATTRIBUTE)
                if ref is not None and s.polygons:
                    try:
                        ref = float(ref)
                    except (TypeError, ValueError):
                        continue
                    if ref > 0:
                        rel = abs(area - ref) / ref
                        self.area_rel.append(rel)
                        if rel > 0.01 and abs(area - ref) <= ROUNDING:
                            self.area_rel_rounding += 1

    def _polygon(self, p) -> float:
        self.polygons += 1
        self.interior_rings += len(p.interiors)
        self.vertices += len(p.exterior) + sum(len(r) for r in p.interiors)
        self.bounds.add_ring(p.exterior)
        if len(p.exterior) < 3:
            self.degenerate += 1
            return 0.0
        area = polygon_area(p.exterior, p.interiors)
        if area == 0.0:
            self.degenerate += 1
        if self.geometry_checks:
            dev = planarity_deviation(p.exterior, p.interiors)
            if dev is not None:
                self.planarity.append(dev)
        return area

    def result(self, model: CityModel, source: str) -> Dict[str, Any]:
        env = None
        if model.envelope:
            env = {"lower": list(model.envelope[0]), "upper": list(model.envelope[1])}
        bb = self.bounds.as_tuple()
        checks: Dict[str, Any] = {
            "unresolved_xlinks": model.unresolved_refs,
            "skipped": _sorted(Counter(model.skipped)),
            "degenerate_polygons": self.degenerate,
        }
        if self.planarity:
            pl = sorted(self.planarity)
            checks["planarity_m"] = {
                "n": len(pl), "median": round(_percentile(pl, 0.5), 6),
                "p95": round(_percentile(pl, 0.95), 6), "max": round(pl[-1], 6),
                "gt_1mm": sum(1 for v in pl if v > 0.001),
                "gt_1cm": sum(1 for v in pl if v > 0.01),
            }
        if self.area_rel:
            ar = sorted(self.area_rel)
            checks["area_vs_" + AREA_ATTRIBUTE] = {
                "n": len(ar), "median_rel": round(_percentile(ar, 0.5), 8),
                "p99_rel": round(_percentile(ar, 0.99), 6), "max_rel": round(ar[-1], 4),
                "gt_1pct": sum(1 for v in ar if v > 0.01),
                "gt_1pct_rounding_only": self.area_rel_rounding,
            }
        return {
            "file": source,
            "citygml_version": model.version,
            "crs": {"srs_name": model.srs_name, "srs_dimension": model.srs_dimension},
            "names": model.names,
            "envelope": env,
            "bbox": {"lower": list(bb[0]), "upper": list(bb[1])} if bb else None,
            "namespaces": {k: model.namespaces[k] for k in sorted(model.namespaces)},
            "counts": {
                "top_level": _sorted(self.top),
                "features": _sorted(self.features),
                "surfaces": _sorted(self.surfaces),
                "surfaces_total": sum(self.surfaces.values()),
                "polygons": self.polygons,
                "interior_rings": self.interior_rings,
                "vertices": self.vertices,
                "addresses": self.addresses,
                "external_references": self.external_refs,
                "generated_ids": self.generated_ids,
            },
            "surface_area_m2": {k: round(self.surface_area[k], 3) for k in sorted(self.surface_area)},
            "geometries": {k: dict(sorted(self.geometries[k].items())) for k in sorted(self.geometries)},
            "lod": {"features": _sorted(self.feature_lod), "surfaces": _sorted(self.surface_lod)},
            "hierarchy": _sorted(self.hierarchy),
            "relations": _sorted(self.relations),
            "attributes": {k: self.feature_attrs[k].result() for k in sorted(self.feature_attrs)},
            "surface_attributes": {k: self.surface_attrs[k].result() for k in sorted(self.surface_attrs)},
            "external_reference_systems": _sorted(self.info_systems),
            "versions": [{"id": v.id, "tags": v.tags, "members": v.members} for v in model.versions],
            "transitions": [
                {"id": t.id, "from": t.from_version, "to": t.to_version, "type": t.type,
                 "reason": t.reason,
                 "transactions": [{"type": x.type, "old": x.old_feature, "new": x.new_feature}
                                  for x in t.transactions]}
                for t in model.transitions],
            "checks": checks,
        }


def summarize(source, geometry_checks: bool = True) -> Dict[str, Any]:
    """Kennzahlen einer CityGML-Datei als JSON-fähiges dict (Streaming)."""
    model = CityModel()
    acc = Summary(geometry_checks)
    for group in stream(source, model):
        acc.add(group)
    return acc.result(model, str(source))


# --------------------------------------------------------------------------- Textausgabe


def _fmt_counts(d: Dict[str, int]) -> str:
    return ", ".join("%s %d" % (k, v) for k, v in d.items()) or "–"


def _fmt_pt(p) -> str:
    return " ".join("%.3f" % v for v in p)


def _fmt_attrs(stats: Dict[str, Any], indent: str) -> List[str]:
    lines = []
    for kind, label in (("thematic", "thematisch"), ("generic", "generisch")):
        items = stats[kind]
        if items:
            body = ", ".join("%s %.1f %%" % (k, 100.0 * v["fill"]) for k, v in items.items())
            lines.append("%s%-11s %s" % (indent, label + ":", body))
    return lines


def format_text(s: Dict[str, Any]) -> str:
    c = s["counts"]
    out = [
        "Datei        %s" % s["file"],
        "CityGML      %s" % (s["citygml_version"] or "unbekannt"),
        "CRS          %s (srsDimension %s)" % (s["crs"]["srs_name"], s["crs"]["srs_dimension"]),
    ]
    if s["names"]:
        out.append("Name         %s" % "; ".join(s["names"]))
    if s["envelope"]:
        out.append("Envelope     %s  bis  %s" % (_fmt_pt(s["envelope"]["lower"]), _fmt_pt(s["envelope"]["upper"])))
    if s["bbox"]:
        out.append("BBox Polyg.  %s  bis  %s" % (_fmt_pt(s["bbox"]["lower"]), _fmt_pt(s["bbox"]["upper"])))
    out.append("Module       %s" % ", ".join(k or "(default)" for k in s["namespaces"]))
    out.append("")
    out.append("Objekte oben   %s" % _fmt_counts(c["top_level"]))
    out.append("Objekte alle   %s" % _fmt_counts(c["features"]))
    if s["hierarchy"]:
        out.append("Hierarchie     %s" % _fmt_counts(s["hierarchy"]))
    if s["relations"]:
        out.append("Verweise       %s" % _fmt_counts(s["relations"]))
    out.append("Flächen        %s (gesamt %d)" % (_fmt_counts(c["surfaces"]), c["surfaces_total"]))
    if s["surface_area_m2"]:
        out.append("Flächeninhalt  %s" % ", ".join(
            "%s %.1f m²" % (k, v) for k, v in s["surface_area_m2"].items()))
    out.append("Polygone       %d, Innenringe %d, Eckpunkte %d" % (
        c["polygons"], c["interior_rings"], c["vertices"]))
    for k, v in s["geometries"].items():
        out.append("Geometrie      %s: %d× (eigene Polygone %d, Verweise %d)" % (
            k, v.get("count", 0), v.get("own_polygons", 0), v.get("refs", 0)))
    out.append("LoD            Objekte %s; Flächen %s" % (
        _fmt_counts(s["lod"]["features"]), _fmt_counts(s["lod"]["surfaces"])))
    out.append("Adressen %d, externe Referenzen %d, erzeugte IDs %d" % (
        c["addresses"], c["external_references"], c["generated_ids"]))
    out.append("")
    for title, block in (("Attribute", s["attributes"]), ("Flächenattribute", s["surface_attributes"])):
        for typ, stats in block.items():
            out.append("%s %s (n=%d)" % (title, typ, stats["count"]))
            out.extend(_fmt_attrs(stats, "  "))
    out.append("")
    if s["versions"]:
        out.append("Versionen")
        for v in s["versions"]:
            out.append("  %s [%s]: %s" % (v["id"], ", ".join(v["tags"]), ", ".join(v["members"])))
    if s["transitions"]:
        out.append("Übergänge")
        for t in s["transitions"]:
            tx = "; ".join("%s %s → %s" % (x["type"], x["old"], x["new"]) for x in t["transactions"])
            out.append("  %s: %s → %s (%s) %s%s" % (
                t["id"], t["from"], t["to"], t["type"], t["reason"] or "", (" | " + tx) if tx else ""))
    if not s["versions"] and not s["transitions"]:
        out.append("Versionen      –")
    ch = s["checks"]
    out.append("")
    out.append("Prüfungen")
    out.append("  unaufgelöste XLinks %d, entartete Polygone %d" % (
        ch["unresolved_xlinks"], ch["degenerate_polygons"]))
    if ch["skipped"]:
        out.append("  übersprungen: %s" % _fmt_counts(ch["skipped"]))
    if "planarity_m" in ch:
        p = ch["planarity_m"]
        out.append("  Ebenheit (max. Abstand zur Ausgleichsebene): Median %.4f m, p95 %.4f m, "
                   "max %.4f m; > 1 mm: %d, > 1 cm: %d von %d" % (
                       p["median"], p["p95"], p["max"], p["gt_1mm"], p["gt_1cm"], p["n"]))
    key = "area_vs_" + AREA_ATTRIBUTE
    if key in ch:
        a = ch[key]
        out.append("  Fläche vs. %s: n=%d, Median rel. Abw. %.2e, p99 %.2e, > 1 %%: %d "
                   "(davon nur Rundung %d)" % (AREA_ATTRIBUTE, a["n"], a["median_rel"], a["p99_rel"],
                                               a["gt_1pct"], a["gt_1pct_rounding_only"]))
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m freecad.opengeobim.citygml.inspect",
                                 description="Semantische Übersicht einer CityGML-Datei (1.0/2.0/3.0).")
    ap.add_argument("file", help="CityGML-Datei (.gml/.xml)")
    ap.add_argument("--json", action="store_true", help="Ausgabe als JSON")
    ap.add_argument("--no-geometry-checks", action="store_true",
                    help="Ebenheitsprüfung auslassen (schneller)")
    args = ap.parse_args(argv)
    t0 = time.perf_counter()
    try:
        summary = summarize(args.file, geometry_checks=not args.no_geometry_checks)
    except (ET.ParseError, OSError) as exc:
        print("Fehler: %s ist keine lesbare CityGML/XML-Datei (%s)" % (args.file, exc), file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=1))
    else:
        print(format_text(summary))
    print("Laufzeit %.2f s" % (time.perf_counter() - t0), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())

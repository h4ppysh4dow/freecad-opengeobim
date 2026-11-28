# SPDX-License-Identifier: LGPL-2.1-or-later
"""Index of a CityGML file in SQLite: semantics for queries, geometry on demand.

CityGML is an exchange format: a file can only be read from front to back.
The index is written once, during the first pass over a file, and then answers
the questions an application asks all the time without reading the file again:

* which city objects are there, of which type, where (bounding boxes),
* what are their attributes and those of their thematic surfaces,
* what did the checks find,
* and where in the file does a city object start and end, so that its full
  geometry can be read later, for that object alone (``read_members``).

Standard library only (``sqlite3``, ``mmap``, ``re``). One index file per
source file; it records size and modification time of the source and is
rebuilt when they change.
"""
from __future__ import annotations

import io
import json
import mmap
import os
import re
import sqlite3
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

from .checks import Checker, Finding, Settings
from .geometry import Bounds, surface_area
from .model import CityModel, Feature, GenericAttribute, polygon_index
from .reader import stream

SCHEMA_VERSION = 3

_SCHEMA = """
CREATE TABLE source (
    path TEXT NOT NULL, size INTEGER NOT NULL, mtime_ns INTEGER NOT NULL,
    citygml_version TEXT, srs_name TEXT,
    xmin REAL, ymin REAL, zmin REAL, xmax REAL, ymax REAL, zmax REAL,
    root_tag TEXT, header_end INTEGER, complete INTEGER NOT NULL DEFAULT 0);
CREATE TABLE feature (
    id INTEGER PRIMARY KEY,
    gml_id TEXT NOT NULL, type TEXT NOT NULL, module TEXT NOT NULL,
    parent TEXT, top TEXT NOT NULL, name TEXT, lod INTEGER,
    xmin REAL, ymin REAL, zmin REAL, xmax REAL, ymax REAL, zmax REAL,
    surfaces INTEGER NOT NULL, polygons INTEGER NOT NULL, data TEXT NOT NULL);
CREATE INDEX feature_gml_id ON feature (gml_id);
CREATE INDEX feature_top ON feature (top);
CREATE INDEX feature_type ON feature (type);
CREATE TABLE surface (
    id INTEGER PRIMARY KEY,
    feature TEXT NOT NULL, gml_id TEXT NOT NULL, type TEXT NOT NULL, lod INTEGER,
    area REAL NOT NULL, parent_surface TEXT, data TEXT NOT NULL);
CREATE INDEX surface_feature ON surface (feature);
CREATE TABLE member (top TEXT PRIMARY KEY, start INTEGER NOT NULL, stop INTEGER NOT NULL);
CREATE TABLE finding (
    rule TEXT NOT NULL, feature TEXT NOT NULL, object TEXT NOT NULL,
    message TEXT NOT NULL, value REAL);
CREATE INDEX finding_feature ON finding (feature);
CREATE TABLE version (id INTEGER PRIMARY KEY, gml_id TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE version_transition (id INTEGER PRIMARY KEY, gml_id TEXT NOT NULL, data TEXT NOT NULL);
"""

_MEMBER_START = re.compile(rb"<(?:[A-Za-z_][\w.\-]*:)?cityObjectMember(?=[\s>/])")
_MEMBER_END = re.compile(rb"</(?:[A-Za-z_][\w.\-]*:)?cityObjectMember\s*>")
_ROOT_TAG = re.compile(rb"<([A-Za-z_][\w.\-]*(?::[A-Za-z_][\w.\-]*)?)[\s>]")


# ---------------------------------------------------------------- values

def _plain(value: Any) -> Any:
    if isinstance(value, GenericAttribute):
        out = {"value": _plain(value.value), "type": value.type}
        if value.uom is not None:
            out["uom"] = value.uom
        return out
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


def _data(obj) -> str:
    """Attributes of a feature or surface as JSON (lossless, including units and types)."""
    out: Dict[str, Any] = {}
    if obj.attributes:
        out["attributes"] = _plain(obj.attributes)
    if obj.uoms:
        out["uoms"] = dict(obj.uoms)
    if obj.generic_attributes:
        out["generic"] = _plain(obj.generic_attributes)
    if obj.names:
        out["names"] = list(obj.names)
    if obj.description:
        out["description"] = obj.description
    if obj.identifier:
        out["identifier"] = obj.identifier
    if obj.external_references:
        out["external_references"] = [
            {"information_system": r.information_system, "target": r.target,
             "relation_type": r.relation_type} for r in obj.external_references]
    relations = getattr(obj, "relations", None)
    if relations:
        out["relations"] = {k: list(v) for k, v in relations.items()}
    addresses = getattr(obj, "addresses", None)
    if addresses:
        out["addresses"] = [
            {k: v for k, v in (("street", a.street), ("house_number", a.house_number),
                               ("postal_code", a.postal_code), ("locality", a.locality),
                               ("country", a.country)) if v} for a in addresses]
    return json.dumps(out, ensure_ascii=False, separators=(",", ":"))


def _bounds(features: Iterable[Feature], polygons: Dict[str, Any]) -> Tuple[Optional[float], ...]:
    """Bounding box of the features' geometry, including polygons they only refer to
    (a solid made of xlinks to the surfaces of another part)."""
    b = Bounds()
    for f in features:
        for _, poly in f.iter_polygons():
            b.add_ring(poly.exterior)
        for g in f.geometries:
            for ref in g.refs:
                poly = polygons.get(ref)
                if poly is not None:
                    b.add_ring(poly.exterior)
    box = b.as_tuple()
    return (None,) * 6 if box is None else box[0] + box[1]


_NOT_ELEMENTS = re.compile(rb"<!--.*?-->|<\?.*?\?>|<!DOCTYPE[^>]*>", re.S)


def strip_prolog(head: bytes) -> bytes:
    """``head`` without comments, processing instructions and DOCTYPE. A comment may contain
    text that looks like a tag; it must not be taken for the root element."""
    return _NOT_ELEMENTS.sub(b"", head)


def root_tag_name(head: bytes) -> bytes:
    """Qualified name of the first element in ``head`` (the root element), or ``b""``."""
    match = _ROOT_TAG.search(strip_prolog(head))
    return match.group(1) if match else b""


# ---------------------------------------------------------------- member positions

def member_spans(path: str) -> Tuple[List[Tuple[int, int]], bytes, int]:
    """Byte ranges of all ``cityObjectMember`` elements, the root tag name and the header end.

    The header is everything before the first member (XML declaration, root start tag with
    the namespace declarations, envelope). Header + one member + root end tag is a small,
    complete CityGML document.
    """
    spans: List[Tuple[int, int]] = []
    size = os.path.getsize(path)
    if size == 0:
        return spans, b"", 0
    with open(path, "rb") as fh, mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as data:
        pos = 0
        while True:
            start = _MEMBER_START.search(data, pos)
            if start is None:
                break
            end = _MEMBER_END.search(data, start.end())
            if end is None:
                break
            spans.append((start.start(), end.end()))
            pos = end.end()
        header_end = spans[0][0] if spans else size
        root = root_tag_name(data[:min(header_end, 1 << 20)])
    return spans, root, header_end


# ---------------------------------------------------------------- building

class IndexWriter:
    """Fills an index while the caller streams the file (one pass for everything)."""

    def __init__(self, db_path: str, source_path: str) -> None:
        self.source_path = os.path.abspath(source_path)
        # Written next to the final file and moved into place when complete: an import that
        # fails or is refused half-way never damages an index other models rely on.
        self.db_path = db_path
        self._work_path = db_path + ".tmp"
        if os.path.exists(self._work_path):
            os.remove(self._work_path)
        self.db = sqlite3.connect(self._work_path)
        self.db.executescript(_SCHEMA)
        self.db.execute("PRAGMA user_version = %d" % SCHEMA_VERSION)
        self.db.execute("PRAGMA journal_mode = OFF")
        self.db.execute("PRAGMA synchronous = OFF")
        self._tops: List[Optional[str]] = []

    def add_group(self, group: Sequence[Feature], findings: Iterable[Finding] = ()) -> None:
        """Index one top-level city object (``[root, *contained features]``)."""
        top = group[0].id
        # a generated top-level id depends on the position in the file: such an object can
        # only be found again by streaming, not by reading its byte range on its own
        self._tops.append(None if group[0].id_generated else top)
        features, surfaces = [], []
        polygons = polygon_index(group)
        for i, f in enumerate(group):
            box = _bounds(group if i == 0 else (f,), polygons)    # the root covers its parts
            features.append((f.id, f.type, f.module, f.parent, top,
                             f.names[0] if f.names else None, f.lod) + box +
                            (len(f.surfaces), sum(1 for _ in f.iter_polygons()), _data(f)))
            for s in f.surfaces:
                surfaces.append((f.id, s.id, s.type, s.lod, surface_area(s.polygons),
                                 s.parent_surface, _data(s)))
        self.db.executemany(
            "INSERT INTO feature (gml_id, type, module, parent, top, name, lod, xmin, ymin, zmin,"
            " xmax, ymax, zmax, surfaces, polygons, data) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            features)
        self.db.executemany(
            "INSERT INTO surface (feature, gml_id, type, lod, area, parent_surface, data)"
            " VALUES (?,?,?,?,?,?,?)", surfaces)
        self.add_findings(findings)

    def add_findings(self, findings: Iterable[Finding]) -> None:
        self.db.executemany(
            "INSERT INTO finding (rule, feature, object, message, value) VALUES (?,?,?,?,?)",
            [(f.rule, f.feature_id, f.object_id, f.message, f.value) for f in findings])

    def finish(self, model: CityModel) -> None:
        """Store the header and the member positions and mark the index as complete."""
        spans, root, header_end = member_spans(self.source_path)
        if len(spans) == len(self._tops):
            # members and stream results are in file order; a mismatch (other member kinds,
            # unusual markup) just means no random access - readers fall back to streaming
            self.db.executemany("INSERT OR IGNORE INTO member (top, start, stop) VALUES (?,?,?)",
                                [(top, a, b) for top, (a, b) in zip(self._tops, spans)
                                 if top is not None])
        self.db.executemany("INSERT INTO version (gml_id, data) VALUES (?,?)", [
            (v.id, json.dumps({"tags": v.tags, "members": v.members, "names": v.names,
                               "description": v.description, "attributes": _plain(v.attributes)},
                              ensure_ascii=False)) for v in model.versions])
        self.db.executemany("INSERT INTO version_transition (gml_id, data) VALUES (?,?)", [
            (t.id, json.dumps({"from": t.from_version, "to": t.to_version, "type": t.type,
                               "reason": t.reason, "clone_predecessor": t.clone_predecessor,
                               "transactions": [{"type": x.type, "old": x.old_feature,
                                                 "new": x.new_feature} for x in t.transactions]},
                              ensure_ascii=False)) for t in model.transitions])
        stat = os.stat(self.source_path)
        env = model.envelope
        box = (None,) * 6 if env is None else tuple(env[0]) + tuple(env[1])
        self.db.execute(
            "INSERT INTO source (path, size, mtime_ns, citygml_version, srs_name, xmin, ymin, zmin,"
            " xmax, ymax, zmax, root_tag, header_end, complete) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,1)",
            (self.source_path, stat.st_size, stat.st_mtime_ns, model.version, model.srs_name) + box +
            (root.decode("ascii", "replace"), header_end))
        self.db.commit()
        self.db.close()
        os.replace(self._work_path, self.db_path)

    def abort(self) -> None:
        self.db.close()
        if os.path.exists(self._work_path):
            os.remove(self._work_path)


def build_index(source_path: str, db_path: str, settings: Optional[Settings] = None) -> "Index":
    """Read ``source_path`` once and write its index to ``db_path``."""
    writer = IndexWriter(db_path, source_path)
    try:
        model = CityModel()
        checker = Checker(settings)
        for group in stream(source_path, model):
            writer.add_group(group, checker.add_group(group))
        writer.add_findings(checker.finish(model))
        writer.finish(model)
    except BaseException:
        writer.abort()
        raise
    return Index(db_path)


# ---------------------------------------------------------------- reading

class Index:
    """Read access to an index file."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self.db = sqlite3.connect(db_path)
        self.db.row_factory = sqlite3.Row
        row = self.db.execute("SELECT * FROM source").fetchone()
        if row is None or not row["complete"]:
            self.db.close()
            raise ValueError("incomplete index: %s" % db_path)
        self.source = dict(row)

    def close(self) -> None:
        self.db.close()

    def __enter__(self) -> "Index":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def is_current(self) -> bool:
        """True if the source file still has the size and time it was indexed with."""
        try:
            stat = os.stat(self.source["path"])
        except OSError:
            return False
        return (stat.st_size, stat.st_mtime_ns) == (self.source["size"], self.source["mtime_ns"])

    # ---- queries

    def count(self, type_name: Optional[str] = None) -> int:
        if type_name is None:
            return self.db.execute("SELECT count(*) FROM feature").fetchone()[0]
        return self.db.execute("SELECT count(*) FROM feature WHERE type = ?",
                               (type_name,)).fetchone()[0]

    def types(self) -> Dict[str, int]:
        return dict(self.db.execute("SELECT type, count(*) FROM feature GROUP BY type ORDER BY type"))

    def feature(self, gml_id: str) -> Optional[Dict[str, Any]]:
        row = self.db.execute("SELECT * FROM feature WHERE gml_id = ?", (gml_id,)).fetchone()
        return _row(row)

    def features(self, type_name: Optional[str] = None, top_level_only: bool = False,
                 bbox: Optional[Tuple[float, float, float, float]] = None,
                 limit: Optional[int] = None, text: Optional[str] = None,
                 with_findings: bool = False) -> Iterator[Dict[str, Any]]:
        """Features in file order, each with ``findings`` (number of check findings).

        ``bbox`` = (xmin, ymin, xmax, ymax) keeps what intersects it; ``text`` keeps features
        whose gml:id, name or attribute data contain it (case-insensitive);
        ``with_findings`` keeps features the checks reported.
        """
        where, args = self._where(type_name, top_level_only, bbox, text, with_findings)
        sql = ("SELECT feature.*, (SELECT count(*) FROM finding WHERE finding.feature = "
               "feature.gml_id) AS findings FROM feature" + where + " ORDER BY id")
        if limit is not None:
            sql += " LIMIT %d" % int(limit)
        for row in self.db.execute(sql, args):
            yield _row(row)

    def count_features(self, type_name: Optional[str] = None, top_level_only: bool = False,
                       bbox: Optional[Tuple[float, float, float, float]] = None,
                       text: Optional[str] = None, with_findings: bool = False) -> int:
        """Number of features ``features`` would return without a limit."""
        where, args = self._where(type_name, top_level_only, bbox, text, with_findings)
        return self.db.execute("SELECT count(*) FROM feature" + where, args).fetchone()[0]

    @staticmethod
    def _where(type_name, top_level_only, bbox, text, with_findings) -> Tuple[str, List[Any]]:
        where: List[str] = []
        args: List[Any] = []
        if type_name is not None:
            where.append("type = ?")
            args.append(type_name)
        if top_level_only:
            where.append("parent IS NULL")
        if bbox is not None:
            where.append("xmin <= ? AND xmax >= ? AND ymin <= ? AND ymax >= ?")
            args += [bbox[2], bbox[0], bbox[3], bbox[1]]
        if text:
            pattern = "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            where.append("(gml_id LIKE ? ESCAPE '\\' OR name LIKE ? ESCAPE '\\' "
                         "OR data LIKE ? ESCAPE '\\')")
            args += [pattern, pattern, pattern]
        if with_findings:
            where.append("EXISTS (SELECT 1 FROM finding WHERE finding.feature = feature.gml_id)")
        return (" WHERE " + " AND ".join(where) if where else ""), args

    def parts(self, top: str) -> List[Dict[str, Any]]:
        """A top-level city object and everything it contains, parents before children."""
        return [_row(r) for r in self.db.execute(
            "SELECT * FROM feature WHERE top = ? ORDER BY id", (top,))]

    def surfaces(self, feature_id: str) -> List[Dict[str, Any]]:
        return [_row(r) for r in self.db.execute(
            "SELECT * FROM surface WHERE feature = ? ORDER BY id", (feature_id,))]

    def findings(self, feature_id: Optional[str] = None) -> List[Dict[str, Any]]:
        if feature_id is None:
            rows = self.db.execute("SELECT * FROM finding")
        else:
            rows = self.db.execute("SELECT * FROM finding WHERE feature = ?", (feature_id,))
        return [dict(r) for r in rows]

    def finding_counts(self) -> Dict[str, int]:
        return dict(self.db.execute("SELECT rule, count(*) FROM finding GROUP BY rule"))

    def versions(self) -> List[Dict[str, Any]]:
        """CityGML 3.0 versions: gml_id, tags, members (feature ids), names, description."""
        return [dict(json.loads(r["data"]), gml_id=r["gml_id"]) for r in self.db.execute(
            "SELECT gml_id, data FROM version ORDER BY id")]

    def version_transitions(self) -> List[Dict[str, Any]]:
        return [dict(json.loads(r["data"]), gml_id=r["gml_id"]) for r in self.db.execute(
            "SELECT gml_id, data FROM version_transition ORDER BY id")]

    def stamp(self) -> str:
        """Identifies the state of the source file this index describes."""
        return "%d:%d" % (self.source["size"], self.source["mtime_ns"])

    def top_of(self, gml_id: str) -> Optional[str]:
        row = self.db.execute("SELECT top FROM feature WHERE gml_id = ?", (gml_id,)).fetchone()
        return row[0] if row else None

    # ---- geometry on demand

    def has_random_access(self) -> bool:
        return self.db.execute("SELECT count(*) FROM member").fetchone()[0] > 0

    def read_members(self, tops: Iterable[str]) -> Dict[str, List[Feature]]:
        """Read the given top-level city objects with their full geometry from the source.

        Uses the stored byte ranges where available and reads only those parts of the file;
        otherwise (or if a range does not yield the expected object) streams the whole file
        once. Returns top gml:id -> ``[root, *contained features]``.
        """
        wanted = list(dict.fromkeys(tops))
        found: Dict[str, List[Feature]] = {}
        if not self.is_current():
            raise ValueError("the source file changed since it was indexed: %s" % self.source["path"])
        spans = {}
        if wanted and self.has_random_access():
            marks = ",".join("?" * len(wanted))
            spans = {r["top"]: (r["start"], r["stop"]) for r in self.db.execute(
                "SELECT top, start, stop FROM member WHERE top IN (%s)" % marks, wanted)}
        if spans:
            closing = b"</" + self.source["root_tag"].encode("ascii") + b">"
            with open(self.source["path"], "rb") as fh:
                header = fh.read(self.source["header_end"])
                for top, (start, stop) in sorted(spans.items(), key=lambda kv: kv[1]):
                    fh.seek(start)
                    document = header + fh.read(stop - start) + closing
                    try:
                        for group in stream(io.BytesIO(document)):
                            if group and group[0].id == top:
                                found[top] = group
                    except Exception:        # damaged range: handled by the fallback below
                        pass
        missing = [t for t in wanted if t not in found]
        if missing:
            todo = set(missing)
            for group in stream(self.source["path"]):
                if group and group[0].id in todo:
                    found[group[0].id] = group
                    todo.discard(group[0].id)
                    if not todo:
                        break
        return found


def _row(row) -> Optional[Dict[str, Any]]:
    if row is None:
        return None
    out = dict(row)
    out["data"] = json.loads(out["data"])
    return out


def open_if_current(db_path: str, source_path: str) -> Optional[Index]:
    """The index at ``db_path`` if it exists, is complete and matches ``source_path``."""
    if not os.path.exists(db_path):
        return None
    try:
        index = Index(db_path)
    except (sqlite3.Error, ValueError):
        return None
    version = index.db.execute("PRAGMA user_version").fetchone()[0]
    if version != SCHEMA_VERSION or index.source["path"] != os.path.abspath(source_path) \
            or not index.is_current():
        index.close()
        return None
    return index

# SPDX-License-Identifier: LGPL-2.1-or-later
"""Export chosen city objects into a new CityGML file by copying them from their files.

Every ``cityObjectMember`` is copied byte for byte from its source file (the
index knows where each one starts and ends). Nothing is interpreted or
rewritten, so nothing inside a city object can get lost: attributes this
library does not know, appearances inside the object, application-specific
extensions. The new file gets a fresh header: the root element with the
namespace declarations of the sources and an envelope of what was exported.

Consequences:

* The exported file has the CityGML version of its sources. Sources of
  different versions cannot be combined (convert first, for example with
  ``citygml-tools upgrade``).
* Only city objects are exported. What stands next to them at the top of a
  file is not: global appearances and CityGML 3.0 versions and version
  transitions. References (xlinks) from an exported object to an object that is
  not exported point nowhere in the new file.

Standard library only.
"""
from __future__ import annotations

import os
import re
from typing import Dict, List, Optional, Sequence, Tuple

from .index import Index, strip_prolog
from .reader import GML_NS

_START_TAG = (r"<%s(?:\s+[^\s=<>]+\s*=\s*(?:\"[^\"]*\"|'[^']*'))*\s*>")
_XMLNS = re.compile(rb"\s(xmlns(?::[^\s=]+)?)\s*=\s*(\"[^\"]*\"|'[^']*')")
_ENCODING = re.compile(rb"<\?xml[^>]*encoding\s*=\s*[\"']([^\"']+)[\"']")
CHUNK = 1 << 20


class ExportError(ValueError):
    """The export is not possible; the message says why in plain words."""


def _header(index: Index) -> Tuple[bytes, bytes, str]:
    """(root start tag, root tag name, declared encoding) of the source of ``index``."""
    with open(index.source["path"], "rb") as fh:
        head = fh.read(index.source["header_end"])
    name = index.source["root_tag"].encode("ascii")
    match = re.search((_START_TAG % re.escape(name.decode("ascii"))).encode("ascii"),
                      strip_prolog(head))
    if match is None:
        raise ExportError("The start of %s could not be read." % index.source["path"])
    encoding = _ENCODING.search(head)
    return match.group(0), name, (encoding.group(1).decode("ascii") if encoding else "UTF-8")


def _namespaces(tag: bytes) -> Dict[bytes, bytes]:
    return {m.group(1): m.group(2)[1:-1] for m in _XMLNS.finditer(tag)}


def _gml_prefix(namespaces: Dict[bytes, bytes]) -> Optional[bytes]:
    """Prefix bound to GML in the root tag (``b""`` for the default namespace)."""
    for name, uri in namespaces.items():
        if uri.decode("ascii", "replace") in GML_NS:
            return name[6:] if name.startswith(b"xmlns:") else b""
    return None


def export_members(target: str, items: Sequence[Tuple[Index, Sequence[str]]]) -> dict:
    """Write the given top-level city objects to the new file ``target``.

    ``items`` pairs an index with the gml:ids to take from its source. Returns a report
    (number of city objects, CityGML version, bytes, sources). Raises ``ExportError`` before
    anything is written if the sources cannot be combined or an object cannot be copied.
    """
    items = [(index, list(dict.fromkeys(ids))) for index, ids in items if ids]
    if not items:
        raise ExportError("Nothing to export.")
    if any(os.path.abspath(target) == index.source["path"] for index, _ in items):
        raise ExportError("The export cannot overwrite one of its source files.")

    versions = sorted({index.source["citygml_version"] or "?" for index, _ in items})
    if len(versions) > 1:
        raise ExportError(
            "The city objects come from files of different CityGML versions (%s). Export "
            "them separately, or convert the files to one version first." % ", ".join(versions))
    srs = {index.source["srs_name"] for index, _ in items}
    if len(srs) > 1:
        raise ExportError(
            "The files use different coordinate reference systems (%s); they cannot be "
            "combined in one file." % ", ".join(sorted(str(s) for s in srs)))

    # where each city object stands in its file
    plan: List[Tuple[str, List[Tuple[int, int]]]] = []
    box = [float("inf")] * 3 + [float("-inf")] * 3
    count = 0
    for index, ids in items:
        if not index.is_current():
            raise ExportError("The source file %s changed since it was indexed."
                              % index.source["path"])
        spans = {}
        for i in range(0, len(ids), 500):
            part = ids[i:i + 500]
            marks = ",".join("?" * len(part))
            for row in index.db.execute(
                    "SELECT top, start, stop FROM member WHERE top IN (%s)" % marks, part):
                spans[row["top"]] = (row["start"], row["stop"])
            for row in index.db.execute(
                    "SELECT xmin, ymin, zmin, xmax, ymax, zmax FROM feature "
                    "WHERE parent IS NULL AND gml_id IN (%s)" % marks, part):
                if row["xmin"] is not None:
                    for k in range(3):
                        box[k] = min(box[k], row[k])
                        box[k + 3] = max(box[k + 3], row[k + 3])
        missing = [i for i in ids if i not in spans]
        if missing:
            raise ExportError(
                "%d city objects of %s cannot be copied because their position in the file "
                "is not known (for example objects without gml:id): %s"
                % (len(missing), os.path.basename(index.source["path"]), ", ".join(missing[:5])))
        plan.append((index.source["path"], sorted(spans[i] for i in ids)))
        count += len(ids)

    # one root tag for all: the first source's, plus namespace declarations the others add
    root_tag, root_name, encoding = _header(items[0][0])
    declared = _namespaces(root_tag)
    extra: Dict[bytes, bytes] = {}
    for index, _ in items[1:]:
        tag, name, other_encoding = _header(index)
        if name != root_name or other_encoding.upper() != encoding.upper():
            raise ExportError(
                "%s is written differently (root element or character encoding) than %s; "
                "the two cannot be combined in one file."
                % (os.path.basename(index.source["path"]), os.path.basename(items[0][0].source["path"])))
        for prefix, uri in _namespaces(tag).items():
            known = declared.get(prefix, extra.get(prefix))
            if known is None:
                extra[prefix] = uri
            elif known != uri:
                raise ExportError(
                    "%s uses the prefix %s for another namespace than %s; the two cannot be "
                    "combined in one file." % (os.path.basename(index.source["path"]),
                                               prefix.decode("ascii", "replace").replace("xmlns:", ""),
                                               os.path.basename(items[0][0].source["path"])))
    if extra:
        addition = b"".join(b' %s="%s"' % (p, u) for p, u in sorted(extra.items()))
        root_tag = root_tag[:-1].rstrip() + addition + b">"
        declared.update(extra)

    gml = _gml_prefix(declared)
    envelope = b""
    if gml is not None and box[0] != float("inf"):
        q = (gml + b":") if gml else b""
        srs_name = next(iter(srs))
        attrs = b' srsDimension="3"'
        if srs_name:
            attrs = b' srsName="%s"' % srs_name.replace("&", "&amp;").replace('"', "&quot;") \
                .encode(encoding) + attrs
        envelope = (b"  <%sboundedBy>\n    <%sEnvelope%s>\n      <%slowerCorner>%s</%slowerCorner>\n"
                    b"      <%supperCorner>%s</%supperCorner>\n    </%sEnvelope>\n  </%sboundedBy>\n"
                    % (q, q, attrs, q, _corner(box[:3]), q, q, _corner(box[3:]), q, q, q))

    work = target + ".part"
    try:
        with open(work, "wb") as out:
            out.write(b'<?xml version="1.0" encoding="%s"?>\n' % encoding.encode("ascii"))
            out.write(root_tag + b"\n")
            out.write(envelope)
            for path, spans in plan:
                with open(path, "rb") as source:
                    for start, stop in spans:
                        source.seek(start)
                        out.write(b"  ")
                        remaining = stop - start
                        while remaining > 0:
                            data = source.read(min(CHUNK, remaining))
                            if not data:
                                raise ExportError("%s ended unexpectedly." % path)
                            out.write(data)
                            remaining -= len(data)
                        out.write(b"\n")
            out.write(b"</" + root_name + b">\n")
        os.replace(work, target)
    except BaseException:
        if os.path.exists(work):
            os.remove(work)
        raise
    return {
        "file": target,
        "city_objects": count,
        "citygml_version": versions[0],
        "srs_name": next(iter(srs)),
        "bytes": os.path.getsize(target),
        "sources": [path for path, _ in plan],
        "envelope": None if box[0] == float("inf") else box,
    }


def _corner(values) -> bytes:
    return (" ".join(repr(float(v)) for v in values)).encode("ascii")

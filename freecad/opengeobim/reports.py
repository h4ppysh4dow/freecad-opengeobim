# SPDX-License-Identifier: LGPL-2.1-or-later
"""Import reports as plain text (no GUI needed)."""
from __future__ import annotations

import json
from typing import List

from .citygml.checks import RULES

REPORT_PROPERTY = "ImportReport"


def _counts(title: str, counts: dict) -> List[str]:
    if not counts:
        return []
    return [title] + ["    %s: %d" % (k, counts[k]) for k in sorted(counts)]


def report_text(report: dict) -> str:
    """Plain-text summary of one import report (the JSON stored on the root group)."""
    plan, shapes = report["plan"], report["shapes"]
    lines = [
        report["file"],
        "CityGML %s, imported with %s in %.1f s" % (
            report.get("citygml_version") or "?", report["importer"], report.get("seconds", 0.0)),
        "Coordinate reference system: %s" % (report.get("srs_name") or "not declared"),
        "Project origin (m): %s" % ", ".join("%g" % v for v in report["origin_m"]),
        "",
        "City objects: %d" % report["city_objects"],
    ]
    lines += _counts("Features", plan["features"])
    lines += _counts("Thematic surfaces", plan["surfaces"])
    lines.append("Polygons: %d" % plan["polygons"])
    overview = report.get("overview")
    if overview:
        lines.append("Shown as overview: %d triangles (%d polygons not drawn, %d approximate)" % (
            overview["triangles"], overview["failed_polygons"], overview["approximate_polygons"]))
    else:
        lines.append("CAD faces: %d exact, %d on a best-fit plane (up to %.1f mm), %d failed" % (
            shapes["faces_exact"], shapes["faces_fitted"], shapes["max_fit_deviation_mm"],
            shapes["faces_failed"]))
        if shapes["solids_closed"] or shapes["solids_open"]:
            lines.append("Solids: %d closed, %d not closed" % (
                shapes["solids_closed"], shapes["solids_open"]))
    if report.get("versions"):
        lines.append("Versions: %d, transitions: %d" % (
            report["versions"], report["version_transitions"]))
    lines.append("")
    if report["checks"]:
        lines.append("Check findings")
        lines += ["    %s: %d" % (RULES[rule].title, n) for rule, n in sorted(report["checks"].items())]
    else:
        lines.append("Check findings: none")
    problems = []
    if plan["degenerate_rings"]:
        problems.append("%d degenerate rings dropped" % plan["degenerate_rings"])
    if plan["unresolved_refs"]:
        problems.append("%d unresolved geometry references" % plan["unresolved_refs"])
    skipped = report["skipped_elements"]
    if skipped:
        problems.append("not imported: " + ", ".join("%s (%d)" % (k, skipped[k]) for k in sorted(skipped)))
    problems += report["warnings"]
    if problems:
        lines += ["", "Not imported and warnings"] + ["    " + p for p in problems]
    return "\n".join(lines)


def document_text(doc) -> str:
    parts = [report_text(json.loads(getattr(o, REPORT_PROPERTY)))
             for o in doc.Objects if REPORT_PROPERTY in o.PropertiesList]
    return ("\n\n" + "-" * 60 + "\n\n").join(parts)

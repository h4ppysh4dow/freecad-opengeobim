# SPDX-License-Identifier: LGPL-2.1-or-later
"""CityGML import for FreeCAD (CityGML 1.0, 2.0 and 3.0).

``open`` and ``insert`` are the entry points FreeCAD calls for a registered
file type; ``import_citygml`` is the scriptable API and returns the report.
"""
from __future__ import annotations

import dataclasses
import hashlib
import os
import sqlite3
import time
from typing import Dict, List, Optional

import FreeCAD

from . import __version__
from .citygml import CityModel, stream
from .citygml.checks import RULES, Checker, Finding, Settings, count_by_rule
from .citygml.geometry import ProjectOrigin, snap_origin
from .citygml.index import IndexWriter
from .fc_document import ModelBuilder, existing_origin
from .fc_overview import OverviewBuilder
from .scene import Options, PlanStats, first_point, plan_group

PARAMETERS = "User parameter:BaseApp/Preferences/Mod/openGeoBIM"
ORIGIN_GRID_M = 1000.0
# Single precision in the 3D view resolves about 1 mm at 10 km from the origin.
FAR_FROM_ORIGIN_M = 10000.0
PROGRESS_EVERY = 500
MAX_STORED_FINDINGS = 5000              # the check report keeps at most this many rows


# CAD objects for whole tiles need gigabytes in the GUI (measured: 133 MB LoD2 tile, 5.0 GB
# merged; four tiles exceed 11 GB), the overview about 0.15 GB per tile (40 tiles: 1.1 GB).
AUTO_OVERVIEW_BYTES = 20 * 1024 * 1024


def options_from_preferences(filename: Optional[str] = None) -> Options:
    """Options from the user parameters.

    ``SurfaceObjects``: ``each`` (one CAD object per thematic surface), ``merged`` (one per
    surface type of a feature), ``overview`` (the whole file as a few meshes; details of
    single city objects are loaded on demand) or ``auto`` (default): ``overview`` for files
    of 20 MB and more, ``each`` below.
    """
    params = FreeCAD.ParamGet(PARAMETERS)
    mode = params.GetString("SurfaceObjects", "auto")
    if mode == "auto":
        big = filename is not None and os.path.getsize(filename) >= AUTO_OVERVIEW_BYTES
        mode = "overview" if big else "each"
        if big:
            FreeCAD.Console.PrintMessage(
                "openGeoBIM: large file, shown as an overview. Select buildings and use "
                "\"Load details\" for their semantics (parameter SurfaceObjects = each "
                "imports everything as CAD objects).\n")
    return Options(merge_surfaces=mode == "merged", overview=mode == "overview",
                   solids=params.GetBool("BuildSolids", False))


def check_settings_from_preferences() -> Settings:
    """``PlanarityTolerance`` in metres; ``CheckAreaAttribute`` names a generic attribute with
    a surface area in m² to compare with the geometry (``Flaeche`` in German AdV LoD2 data)."""
    params = FreeCAD.ParamGet(PARAMETERS)
    return Settings(planarity_tolerance_m=params.GetFloat("PlanarityTolerance", 0.01),
                    area_attribute=params.GetString("CheckAreaAttribute", "Flaeche") or None)


def index_path(filename: str) -> str:
    """Where the index of a source file is cached (one index per file, reused by all
    documents; it is rebuilt when the file changes)."""
    base = FreeCAD.getUserCachePath() if hasattr(FreeCAD, "getUserCachePath") \
        else FreeCAD.getUserAppDataDir()
    name = hashlib.sha1(os.path.abspath(filename).encode("utf-8")).hexdigest()[:20]
    return os.path.join(base, "openGeoBIM", "index", name + ".sqlite")


def _open_index_writer(filename: str, warnings: List[str]) -> Optional[IndexWriter]:
    path = index_path(filename)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return IndexWriter(path, filename)
    except (OSError, sqlite3.Error) as error:
        warnings.append("No index could be written (%s); details cannot be loaded "
                        "from the overview." % error)
        return None


def _chain(first, rest, index):
    """``first`` followed by ``rest``; an unfinished index is discarded if reading fails."""
    try:
        if first is not None:
            yield first
        for item in rest:
            yield item
    except BaseException:
        if index is not None:
            index.abort()
        raise


class AlreadyAttached(ValueError):
    """The file is already in the document."""


def _held_in_document(doc, filename: str) -> set:
    """gml:ids of ``filename`` that sets of the document already hold (they are not imported
    a second time). Raises ``AlreadyAttached`` if the file itself is still in the document."""
    from . import model_data
    path = os.path.abspath(filename)
    stat = os.stat(filename)
    stamp = "%d:%d" % (stat.st_size, stat.st_mtime_ns)
    models = [o for o in doc.Objects if "OriginEasting" in o.PropertiesList]
    raw = [m for m in models if model_data.SOURCES_PROPERTY not in m.PropertiesList
           and m.SourceFile == path]
    if raw:
        raise AlreadyAttached(
            "%s is already in this document (%s). Detach it first to import it again."
            % (os.path.basename(path), raw[0].Label))
    held = model_data.held_from(models, path, stamp)
    return held or set()


def _by_feature(findings: List[Finding]) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {}
    for f in findings:
        out.setdefault(f.feature_id, []).append(f.message)
    return out


def _choose_origin(doc, model: CityModel, group) -> ProjectOrigin:
    origin = existing_origin(doc)
    if origin is not None:
        return origin
    point = model.envelope[0] if model.envelope else first_point(group)
    if point is None:
        return ProjectOrigin(0.0, 0.0, 0.0)
    return snap_origin(point, ORIGIN_GRID_M)


def import_citygml(filename: str, doc, options: Optional[Options] = None,
                   check_settings: Optional[Settings] = None) -> dict:
    """Import ``filename`` into ``doc`` and return the import report."""
    options = options or options_from_preferences(filename)
    started = time.time()
    model = CityModel()
    stats = PlanStats()
    builder = None
    overview = OverviewBuilder() if options.overview else None
    # the overview only needs polygons per surface type, not one node per surface
    plan_options = dataclasses.replace(options, merge_surfaces=True) if options.overview else options
    checker = Checker(check_settings or check_settings_from_preferences())
    findings: List[Finding] = []
    warnings: List[str] = []
    held = _held_in_document(doc, filename)     # may refuse the import: before anything is written
    index = _open_index_writer(filename, warnings) if options.overview else None
    count = 0
    imported: List[str] = []
    try:
        groups = stream(filename, model)
        first = next(groups, None)
    except BaseException:
        if index is not None:
            index.abort()
        raise
    for group in _chain(first, groups, index):
        if held and group[0].id in held:
            # not built a second time, but still part of the file: the checks need to know
            # it (references to it are valid) and the index describes the whole file
            skipped = checker.add_group(group)
            if index is not None:
                index.add_group(group, skipped)
            continue
        imported.append(group[0].id)
        if builder is None:
            origin = _choose_origin(doc, model, group)
            builder = ModelBuilder(doc, os.path.basename(filename), filename, origin)
            point = first_point(group)
            if point and max(abs(point[0] - origin.x), abs(point[1] - origin.y)) > FAR_FROM_ORIGIN_M:
                warnings.append(
                    "The data lies more than %d km from the origin of this document; "
                    "the 3D view may show jitter. Import it into a new document."
                    % (FAR_FROM_ORIGIN_M / 1000))
        found = checker.add_group(group)
        findings.extend(found)
        by_feature = _by_feature(found)
        if index is not None:
            index.add_group(group, found)
        for node in plan_group(group, builder.origin, plan_options, stats):
            if overview is not None:
                overview.add(node)
            else:
                builder.add(node, findings=by_feature, source_file=os.path.abspath(filename))
        count += 1
        if count % PROGRESS_EVERY == 0:
            FreeCAD.Console.PrintMessage("openGeoBIM: %d city objects ...\n" % count)
    if builder is None:                     # file without city objects
        builder = ModelBuilder(doc, os.path.basename(filename), filename,
                               _choose_origin(doc, model, ()))
    builder.set_header(model)
    if held:
        from . import model_data
        model_data.set_members(builder.root, imported)
        warnings.append(
            "%d city objects of this file are already in sets of this document and were not "
            "imported again." % len(held))
    if overview is not None:
        overview.build(doc, builder.root)
    else:
        builder.add_versions(model)
    late = checker.finish(model)
    findings.extend(late)
    if index is not None:
        index.add_findings(late)
        index.finish(model)
        stat = os.stat(filename)
        builder.set_index_file(index_path(filename), "%d:%d" % (stat.st_size, stat.st_mtime_ns))
    if overview is not None and (model.versions or model.transitions):
        warnings.append(
            "This file has %d versions. An overview shows all of them at once; import the file "
            "with the parameter SurfaceObjects = each to switch between versions."
            % len(model.versions))
    for feature_id, messages in _by_feature(late).items():
        if feature_id:
            builder.add_findings(feature_id, messages)
    counts = count_by_rule(findings)
    builder.set_check_report({
        "settings": dataclasses.asdict(checker.settings),
        "counts": counts,
        "stored": min(len(findings), MAX_STORED_FINDINGS),
        "findings": [[f.rule, f.feature_id, f.object_id, f.message, f.value]
                     for f in findings[:MAX_STORED_FINDINGS]],
    })

    report = {
        "importer": "openGeoBIM %s" % __version__,
        "file": filename,
        "citygml_version": model.version,
        "srs_name": model.srs_name,
        "origin_m": list(builder.origin.as_tuple()),
        "options": dataclasses.asdict(options),
        "city_objects": count,
        "plan": dataclasses.asdict(stats),
        "shapes": dataclasses.asdict(builder.shape_stats),
        "overview": None if overview is None else {
            "triangles": overview.triangles, "failed_polygons": overview.failed_polygons,
            "approximate_polygons": overview.approximate_polygons},
        "versions": len(model.versions),
        "version_transitions": len(model.transitions),
        "checks": counts,
        "skipped_elements": dict(model.skipped),
        "warnings": warnings,
    }
    doc.recompute()
    report["seconds"] = round(time.time() - started, 2)
    builder.set_report(report)
    _print_summary(report)
    return report


def _print_summary(report: dict) -> None:
    plan, shapes = report["plan"], report["shapes"]
    out = FreeCAD.Console.PrintMessage
    out("openGeoBIM: CityGML %s, %d city objects, %d features, %d thematic surfaces, "
        "%d polygons in %.1f s\n" % (
            report["citygml_version"] or "?", report["city_objects"],
            sum(plan["features"].values()), sum(plan["surfaces"].values()),
            plan["polygons"], report["seconds"]))
    if shapes["faces_fitted"]:
        out("openGeoBIM: %d faces are not exactly planar (up to %.1f mm); built on the "
            "best-fit plane\n" % (shapes["faces_fitted"], shapes["max_fit_deviation_mm"]))
    problems = []
    if shapes["faces_failed"]:
        problems.append("%d polygons could not be built" % shapes["faces_failed"])
    if plan["degenerate_rings"]:
        problems.append("%d degenerate rings dropped" % plan["degenerate_rings"])
    if plan["unresolved_refs"]:
        problems.append("%d unresolved xlinks" % plan["unresolved_refs"])
    if report["skipped_elements"]:
        problems.append("not imported: " + ", ".join(
            "%s (%d)" % kv for kv in sorted(report["skipped_elements"].items())))
    for rule, n in sorted(report["checks"].items()):
        problems.append("check: %d x %s" % (n, RULES[rule].title))
    for text in problems + report["warnings"]:
        FreeCAD.Console.PrintWarning("openGeoBIM: %s\n" % text)


def _fit_view(doc) -> None:
    """Isometric view of the whole model in the document's own 3D view.

    Addresses the view of ``doc`` directly: the active tab may be something
    else (for example the start page) while the file is being opened.
    """
    if not FreeCAD.GuiUp:
        return
    import FreeCADGui
    gui_doc = FreeCADGui.getDocument(doc.Name)
    views = gui_doc.mdiViewsOfType("Gui::View3DInventor") if gui_doc is not None else []
    # With navigation animations on, the camera turns over the next frames and
    # fitAll() would fit the model for the old orientation (the view ends up
    # empty). Switch the animation off for these two calls only.
    params = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
    animated = params.GetBool("UseNavigationAnimations", True)
    params.SetBool("UseNavigationAnimations", False)
    try:
        for view in views:
            view.viewIsometric()
            view.fitAll()
    finally:
        params.SetBool("UseNavigationAnimations", animated)


def open(filename: str):                    # noqa: A001 - name required by FreeCAD
    """Called by FreeCAD for File > Open."""
    name = os.path.splitext(os.path.basename(filename))[0]
    doc = FreeCAD.newDocument(name)
    doc.Label = name
    import_citygml(filename, doc)
    _fit_view(doc)
    return doc


def insert(filename: str, docname: str) -> None:
    """Called by FreeCAD for File > Import into the document ``docname``."""
    try:
        doc = FreeCAD.getDocument(docname)
    except NameError:
        doc = FreeCAD.newDocument(docname)
    try:
        import_citygml(filename, doc)
    except AlreadyAttached as error:
        FreeCAD.Console.PrintWarning("openGeoBIM: %s\n" % error)
        return
    _fit_view(doc)

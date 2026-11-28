# SPDX-License-Identifier: LGPL-2.1-or-later
"""CityGML import for FreeCAD (CityGML 1.0, 2.0 and 3.0).

``open`` and ``insert`` are the entry points FreeCAD calls for a registered
file type; ``import_citygml`` is the scriptable API and returns the report.
"""
from __future__ import annotations

import dataclasses
import os
import time
from typing import Optional

import FreeCAD

from . import __version__
from .citygml import CityModel, stream
from .citygml.geometry import ProjectOrigin, snap_origin
from .fc_document import ModelBuilder, existing_origin
from .scene import Options, PlanStats, first_point, plan_group

PARAMETERS = "User parameter:BaseApp/Preferences/Mod/openGeoBIM"
ORIGIN_GRID_M = 1000.0
# Single precision in the 3D view resolves about 1 mm at 10 km from the origin.
FAR_FROM_ORIGIN_M = 10000.0
PROGRESS_EVERY = 500


# Whole tiles with one object per surface need several GB of memory in the GUI
# (measured: 61 MB LoD2 tile, 45 735 objects, 8.6 GB), merged about a third.
AUTO_MERGE_BYTES = 20 * 1024 * 1024


def options_from_preferences(filename: Optional[str] = None) -> Options:
    """Options from the user parameters.

    ``SurfaceObjects``: ``each`` (one object per thematic surface), ``merged``
    (one per surface type of a feature) or ``auto`` (default): ``merged`` for
    files of 20 MB and more, ``each`` below.
    """
    params = FreeCAD.ParamGet(PARAMETERS)
    mode = params.GetString("SurfaceObjects", "auto")
    if mode == "auto":
        big = filename is not None and os.path.getsize(filename) >= AUTO_MERGE_BYTES
        mode = "merged" if big else "each"
        if big:
            FreeCAD.Console.PrintMessage(
                "openGeoBIM: large file, surfaces are merged per type (parameter "
                "SurfaceObjects = each keeps one object per surface)\n")
    return Options(merge_surfaces=mode == "merged", solids=params.GetBool("BuildSolids", False))


def _choose_origin(doc, model: CityModel, group) -> ProjectOrigin:
    origin = existing_origin(doc)
    if origin is not None:
        return origin
    point = model.envelope[0] if model.envelope else first_point(group)
    if point is None:
        return ProjectOrigin(0.0, 0.0, 0.0)
    return snap_origin(point, ORIGIN_GRID_M)


def import_citygml(filename: str, doc, options: Optional[Options] = None) -> dict:
    """Import ``filename`` into ``doc`` and return the import report."""
    options = options or options_from_preferences(filename)
    started = time.time()
    model = CityModel()
    stats = PlanStats()
    builder = None
    warnings = []
    count = 0
    for group in stream(filename, model):
        if builder is None:
            origin = _choose_origin(doc, model, group)
            builder = ModelBuilder(doc, os.path.basename(filename), filename, origin)
            point = first_point(group)
            if point and max(abs(point[0] - origin.x), abs(point[1] - origin.y)) > FAR_FROM_ORIGIN_M:
                warnings.append(
                    "The data lies more than %d km from the origin of this document; "
                    "the 3D view may show jitter. Import it into a new document."
                    % (FAR_FROM_ORIGIN_M / 1000))
        for node in plan_group(group, builder.origin, options, stats):
            builder.add(node)
        count += 1
        if count % PROGRESS_EVERY == 0:
            FreeCAD.Console.PrintMessage("openGeoBIM: %d city objects ...\n" % count)
    if builder is None:                     # file without city objects
        builder = ModelBuilder(doc, os.path.basename(filename), filename,
                               _choose_origin(doc, model, ()))
    builder.set_header(model)
    builder.add_versions(model)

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
        "versions": len(model.versions),
        "version_transitions": len(model.transitions),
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
    import_citygml(filename, doc)
    _fit_view(doc)

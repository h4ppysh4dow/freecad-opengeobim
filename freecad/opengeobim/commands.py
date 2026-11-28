# SPDX-License-Identifier: LGPL-2.1-or-later
"""GUI commands of the openGeoBIM workbench."""
import FreeCAD
import FreeCADGui

from . import paths
from .paths import (
    HELP_URL, ICON, ICON_CHECK, ICON_DETAILS, ICON_HELP, ICON_REPORT, ICON_SPEC, ICON_TABLE,
    ICON_VERSION)


def _has_models() -> bool:
    doc = FreeCAD.ActiveDocument
    return doc is not None and any("OriginEasting" in o.PropertiesList for o in doc.Objects)


def _view3d():
    """The active 3D view, or ``None`` (with a message) if another kind of view is active."""
    view = FreeCADGui.ActiveDocument.ActiveView if FreeCADGui.ActiveDocument else None
    if view is None or not hasattr(view, "getViewDirection"):
        FreeCAD.Console.PrintError("openGeoBIM: switch to the 3D view first.\n")
        return None
    return view


ASK_BEFORE_LOADING = 200


class ImportCityGML:
    """File dialog for CityGML files, including those named ``*.xml``.

    ``*.gml`` is also registered with File > Open/Import. ``*.xml`` is not,
    because FreeCAD already assigns that extension to another importer.
    """

    def GetResources(self):
        return {
            "Pixmap": ICON,
            "MenuText": "Import CityGML...",
            "ToolTip": "Import a CityGML 1.0, 2.0 or 3.0 file (*.gml, *.xml) "
                       "into the active document",
        }

    def IsActive(self):
        return True

    def Activated(self):
        from PySide import QtWidgets

        from . import importer
        paths, _ = QtWidgets.QFileDialog.getOpenFileNames(
            FreeCADGui.getMainWindow(), "Import CityGML", "",
            "CityGML (*.gml *.xml);;All files (*)")
        for path in paths:                   # several files share one document and origin
            doc = FreeCAD.ActiveDocument
            if doc is None:
                importer.open(path)
            else:
                importer.insert(path, doc.Name)


class SelectMode:
    """Drag an area or click buildings to select them."""

    def GetResources(self):
        return {
            "Pixmap": paths.ICON_SELECT,
            "MenuText": "Select",
            "ToolTip": "Select buildings in the top view. Drag from left to right: everything "
                       "completely inside the rectangle. Drag from right to left: everything "
                       "the rectangle touches. Shift+drag unselects. Click selects or "
                       "unselects one building. Esc ends",
        }

    def IsActive(self):
        from . import select_mode
        return select_mode.active() or _has_models()

    def Activated(self):
        from . import pick_mode, select_mode
        view = _view3d()
        if view is None:
            return
        if pick_mode.active():
            pick_mode.toggle(view)
        select_mode.toggle(view)


class InvertSelection:
    def GetResources(self):
        return {"Pixmap": paths.ICON_INVERT, "MenuText": "Invert selection",
                "ToolTip": "Select everything that is not selected, in all models of the document"}

    def IsActive(self):
        return _has_models()

    def Activated(self):
        from . import details, fc_selection
        try:
            fc_selection.invert_all(FreeCAD.ActiveDocument)
        except details.DetailsError as error:
            FreeCAD.Console.PrintError("openGeoBIM: %s\n" % error)
            return
        FreeCAD.Console.PrintMessage("openGeoBIM: %d city objects selected\n"
                                     % fc_selection.count(FreeCAD.ActiveDocument))


class ClearSelection:
    def GetResources(self):
        return {"Pixmap": paths.ICON_CLEAR, "MenuText": "Clear selection",
                "ToolTip": "Unselect everything"}

    def IsActive(self):
        from . import fc_selection
        return _has_models() and fc_selection.count(FreeCAD.ActiveDocument) > 0

    def Activated(self):
        from . import fc_selection
        fc_selection.clear(FreeCAD.ActiveDocument)


class Collections:
    """Save the selection under a name and recall saved selections."""

    def GetResources(self):
        return {"Pixmap": paths.ICON_COLLECTIONS, "MenuText": "Collections...",
                "ToolTip": "Save the current selection as a named collection, or make a saved "
                           "collection the selection again"}

    def IsActive(self):
        return _has_models()

    def Activated(self):
        from . import collections_dialog
        collections_dialog.show(FreeCAD.ActiveDocument)


def _choose_model(doc, title: str, text: str):
    """A model of the document (set or imported file): the one selected in the tree, the only
    one, or the user's choice from a list (sets first). ``None`` if the user cancels."""
    from PySide import QtWidgets

    from . import fc_selection, sets
    from .links import model_root
    models = sorted(fc_selection.models(doc), key=lambda m: (not sets.is_set(m), m.Label))
    for obj in FreeCADGui.Selection.getSelection():
        root = model_root(obj)
        if root is not None and root.Name in [m.Name for m in models]:
            return root
    if len(models) == 1:
        return models[0]
    label, ok = QtWidgets.QInputDialog.getItem(
        FreeCADGui.getMainWindow(), title, text, [m.Label for m in models], 0, False)
    return next(m for m in models if m.Label == label) if ok else None


class ExportCityGML:
    """Write a set or an imported file to a new CityGML file."""

    def GetResources(self):
        return {
            "Pixmap": paths.ICON_EXPORT,
            "MenuText": "Export CityGML...",
            "ToolTip": "Write a set (or an imported file) to a new CityGML file. The city "
                       "objects are copied unchanged from their files, so the new file has "
                       "the CityGML version of its sources and is independent of them",
        }

    def IsActive(self):
        return _has_models()

    def Activated(self):
        from PySide import QtWidgets

        from . import fc_selection, model_data
        doc = FreeCAD.ActiveDocument
        root = _choose_model(doc, "Export CityGML", "Set or file to export:")
        if root is None:
            return
        count = len(fc_selection.universe(root))
        if count == 0:
            FreeCAD.Console.PrintError("openGeoBIM: %s is empty - nothing to export.\n" % root.Label)
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            FreeCADGui.getMainWindow(),
            "Export %s (%d city objects) as CityGML" % (root.Label, count),
            root.Label.replace(".gml", "") + "_export.gml", "CityGML (*.gml)")
        if not path:
            return
        try:
            report = model_data.export(root, path)
        except (ValueError, model_data.DataError) as error:
            FreeCAD.Console.PrintError("openGeoBIM: %s\n" % error)
            return
        FreeCAD.Console.PrintMessage(
            "openGeoBIM: exported %d city objects as CityGML %s to %s (%.1f MB). Versions and "
            "global appearances of the source files are not part of the export.\n"
            % (report["city_objects"], report["citygml_version"], report["file"],
               report["bytes"] / 1e6))


def _selected_raw_models():
    """Imported files (models in Raw) that are selected in the tree, themselves or by one of
    their objects."""
    from . import sets
    from .links import model_root
    found = []
    for obj in FreeCADGui.Selection.getSelection():
        root = model_root(obj)
        if root is not None and sets.is_raw(root) and root.Name not in [r.Name for r in found]:
            found.append(root)
    return found


class DetachFile:
    """Remove an imported file from the document (the file itself is not touched)."""

    def GetResources(self):
        return {
            "Pixmap": paths.ICON_DETACH,
            "MenuText": "Detach file",
            "ToolTip": "Remove the imported file selected in the tree from the document. The "
                       "file on disk stays; sets that took buildings from it keep working",
        }

    def IsActive(self):
        return bool(FreeCADGui.Selection.getSelection()) and bool(_selected_raw_models())

    def Activated(self):
        from PySide import QtWidgets

        from . import fc_selection, sets
        roots = _selected_raw_models()
        answer = QtWidgets.QMessageBox.question(
            FreeCADGui.getMainWindow(), "Detach file",
            "Remove %s from the document?\n\n%s\nThe files on disk are not touched. Sets "
            "keep the buildings they took." % (
                ", ".join(r.Label for r in roots),
                "".join("%s still shows %d city objects that are in no set.\n"
                        % (r.Label, len(fc_selection.universe(r))) for r in roots)))
        if answer != QtWidgets.QMessageBox.Yes:
            return
        FreeCADGui.Selection.clearSelection()
        for root in roots:
            label = root.Label
            sets.detach(root)
            FreeCAD.Console.PrintMessage("openGeoBIM: %s detached\n" % label)


def _scope_text(doc) -> str:
    from . import sets
    scope = sets.scope(doc)
    return "%d city objects are selected (also those outside the current view):\n    %s" % (
        sum(count for _, count in scope),
        "\n    ".join("%d in %s" % (count, root.Label) for root, count in scope))


def _choose_set(doc, title: str, text: str, exclude=()):
    """A set of the document: the one selected in the tree, the only one, or the user's
    choice from a list. ``None`` if there is none or the user cancels."""
    from PySide import QtWidgets

    from . import sets
    candidates = [s for s in sets.set_models(doc) if s.Name not in [e.Name for e in exclude]]
    if not candidates:
        FreeCAD.Console.PrintError("openGeoBIM: there is no set yet - create one first.\n")
        return None
    for obj in FreeCADGui.Selection.getSelection():
        if obj.Name in [c.Name for c in candidates]:
            return obj
    if len(candidates) == 1:
        return candidates[0]
    label, ok = QtWidgets.QInputDialog.getItem(
        FreeCADGui.getMainWindow(), title, text, [c.Label for c in candidates], 0, False)
    return next(c for c in candidates if c.Label == label) if ok else None


def _run(action, done: str):
    """Run a set operation; show its error message or the result in the report view."""
    from . import details
    try:
        result = action()
    except (ValueError, details.DetailsError) as error:
        FreeCAD.Console.PrintError("openGeoBIM: %s\n" % error)
        return None
    FreeCAD.Console.PrintMessage("openGeoBIM: " + done % result + "\n")
    return result


class CreateSet:
    """Move the selected buildings into a new set."""

    def GetResources(self):
        return {
            "Pixmap": paths.ICON_SET_CREATE,
            "MenuText": "Create set...",
            "ToolTip": "Move the selected buildings into a new set: one flat model, whatever "
                       "files the buildings come from. A building is in one set at most",
        }

    def IsActive(self):
        from . import fc_selection
        return _has_models() and fc_selection.count(FreeCAD.ActiveDocument) > 0

    def Activated(self):
        from PySide import QtWidgets

        from . import sets
        doc = FreeCAD.ActiveDocument
        name, ok = QtWidgets.QInputDialog.getText(
            FreeCADGui.getMainWindow(), "Create set",
            _scope_text(doc) + "\n\nThey move into a new set.\n\nName of the set:")
        if ok:
            _run(lambda: sets.create_set(doc, name).Label, "set \"%s\" created")


class MergeSets:
    """Move the buildings of other sets into one set."""

    def GetResources(self):
        return {
            "Pixmap": paths.ICON_SET_MERGE,
            "MenuText": "Merge sets...",
            "ToolTip": "Move all buildings of other sets into one set; the emptied sets are "
                       "removed. Select the sets in the tree (the first one is kept), or "
                       "choose from a list",
        }

    def IsActive(self):
        from . import sets
        doc = FreeCAD.ActiveDocument
        return doc is not None and len(sets.set_models(doc)) > 1

    def Activated(self):
        from . import sets
        doc = FreeCAD.ActiveDocument
        picked = [o for o in FreeCADGui.Selection.getSelection() if sets.is_set(o)]
        if len(picked) >= 2:
            target, others = picked[0], picked[1:]
        else:
            target = _choose_set(doc, "Merge sets", "Set to keep:")
            if target is None:
                return
            other = _choose_set(doc, "Merge sets", "Set to move into %s:" % target.Label,
                                exclude=[target])
            if other is None:
                return
            others = [other]
        FreeCADGui.Selection.clearSelection()
        label = target.Label
        _run(lambda: sets.merge_sets(doc, target, others), "%d city objects moved into " + label)


class DeleteSet:
    """Remove a set; its buildings go back to their files."""

    def GetResources(self):
        return {
            "Pixmap": paths.ICON_SET_DELETE,
            "MenuText": "Delete set...",
            "ToolTip": "Remove a set. Its buildings move back to their files in Raw (a file "
                       "that was detached is attached again for them)",
        }

    def IsActive(self):
        from . import sets
        doc = FreeCAD.ActiveDocument
        return doc is not None and bool(sets.set_models(doc))

    def Activated(self):
        from PySide import QtWidgets

        from . import fc_selection, sets
        doc = FreeCAD.ActiveDocument
        target = _choose_set(doc, "Delete set", "Set to delete:")
        if target is None:
            return
        label = target.Label
        answer = QtWidgets.QMessageBox.question(
            FreeCADGui.getMainWindow(), "Delete set",
            "Delete the set %s? Its %d city objects move back to their files in Raw."
            % (label, len(fc_selection.universe(target))))
        if answer != QtWidgets.QMessageBox.Yes:
            return
        FreeCADGui.Selection.clearSelection()
        _run(lambda: sets.delete_set(doc, target), "set " + label + " deleted, %d city objects put back")


class AddToSet:
    """Move the selected buildings into an existing set."""

    def GetResources(self):
        return {
            "Pixmap": paths.ICON_SET_ADD,
            "MenuText": "Add selection to set...",
            "ToolTip": "Move the selected buildings into an existing set (from files or from "
                       "other sets)",
        }

    def IsActive(self):
        from . import fc_selection, sets
        doc = FreeCAD.ActiveDocument
        return doc is not None and bool(sets.set_models(doc)) and fc_selection.count(doc) > 0

    def Activated(self):
        from . import sets
        doc = FreeCAD.ActiveDocument
        target = _choose_set(doc, "Add selection to set", _scope_text(doc) + "\n\nMove them into:")
        if target is not None:
            label = target.Label
            _run(lambda: sets.add_selection(doc, target), "%d city objects moved into " + label)


class RemoveFromSet:
    """Move the selected buildings of sets back to their files."""

    def GetResources(self):
        return {
            "Pixmap": paths.ICON_SET_REMOVE,
            "MenuText": "Remove selection from set",
            "ToolTip": "Move the selected buildings of sets back to their files in Raw (a file "
                       "that was detached is attached again for them)",
        }

    def IsActive(self):
        from . import fc_selection, sets
        doc = FreeCAD.ActiveDocument
        return doc is not None and any(fc_selection.selected(s) for s in sets.set_models(doc))

    def Activated(self):
        from . import sets
        doc = FreeCAD.ActiveDocument
        _run(lambda: sets.remove_selection(doc), "%d city objects moved back to their files")


class SetTools:
    """Drop-down: create, merge and delete sets."""

    def GetCommands(self):
        return ("OpenGeoBIM_CreateSet", "OpenGeoBIM_MergeSets", "OpenGeoBIM_DeleteSet")

    def GetDefaultCommand(self):
        return 0

    def GetResources(self):
        return {"Pixmap": paths.ICON_SETS, "MenuText": "Sets", "DropDownMenu": True,
                "Exclusive": False, "ToolTip": "Create, merge and delete sets"}

    def IsActive(self):
        return _has_models()


class EditSet:
    """Drop-down: move buildings into and out of sets."""

    def GetCommands(self):
        return ("OpenGeoBIM_AddToSet", "OpenGeoBIM_RemoveFromSet")

    def GetDefaultCommand(self):
        return 0

    def GetResources(self):
        return {"Pixmap": paths.ICON_SET_EDIT, "MenuText": "Edit set", "DropDownMenu": True,
                "Exclusive": False, "ToolTip": "Add the selection to a set or remove it from its set"}

    def IsActive(self):
        return _has_models()


class LoadDetails:
    """Load the full semantic model of the selected buildings of an overview."""

    def GetResources(self):
        return {
            "Pixmap": ICON_DETAILS,
            "MenuText": "Load details",
            "ToolTip": "Load the selected buildings of an overview as CAD objects with all "
                       "surfaces and attributes. With nothing selected: a pick mode in which "
                       "every click loads one building (Esc ends)",
        }

    def IsActive(self):
        from . import fc_overview, pick_mode
        doc = FreeCAD.ActiveDocument
        return pick_mode.active() or (
            doc is not None and any(fc_overview.is_overview(o) for o in doc.Objects))

    def Activated(self):
        from PySide import QtWidgets

        from . import details, fc_selection, pick_mode, select_mode
        doc = FreeCAD.ActiveDocument
        view = _view3d()
        if view is None:
            return
        if pick_mode.active():
            pick_mode.toggle(view)
            return
        todo = []
        for root in fc_selection.models(doc):
            if details.is_overview_model(root):
                have = set(details.loaded(root))
                ids = [i for i in fc_selection.selected(root) if i not in have]
                if ids:
                    todo.append((root, ids))
        total = sum(len(ids) for _, ids in todo)
        if total == 0:
            if select_mode.active():
                select_mode.toggle(view)
            pick_mode.toggle(view)           # nothing selected: let the user click buildings
            return
        if total > ASK_BEFORE_LOADING:
            answer = QtWidgets.QMessageBox.question(
                FreeCADGui.getMainWindow(), "Load details",
                "Load %d selected city objects as CAD objects? This takes about %d seconds "
                "and memory grows with every object." % (total, max(1, total // 8)))
            if answer != QtWidgets.QMessageBox.Yes:
                return
        created = []
        try:
            for root, ids in todo:
                created += details.load_details(root, ids)
        except details.DetailsError as error:
            FreeCAD.Console.PrintError("openGeoBIM: %s\n" % error)
            return
        FreeCAD.Console.PrintMessage("openGeoBIM: loaded %d city objects with details\n" % len(created))


class ShowVersion:
    """Show one CityGML 3.0 version and hide the others.

    With a version selected in the tree the command shows it directly;
    otherwise it asks which version to show.
    """

    def GetResources(self):
        return {
            "Pixmap": ICON_VERSION,
            "MenuText": "Show version...",
            "ToolTip": "Show one version of a CityGML 3.0 model and hide the others",
        }

    def IsActive(self):
        from . import versions
        doc = FreeCAD.ActiveDocument
        return doc is not None and bool(versions.holders(doc))

    def Activated(self):
        from PySide import QtWidgets

        from . import versions
        doc = FreeCAD.ActiveDocument
        for obj in FreeCADGui.Selection.getSelection():
            holder = versions.holder_of(obj) if "Members" in obj.PropertiesList else None
            if holder is not None:
                versions.show(holder, obj)
                return
        choices = []
        for holder in versions.holders(doc):
            model = holder.getParentGroup()
            prefix = "%s: " % model.Label if model is not None else ""
            choices.append((prefix + "all versions", holder, None))
            choices += [(prefix + v.Label, holder, v) for v in versions.versions_of(holder)]
        label, ok = QtWidgets.QInputDialog.getItem(
            FreeCADGui.getMainWindow(), "Show version", "Version:",
            [c[0] for c in choices], 0, False)
        if ok:
            _, holder, version = next(c for c in choices if c[0] == label)
            versions.show(holder, version)


class CheckReport:
    """Table of what the checks found while importing."""

    def GetResources(self):
        return {
            "Pixmap": ICON_CHECK,
            "MenuText": "Check report...",
            "ToolTip": "Show what the checks found in the imported CityGML models",
        }

    def IsActive(self):
        from .fc_document import CHECK_REPORT_PROPERTY
        doc = FreeCAD.ActiveDocument
        return doc is not None and any(
            CHECK_REPORT_PROPERTY in o.PropertiesList for o in doc.Objects)

    def Activated(self):
        from . import check_dialog
        check_dialog.show(FreeCAD.ActiveDocument)


class OpenSpecification:
    """Open the entry of the CityGML standard for the selected object in the web browser."""

    def GetResources(self):
        return {
            "Pixmap": ICON_SPEC,
            "MenuText": "Open specification",
            "ToolTip": "Open the CityGML standard at the class of the selected object "
                       "(opens docs.ogc.org or portal.ogc.org in the web browser)",
        }

    def IsActive(self):
        from . import links
        selection = FreeCADGui.Selection.getSelection()
        return len(selection) == 1 and links.specification_url(selection[0]) is not None

    def Activated(self):
        from PySide import QtCore, QtGui

        from . import links
        url = links.specification_url(FreeCADGui.Selection.getSelection()[0])
        FreeCAD.Console.PrintMessage("openGeoBIM: opening %s\n" % url)
        QtGui.QDesktopServices.openUrl(QtCore.QUrl(url))


class DataTable:
    """Features and attributes of the imported models as a filterable table."""

    def GetResources(self):
        return {
            "Pixmap": ICON_TABLE,
            "MenuText": "Data table...",
            "ToolTip": "List the features of an imported CityGML model with their attributes; "
                       "filter by type, text, area and check findings",
        }

    def IsActive(self):
        doc = FreeCAD.ActiveDocument
        return doc is not None and any("OriginEasting" in o.PropertiesList for o in doc.Objects)

    def Activated(self):
        from . import table_dialog
        table_dialog.show(FreeCAD.ActiveDocument)


class ImportReport:
    """What the imports of this document read, built and skipped."""

    def GetResources(self):
        return {
            "Pixmap": ICON_REPORT,
            "MenuText": "Import report...",
            "ToolTip": "Show what was read, built and not imported for each CityGML file "
                       "of this document",
        }

    def IsActive(self):
        doc = FreeCAD.ActiveDocument
        return doc is not None and any("ImportReport" in o.PropertiesList for o in doc.Objects)

    def Activated(self):
        from . import report_dialog
        report_dialog.show(FreeCAD.ActiveDocument)


class Help:
    """Open the documentation in the web browser."""

    def GetResources(self):
        return {
            "Pixmap": ICON_HELP,
            "MenuText": "Help",
            "ToolTip": "Open the openGeoBIM documentation (github.com) in the web browser",
        }

    def IsActive(self):
        return True

    def Activated(self):
        from PySide import QtCore, QtGui
        FreeCAD.Console.PrintMessage("openGeoBIM: opening %s\n" % HELP_URL)
        QtGui.QDesktopServices.openUrl(QtCore.QUrl(HELP_URL))


# The workbench is organised in sections. Each section is a toolbar of its own and a block
# of the menu. The selection is the central tool: Details, Transform and the export work
# on what is selected. Sections without commands are planned and appear once they have
# content:
#   Layers    - layer view toggles, level of information
# An entry is (command name, class) or, for a drop-down, (command name, class, members): the
# toolbar shows the drop-down, the menu lists its members.
# Saving and loading documents are FreeCAD's own commands (File menu, standard toolbar);
# the CityGML export will join the File section.
SECTIONS = (
    ("File", (("OpenGeoBIM_ImportCityGML", ImportCityGML),
              ("OpenGeoBIM_ExportCityGML", ExportCityGML),
              ("OpenGeoBIM_DetachFile", DetachFile))),
    ("Layers", ()),
    ("Select", (("OpenGeoBIM_Select", SelectMode),
                ("OpenGeoBIM_InvertSelection", InvertSelection),
                ("OpenGeoBIM_ClearSelection", ClearSelection),
                ("OpenGeoBIM_Collections", Collections))),
    ("Transform", (
        ("OpenGeoBIM_SetTools", SetTools, (("OpenGeoBIM_CreateSet", CreateSet),
                                           ("OpenGeoBIM_MergeSets", MergeSets),
                                           ("OpenGeoBIM_DeleteSet", DeleteSet))),
        ("OpenGeoBIM_EditSet", EditSet, (("OpenGeoBIM_AddToSet", AddToSet),
                                         ("OpenGeoBIM_RemoveFromSet", RemoveFromSet))))),
    ("Details", (("OpenGeoBIM_LoadDetails", LoadDetails),)),
    ("Data", (("OpenGeoBIM_DataTable", DataTable),
              ("OpenGeoBIM_ShowVersion", ShowVersion),
              ("OpenGeoBIM_CheckReport", CheckReport))),
    ("Tools", (("OpenGeoBIM_ImportReport", ImportReport),)),
    ("Help", (("OpenGeoBIM_OpenSpecification", OpenSpecification),
              ("OpenGeoBIM_Help", Help))),
)


def register():
    """Register all commands; returns [(section title, toolbar command names, menu command
    names)] without empty sections."""
    sections = []
    for title, entries in SECTIONS:
        toolbar, menu = [], []
        for entry in entries:
            name, command = entry[0], entry[1]
            members = entry[2] if len(entry) > 2 else ()
            for member_name, member in members:
                FreeCADGui.addCommand(member_name, member())
            FreeCADGui.addCommand(name, command())
            toolbar.append(name)
            menu += [m for m, _ in members] if members else [name]
        if entries:
            sections.append((title, toolbar, menu))
    return sections

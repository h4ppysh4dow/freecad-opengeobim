# SPDX-License-Identifier: LGPL-2.1-or-later
"""GUI commands of the openGeoBIM workbench."""
import FreeCAD
import FreeCADGui

from .paths import (
    HELP_URL, ICON, ICON_CHECK, ICON_DETAILS, ICON_HELP, ICON_REPORT, ICON_SPEC, ICON_TABLE,
    ICON_VERSION)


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


class LoadDetails:
    """Load the full semantic model of buildings picked in an overview."""

    def GetResources(self):
        return {
            "Pixmap": ICON_DETAILS,
            "MenuText": "Load details",
            "ToolTip": "Load buildings of an overview as CAD objects with all surfaces and "
                       "attributes: loads the selected building, or starts a pick mode in "
                       "which every click loads one (Esc ends)",
        }

    def IsActive(self):
        from . import fc_overview, pick_mode
        doc = FreeCAD.ActiveDocument
        return pick_mode.active() or (
            doc is not None and any(fc_overview.is_overview(o) for o in doc.Objects))

    def Activated(self):
        from . import details, pick_mode
        doc = FreeCAD.ActiveDocument
        view = FreeCADGui.ActiveDocument.ActiveView
        if not hasattr(view, "getViewDirection"):
            FreeCAD.Console.PrintError("openGeoBIM: switch to the 3D view first.\n")
            return
        if pick_mode.active():
            pick_mode.toggle(view)
            return
        picked = details.picked_features(FreeCADGui.Selection.getSelectionEx(),
                                         tuple(view.getViewDirection()))
        created = []
        try:
            for root_name, tops in picked.items():
                created += details.load_details(doc.getObject(root_name), tops)
        except details.DetailsError as error:
            FreeCAD.Console.PrintError("openGeoBIM: %s\n" % error)
            return
        if created:
            FreeCADGui.Selection.clearSelection()
            for obj in created:
                FreeCADGui.Selection.addSelection(obj)
            FreeCAD.Console.PrintMessage("openGeoBIM: loaded %s\n" % ", ".join(o.Label for o in created))
        else:
            pick_mode.toggle(view)           # nothing usable selected: let the user click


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
# of the menu. Sections without commands are planned and appear once they have content:
#   Layers    - layer view toggles, level of information
#   Transform - merge tiles, export parts
# Saving and loading documents are FreeCAD's own commands (File menu, standard toolbar);
# the CityGML export will join the File section.
SECTIONS = (
    ("File", (("OpenGeoBIM_ImportCityGML", ImportCityGML),)),
    ("Layers", ()),
    ("Transform", ()),
    ("Details", (("OpenGeoBIM_LoadDetails", LoadDetails),)),
    ("Data", (("OpenGeoBIM_DataTable", DataTable),
              ("OpenGeoBIM_ShowVersion", ShowVersion),
              ("OpenGeoBIM_CheckReport", CheckReport))),
    ("Tools", (("OpenGeoBIM_ImportReport", ImportReport),)),
    ("Help", (("OpenGeoBIM_OpenSpecification", OpenSpecification),
              ("OpenGeoBIM_Help", Help))),
)


def register():
    """Register all commands; returns [(section title, [command names])] without empty sections."""
    sections = []
    for title, commands in SECTIONS:
        for name, command in commands:
            FreeCADGui.addCommand(name, command())
        if commands:
            sections.append((title, [name for name, _ in commands]))
    return sections

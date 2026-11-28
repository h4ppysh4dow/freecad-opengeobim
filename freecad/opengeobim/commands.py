# SPDX-License-Identifier: LGPL-2.1-or-later
"""GUI commands of the openGeoBIM workbench."""
import FreeCAD
import FreeCADGui

from .paths import ICON, ICON_VERSION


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
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            FreeCADGui.getMainWindow(), "Import CityGML", "",
            "CityGML (*.gml *.xml);;All files (*)")
        if not path:
            return
        doc = FreeCAD.ActiveDocument
        if doc is None:
            importer.open(path)
        else:
            importer.insert(path, doc.Name)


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


def register():
    FreeCADGui.addCommand("OpenGeoBIM_ImportCityGML", ImportCityGML())
    FreeCADGui.addCommand("OpenGeoBIM_ShowVersion", ShowVersion())
    return ["OpenGeoBIM_ImportCityGML", "OpenGeoBIM_ShowVersion"]

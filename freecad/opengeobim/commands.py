# SPDX-License-Identifier: LGPL-2.1-or-later
"""GUI commands of the openGeoBIM workbench."""
import FreeCAD
import FreeCADGui

from .paths import ICON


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


def register():
    FreeCADGui.addCommand("OpenGeoBIM_ImportCityGML", ImportCityGML())
    return ["OpenGeoBIM_ImportCityGML"]

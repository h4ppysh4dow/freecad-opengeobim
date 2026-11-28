# SPDX-License-Identifier: LGPL-2.1-or-later
"""Workbench registration (runs at FreeCAD GUI start-up; keep it light)."""
import FreeCADGui

from .paths import ICON


class OpenGeoBIMWorkbench(FreeCADGui.Workbench):
    MenuText = "openGeoBIM"
    ToolTip = "Import and inspect CityGML 1.0, 2.0 and 3.0 city models"
    Icon = ICON

    def Initialize(self):
        from . import commands
        menu = []
        for title, toolbar, items in commands.register():
            self.appendToolbar("openGeoBIM " + title, toolbar)
            menu += (["Separator"] if menu else []) + items
        self.appendMenu("openGeoBIM", menu)

    def GetClassName(self):
        return "Gui::PythonWorkbench"


FreeCADGui.addWorkbench(OpenGeoBIMWorkbench())

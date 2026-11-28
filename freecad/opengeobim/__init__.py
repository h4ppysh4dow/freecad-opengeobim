# SPDX-License-Identifier: LGPL-2.1-or-later
"""openGeoBIM - CityGML 1.0/2.0/3.0 import for FreeCAD.

Runs at FreeCAD start-up, also without GUI: only registers the file type.
The importer itself is loaded when a file is opened.
"""
import FreeCAD

__version__ = "0.1.0"

FreeCAD.addImportType("CityGML (*.gml)", "freecad.opengeobim.importer")

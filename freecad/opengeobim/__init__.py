# SPDX-License-Identifier: LGPL-2.1-or-later
"""openGeoBIM - CityGML 1.0/2.0/3.0 import for FreeCAD.

Runs at FreeCAD start-up, also without GUI: only registers the file type.
The importer itself is loaded when a file is opened.

The subpackage ``citygml`` (reader, neutral model, inspector) needs only the
standard library and is usable without FreeCAD, for example in scripts:
``from freecad.opengeobim import citygml``.
"""
__version__ = "0.1.0"

try:
    import FreeCAD
except ImportError:                      # used as a plain Python library
    FreeCAD = None

if FreeCAD is not None:
    FreeCAD.addImportType("CityGML (*.gml)", "freecad.opengeobim.importer")

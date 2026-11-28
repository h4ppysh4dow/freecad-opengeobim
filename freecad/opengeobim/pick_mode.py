# SPDX-License-Identifier: LGPL-2.1-or-later
"""Pick mode: every click on a building in an overview loads its details.

The ordinary selection keeps only one picked point per mesh, so several
buildings of the same overview cannot be collected by Ctrl+click. In pick mode
each left click is handled on its own; Esc (or the command again) ends it.
"""
from __future__ import annotations

from typing import Optional

import FreeCAD
import FreeCADGui

from . import details, fc_overview
from .links import model_root

_active: Optional["DetailPicker"] = None


class DetailPicker:
    def __init__(self, view) -> None:
        self.view = view
        self.loaded = 0
        self._callback = view.addEventCallback("SoEvent", self.event)
        self._say("Click buildings to load their details. Esc ends.")

    @staticmethod
    def _say(text: str) -> None:
        FreeCAD.Console.PrintMessage("openGeoBIM: %s\n" % text)
        try:
            FreeCADGui.getMainWindow().statusBar().showMessage("openGeoBIM: " + text, 10000)
        except Exception:                    # no status bar (unusual window setups)
            pass

    def event(self, info) -> None:
        kind = info.get("Type")
        if kind == "SoKeyboardEvent" and info.get("Key") == "ESCAPE":
            self.stop()
        elif kind == "SoMouseButtonEvent" and info.get("Button") == "BUTTON1" \
                and info.get("State") == "DOWN":
            self.pick(tuple(info["Position"]))

    def pick(self, position) -> Optional[object]:
        """Load the building under the pixel ``position``; returns its feature group."""
        hit = self.view.getObjectInfo(position)
        if not hit:
            return None
        doc = FreeCAD.getDocument(hit["Document"])
        obj = doc.getObject(hit["Object"])
        if obj is None or not fc_overview.is_overview(obj):
            return None
        root = model_root(obj)
        gml_id = fc_overview.feature_at_point(obj, (hit["x"], hit["y"], hit["z"]),
                                              tuple(self.view.getViewDirection()))
        if root is None or gml_id is None:
            return None
        try:
            created = details.load_details(root, [gml_id])
        except details.DetailsError as error:
            FreeCAD.Console.PrintError("openGeoBIM: %s\n" % error)
            self.stop()
            return None
        if not created:
            return None
        self.loaded += 1
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(created[0])
        self._say("loaded %s" % created[0].Label)
        return created[0]

    def stop(self) -> None:
        global _active
        if self._callback is not None:
            self.view.removeEventCallback("SoEvent", self._callback)
            self._callback = None
            self._say("pick mode ended, %d city objects loaded" % self.loaded)
        if _active is self:
            _active = None


def active() -> bool:
    return _active is not None


def toggle(view) -> Optional[DetailPicker]:
    """Start pick mode in ``view``, or end it if it is running."""
    global _active
    if _active is not None:
        _active.stop()
        return None
    _active = DetailPicker(view)
    return _active

# SPDX-License-Identifier: LGPL-2.1-or-later
"""Select mode: drag an area or click single buildings in the 3D view.

* drag with the left button: add everything in the rectangle to the selection
* Shift + drag: remove everything in the rectangle
* click: select or unselect the building under the cursor
* Esc, or the command again: end

The mode looks straight down (top view), so the dragged rectangle is an area
on the map. While it runs, the navigation style is switched to "CAD", in which
dragging with the left button does not move the camera.
"""
from __future__ import annotations

from typing import Optional, Tuple

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

from . import fc_overview, fc_selection
from .links import model_root

CLICK_PIXELS = 4                      # a shorter drag is a click
CAD_NAVIGATION = "Gui::CADNavigationStyle"
VIEW_PARAMETERS = "User parameter:BaseApp/Preferences/View"

_active: Optional["AreaSelector"] = None


class AreaSelector:
    def __init__(self, view, inside_only: bool = False) -> None:
        self.view = view
        self.inside_only = inside_only
        self.start: Optional[Tuple[int, int]] = None
        self.band: Optional[QtWidgets.QRubberBand] = None
        self._navigation = view.getNavigationType()
        if self._navigation != CAD_NAVIGATION:
            view.setNavigationType(CAD_NAVIGATION)
        params = FreeCAD.ParamGet(VIEW_PARAMETERS)
        animated = params.GetBool("UseNavigationAnimations", True)
        params.SetBool("UseNavigationAnimations", False)
        try:
            view.viewTop()                # keeps the current zoom
        finally:
            params.SetBool("UseNavigationAnimations", animated)
        self._callback = view.addEventCallback("SoEvent", self.event)
        self._say("Drag an area to select, Shift+drag to unselect, click single buildings. "
                  "Esc ends.")

    # ---- feedback

    def _say(self, text: str) -> None:
        FreeCAD.Console.PrintMessage("openGeoBIM: %s\n" % text)
        try:
            FreeCADGui.getMainWindow().statusBar().showMessage("openGeoBIM: " + text, 15000)
        except Exception:
            pass

    def _report(self) -> None:
        doc = self._document()
        if doc is not None:
            self._say("%d city objects selected" % fc_selection.count(doc))

    def _document(self):
        try:
            return self.view.getViewer().getDocument().Document
        except Exception:
            return FreeCAD.ActiveDocument

    def _widget(self):
        """The Qt widget of the 3D view (parent of the rubber band), or ``None``."""
        try:
            return self.view.graphicsView()
        except Exception:
            return None

    def _show_band(self, position) -> None:
        if self.start is None:
            return
        if self.band is None:
            parent = self._widget()
            if parent is None:
                return                    # selecting works without the visual rectangle
            self.band = QtWidgets.QRubberBand(QtWidgets.QRubberBand.Rectangle, parent)
        parent = self.band.parentWidget()
        # Event positions are device pixels with the origin at the bottom left; Qt widgets
        # use logical pixels from the top left (they differ on scaled displays).
        width, height = self.view.getSize()
        fx = parent.width() / float(width or 1)
        fy = parent.height() / float(height or 1)
        a = QtCore.QPoint(int(self.start[0] * fx), int((height - 1 - self.start[1]) * fy))
        b = QtCore.QPoint(int(position[0] * fx), int((height - 1 - position[1]) * fy))
        self.band.setGeometry(QtCore.QRect(a, b).normalized())
        self.band.show()

    def _hide_band(self) -> None:
        if self.band is not None:
            self.band.hide()

    # ---- events

    def event(self, info) -> None:
        kind = info.get("Type")
        if kind == "SoKeyboardEvent" and info.get("Key") == "ESCAPE":
            self.stop()
        elif kind == "SoLocation2Event":
            self._show_band(tuple(info["Position"]))
        elif kind == "SoMouseButtonEvent" and info.get("Button") == "BUTTON1":
            position = tuple(info["Position"])
            if info.get("State") == "DOWN":
                self.start = position
            elif info.get("State") == "UP" and self.start is not None:
                start, self.start = self.start, None
                self._hide_band()
                remove = bool(info.get("ShiftDown"))
                if abs(position[0] - start[0]) <= CLICK_PIXELS and abs(position[1] - start[1]) <= CLICK_PIXELS:
                    self.click(position)
                else:
                    self.area(start, position, remove)

    def click(self, position) -> Optional[str]:
        """Select or unselect the building under the pixel ``position``."""
        hit = self.view.getObjectInfo(position)
        if not hit:
            return None
        obj = FreeCAD.getDocument(hit["Document"]).getObject(hit["Object"])
        if obj is None:
            return None
        root = model_root(obj)
        if root is None:
            return None
        if fc_overview.is_overview(obj):
            gml_id = fc_overview.feature_at_point(obj, (hit["x"], hit["y"], hit["z"]),
                                                  tuple(self.view.getViewDirection()))
        else:
            gml_id = _top_of_detail(obj)
        if gml_id is None:
            return None
        fc_selection.select(root, [gml_id], fc_selection.TOGGLE)
        self._report()
        return gml_id

    def area(self, start, end, remove: bool = False) -> int:
        """Select (or with ``remove`` unselect) what lies in the dragged rectangle."""
        doc = self._document()
        if doc is None:
            return 0
        p1, p2 = self.view.getPoint(start[0], start[1]), self.view.getPoint(end[0], end[1])
        hits = 0
        for root in fc_selection.models(doc):
            bbox = fc_selection.world_bbox(root, p1, p2)
            hits += fc_selection.select_area_in_model(
                root, bbox, fc_selection.REMOVE if remove else fc_selection.ADD, self.inside_only)
        self._report()
        return hits

    def stop(self) -> None:
        global _active
        if self._callback is not None:
            self.view.removeEventCallback("SoEvent", self._callback)
            self._callback = None
            self._hide_band()
            if self._navigation != CAD_NAVIGATION:
                self.view.setNavigationType(self._navigation)
            self._say("select mode ended")
        if _active is self:
            _active = None


def _top_of_detail(obj) -> Optional[str]:
    """gml:id of the top-level city object a loaded detail object belongs to."""
    from .details import DETAILS_MARKER
    current, top = obj, None
    while current is not None:
        if "FeatureType" in current.PropertiesList:
            top = current.GmlId
        parent = current.getParentGroup()
        if parent is None or DETAILS_MARKER in parent.PropertiesList \
                or "OriginEasting" in parent.PropertiesList:
            return top
        current = parent
    return top


def active() -> bool:
    return _active is not None


def toggle(view, inside_only: bool = False) -> Optional[AreaSelector]:
    """Start select mode in ``view``, or end it if it is running."""
    global _active
    if _active is not None:
        _active.stop()
        return None
    _active = AreaSelector(view, inside_only)
    return _active

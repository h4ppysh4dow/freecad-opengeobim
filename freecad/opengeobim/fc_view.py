# SPDX-License-Identifier: LGPL-2.1-or-later
"""Appearance of imported objects (only with a running GUI)."""
from __future__ import annotations

import FreeCAD

from .scene import ShapeNode

# semantic type -> ((r, g, b), transparency in percent)
STYLE = {
    "RoofSurface": ((0.80, 0.25, 0.20), 0),
    "WallSurface": ((0.85, 0.85, 0.80), 0),
    "GroundSurface": ((0.45, 0.40, 0.35), 0),
    "OuterFloorSurface": ((0.60, 0.55, 0.45), 0),
    "OuterCeilingSurface": ((0.70, 0.70, 0.60), 0),
    "FloorSurface": ((0.65, 0.55, 0.40), 0),
    "CeilingSurface": ((0.90, 0.90, 0.85), 0),
    "InteriorWallSurface": ((0.95, 0.93, 0.85), 0),
    "ClosureSurface": ((0.60, 0.60, 0.60), 80),
    "WindowSurface": ((0.40, 0.65, 0.90), 60),
    "DoorSurface": ((0.55, 0.35, 0.20), 0),
}
DEFAULT_SURFACE = ((0.70, 0.70, 0.70), 0)
DEFAULT_GEOMETRY = ((0.75, 0.75, 0.70), 0)
ENCLOSING_TRANSPARENCY = 75             # shells around rooms and other interior features
EDGE_SHADE = 0.55                       # outline = darker shade of the face colour


def style(obj, node: ShapeNode) -> None:
    if not FreeCAD.GuiUp:
        return
    view = obj.ViewObject
    if view is None:
        return
    color, transparency = STYLE.get(
        node.semantic_type, DEFAULT_SURFACE if node.role == "surface" else DEFAULT_GEOMETRY)
    view.ShapeColor = color
    view.Transparency = max(transparency, ENCLOSING_TRANSPARENCY) if node.encloses else transparency
    # Black outlines turn a whole city tile black when zoomed out.
    view.LineColor = tuple(c * EDGE_SHADE for c in color)
    view.LineWidth = 1.0


def style_overview(obj, semantic_type: str) -> None:
    """Colour of an overview mesh; meshes are drawn without edges."""
    if not FreeCAD.GuiUp or obj.ViewObject is None:
        return
    color, transparency = STYLE.get(semantic_type, DEFAULT_SURFACE)
    view = obj.ViewObject
    view.ShapeColor = color
    view.Transparency = transparency
    view.DisplayMode = "Shaded"
    view.Lighting = "Two side"              # polygon orientation varies in real data


def base_color(obj):
    """Colour of an imported shape object by its CityGML class, as at import."""
    props = obj.PropertiesList
    if "SurfaceType" in props:
        return STYLE.get(obj.SurfaceType.rpartition(":")[2], DEFAULT_SURFACE)[0]
    return DEFAULT_GEOMETRY[0]


def tint(obj, color=None) -> None:
    """Draw a shape object in ``color``, or in its own colour again if ``color`` is None."""
    if not FreeCAD.GuiUp or obj.ViewObject is None:
        return
    shade = tuple(color) if color is not None else base_color(obj)
    obj.ViewObject.ShapeColor = shade
    obj.ViewObject.LineColor = tuple(c * EDGE_SHADE for c in shade)

# SPDX-License-Identifier: LGPL-2.1-or-later
"""Pure helpers of the data table (the dialog itself needs the FreeCAD GUI)."""
import sys
import types

import pytest


@pytest.fixture
def table(monkeypatch):
    gui = types.ModuleType("FreeCADGui")
    pyside = types.ModuleType("PySide")
    qtcore, qtwidgets = types.ModuleType("PySide.QtCore"), types.ModuleType("PySide.QtWidgets")

    class Anything:
        def __getattr__(self, name):
            return Anything()
    qtcore.Qt = Anything()
    for name in ("QDialog", "QTableWidgetItem"):
        setattr(qtwidgets, name, type(name, (), {}))
    pyside.QtCore, pyside.QtWidgets = qtcore, qtwidgets
    part, mesh = types.ModuleType("Part"), types.ModuleType("Mesh")
    for name, module in (("FreeCADGui", gui), ("PySide", pyside), ("PySide.QtCore", qtcore),
                         ("PySide.QtWidgets", qtwidgets), ("Part", part), ("Mesh", mesh)):
        monkeypatch.setitem(sys.modules, name, module)
    import FreeCAD
    monkeypatch.setattr(FreeCAD, "Vector", object, raising=False)
    monkeypatch.setattr(FreeCAD, "GuiUp", False, raising=False)
    for name in [m for m in sys.modules if m.startswith("freecad.opengeobim.") and
                 m.rsplit(".", 1)[-1] in ("table_dialog", "details", "fc_overview", "fc_document",
                                          "fc_shapes", "fc_view", "links")]:
        monkeypatch.delitem(sys.modules, name)
    from freecad.opengeobim import table_dialog
    return table_dialog


def test_parse_area(table):
    assert table.parse_area("") is None and table.parse_area("   ") is None
    assert table.parse_area("642500 5357000 642510 5357008") == (642500.0, 5357000.0, 642510.0, 5357008.0)
    assert table.parse_area("10, 20; 0 5") == (0.0, 5.0, 10.0, 20.0)      # corners in any order
    for bad in ("1 2 3", "a b c d", "1 2 3 4 5"):
        with pytest.raises(ValueError, match="four numbers"):
            table.parse_area(bad)


def test_flatten_and_text(table):
    row = {"data": {"attributes": {"measuredHeight": 11.5, "function": ["a", "b"]},
                    "uoms": {"measuredHeight": "m"},
                    "generic": {"Flaeche": {"value": 15.386, "type": "double", "uom": "m2"},
                                "Methode": {"value": 2000, "type": "int"}}}}
    assert table.flatten(row) == {"measuredHeight [m]": 11.5, "function": ["a", "b"],
                                  "Flaeche [m2] (generic)": 15.386, "Methode (generic)": 2000}
    assert table.flatten({"data": {}}) == {}
    assert [table.text_of(v) for v in (None, True, 2.50, ["a", 1], "x")] == ["", "yes", "2.5", "a, 1", "x"]

# SPDX-License-Identifier: LGPL-2.1-or-later
"""Data table: the features of an imported model with their attributes, from the index.

The table works the same for models imported as CAD objects and for overviews,
because it reads the index of the source file, not the document objects. It is
also the filter: by type, text, area and check findings. A double-click shows
the feature in the model; in an overview its details are loaded first.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

from . import details

MAX_ROWS = 5000
ASK_BEFORE_LOADING = 200
FIXED = ("gml:id", "Type", "Name", "LoD", "Surfaces", "Findings")
ALL_TYPES = "All types"


def models(doc) -> List[object]:
    return [o for o in doc.Objects if "OriginEasting" in o.PropertiesList]


def model_label(root) -> str:
    """Label of a model for lists (models of a set carry the set's name in their label)."""
    return root.Label


def flatten(row: Dict[str, Any]) -> Dict[str, Any]:
    """Attribute columns of an index row: thematic attributes by name, generic ones marked."""
    out: Dict[str, Any] = {}
    data = row["data"]
    uoms = data.get("uoms", {})
    for key, value in data.get("attributes", {}).items():
        out[key if key not in uoms else "%s [%s]" % (key, uoms[key])] = value
    for key, entry in data.get("generic", {}).items():
        label = "%s (generic)" % key if "uom" not in entry else "%s [%s] (generic)" % (key, entry["uom"])
        out[label] = entry["value"]
    return out


def parse_area(text: str) -> Optional[Tuple[float, float, float, float]]:
    """"xmin ymin xmax ymax" (separated by spaces, commas or semicolons) or ``None`` if empty.

    Raises ``ValueError`` with a message for the user if the text is not an area."""
    parts = text.replace(",", " ").replace(";", " ").split()
    if not parts:
        return None
    if len(parts) != 4:
        raise ValueError("An area needs four numbers: x min, y min, x max, y max.")
    try:
        x0, y0, x1, y1 = (float(p) for p in parts)
    except ValueError:
        raise ValueError("An area needs four numbers: x min, y min, x max, y max.")
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


def text_of(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return "%g" % value
    if isinstance(value, (list, tuple)):
        return ", ".join(text_of(v) for v in value)
    return str(value)


class _SortItem(QtWidgets.QTableWidgetItem):
    """Sorts numbers as numbers."""

    def __lt__(self, other):
        a, b = self.data(QtCore.Qt.UserRole), other.data(QtCore.Qt.UserRole)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return a < b
        return self.text() < other.text()


class DataTableDialog(QtWidgets.QDialog):
    def __init__(self, doc, parent=None) -> None:
        super().__init__(parent)
        self.doc_name = doc.Name
        self.setWindowTitle("openGeoBIM data table - %s" % doc.Label)
        self.resize(1100, 600)
        self.rows: List[Dict[str, Any]] = []

        self.model_box = QtWidgets.QComboBox()
        for root in models(doc):
            self.model_box.addItem(model_label(root), root.Name)
        self.type_box = QtWidgets.QComboBox()
        self.text_edit = QtWidgets.QLineEdit()
        self.text_edit.setPlaceholderText("text in id, name or attributes")
        self.area_edit = QtWidgets.QLineEdit()
        self.findings_box = QtWidgets.QCheckBox("only with check findings")
        self.top_box = QtWidgets.QCheckBox("only top-level objects")
        apply_button = QtWidgets.QPushButton("Apply")
        self.select_button = QtWidgets.QPushButton("Select listed")
        self.add_button = QtWidgets.QPushButton("Add listed to selection")
        self.remove_button = QtWidgets.QPushButton("Remove listed from selection")
        self.load_button = QtWidgets.QPushButton("Load details of listed objects")
        self.status = QtWidgets.QLabel()
        self.status.setWordWrap(True)
        self.table = QtWidgets.QTableWidget(0, len(FIXED))
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSortingEnabled(True)

        form = QtWidgets.QGridLayout()
        form.addWidget(QtWidgets.QLabel("Model"), 0, 0)
        form.addWidget(self.model_box, 0, 1)
        form.addWidget(QtWidgets.QLabel("Type"), 0, 2)
        form.addWidget(self.type_box, 0, 3)
        form.addWidget(QtWidgets.QLabel("Text"), 1, 0)
        form.addWidget(self.text_edit, 1, 1)
        form.addWidget(QtWidgets.QLabel("Area"), 1, 2)
        form.addWidget(self.area_edit, 1, 3)
        form.addWidget(self.top_box, 2, 1)
        form.addWidget(self.findings_box, 2, 3)
        form.setColumnStretch(1, 1)
        form.setColumnStretch(3, 1)
        buttons = QtWidgets.QHBoxLayout()
        buttons.addWidget(apply_button)
        buttons.addWidget(self.select_button)
        buttons.addWidget(self.add_button)
        buttons.addWidget(self.remove_button)
        buttons.addWidget(self.load_button)
        buttons.addStretch(1)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(form)
        layout.addLayout(buttons)
        layout.addWidget(self.status)
        layout.addWidget(self.table)
        layout.addWidget(QtWidgets.QLabel("Double-click a row to show the feature in the model."))

        apply_button.clicked.connect(self.refresh)
        self.text_edit.returnPressed.connect(self.refresh)
        self.area_edit.returnPressed.connect(self.refresh)
        self.model_box.currentIndexChanged.connect(self._model_changed)
        self.load_button.clicked.connect(self.load_listed)
        self.select_button.clicked.connect(lambda: self.select_listed("replace"))
        self.add_button.clicked.connect(lambda: self.select_listed("add"))
        self.remove_button.clicked.connect(lambda: self.select_listed("remove"))
        self.table.itemDoubleClicked.connect(self._show)
        self._model_changed()

    # ---- helpers

    def root(self):
        try:
            return FreeCAD.getDocument(self.doc_name).getObject(self.model_box.currentData())
        except NameError:
            return None

    def _fail(self, message: str) -> None:
        self.status.setText(message)
        FreeCAD.Console.PrintError("openGeoBIM: %s\n" % message)

    def filters(self) -> Dict[str, Any]:
        return {
            "type_name": self.type_box.currentData(),
            "top_level_only": self.top_box.isChecked(),
            "bbox": parse_area(self.area_edit.text()),
            "text": self.text_edit.text().strip() or None,
            "with_findings": self.findings_box.isChecked(),
        }

    # ---- filling

    def _model_changed(self) -> None:
        root = self.root()
        self.type_box.clear()
        self.type_box.addItem(ALL_TYPES, None)
        if root is None:
            return
        try:
            index = details.open_index(root)
        except details.DetailsError as error:
            self._fail(str(error))
            return
        try:
            for type_name, n in index.types().items():
                self.type_box.addItem(type_name if details.members(root) is not None
                                      else "%s (%d)" % (type_name, n), type_name)
            src = index.source
            if src["xmin"] is not None:
                self.area_edit.setPlaceholderText(
                    "x min, y min, x max, y max - file extent: %.0f %.0f %.0f %.0f"
                    % (src["xmin"], src["ymin"], src["xmax"], src["ymax"]))
        finally:
            index.close()
        self.load_button.setEnabled(details.is_overview_model(root))
        self.refresh()

    def refresh(self) -> None:
        root = self.root()
        if root is None:
            return
        try:
            filters = self.filters()
            index = details.open_index(root)
        except (ValueError, details.DetailsError) as error:
            self._fail(str(error))
            return
        try:
            self.rows, total = details.model_features(root, index, limit=MAX_ROWS, **filters)
        finally:
            index.close()
        flat = [flatten(r) for r in self.rows]
        extra = sorted({key for f in flat for key in f})
        self.table.setSortingEnabled(False)
        self.table.clear()
        self.table.setColumnCount(len(FIXED) + len(extra))
        self.table.setHorizontalHeaderLabels(list(FIXED) + extra)
        self.table.setRowCount(len(self.rows))
        for i, (row, attrs) in enumerate(zip(self.rows, flat)):
            values = [row["gml_id"], row["type"], row["name"], row["lod"], row["surfaces"],
                      row["findings"]] + [attrs.get(key) for key in extra]
            for column, value in enumerate(values):
                item = _SortItem(text_of(value))
                item.setData(QtCore.Qt.UserRole, value if isinstance(value, (int, float))
                             and not isinstance(value, bool) else None)
                item.setData(QtCore.Qt.UserRole + 1, i)
                self.table.setItem(i, column, item)
        self.table.setSortingEnabled(True)
        self.table.resizeColumnsToContents()
        note = "%d features" % total
        if total > len(self.rows):
            note += "; the table shows the first %d - narrow the filter to see the rest" % len(self.rows)
        self.status.setText(note)

    # ---- actions

    def _show(self, item) -> None:
        root = self.root()
        row = self.rows[item.data(QtCore.Qt.UserRole + 1)]
        if root is None:
            return
        try:
            obj = details.show_feature(root, row["gml_id"], row["top"])
        except details.DetailsError as error:
            self._fail(str(error))
            return
        if obj is None:
            self.status.setText("%s has no object in the model." % row["gml_id"])
            return
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(obj)
        FreeCADGui.SendMsgToActiveView("ViewSelection")

    def listed_tops(self) -> List[str]:
        """Top-level city objects of everything the filter lists (not only the shown rows)."""
        root = self.root()
        with details.open_index(root) as index:
            rows, _ = details.model_features(root, index, **self.filters())
        return list(dict.fromkeys(r["top"] for r in rows))

    def select_listed(self, mode: str) -> None:
        from . import fc_selection
        root = self.root()
        if root is None:
            return
        try:
            now = fc_selection.select(root, self.listed_tops(), mode)
        except (ValueError, details.DetailsError) as error:
            self._fail(str(error))
            return
        self.status.setText("%d city objects of this model are selected." % len(now))

    def load_listed(self) -> None:
        root = self.root()
        if root is None:
            return
        tops = list(dict.fromkeys(r["top"] for r in self.rows))
        todo = [t for t in tops if t not in set(details.loaded(root))]
        if len(todo) > ASK_BEFORE_LOADING:
            answer = QtWidgets.QMessageBox.question(
                self, "Load details",
                "Load %d city objects as CAD objects? This takes about %d seconds and "
                "memory grows with every object." % (len(todo), max(1, len(todo) // 8)))
            if answer != QtWidgets.QMessageBox.Yes:
                return
        try:
            created = details.load_details(root, todo)
        except details.DetailsError as error:
            self._fail(str(error))
            return
        self.status.setText("%d city objects loaded with details." % len(created))


def show(doc) -> DataTableDialog:
    dialog = DataTableDialog(doc, FreeCADGui.getMainWindow())
    dialog.setAttribute(QtCore.Qt.WA_DeleteOnClose)
    dialog.show()
    return dialog

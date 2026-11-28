# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check report: the findings of all imported models of a document as a table."""
from __future__ import annotations

import json
from typing import List, Tuple

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

from .citygml.checks import RULES
from .fc_document import CHECK_REPORT_PROPERTY

ALL_RULES = "All rules"
COLUMNS = ("Severity", "Rule", "Feature", "Finding")


def reports(doc) -> List[Tuple[object, dict]]:
    """(root group, check report) for every imported model of ``doc``."""
    return [(o, json.loads(getattr(o, CHECK_REPORT_PROPERTY)))
            for o in doc.Objects if CHECK_REPORT_PROPERTY in o.PropertiesList]


def object_for(doc, gml_id: str):
    """Feature object with this gml:id (the first one if several models contain it)."""
    for obj in doc.Objects:
        if getattr(obj, "GmlId", None) == gml_id and "FeatureType" in obj.PropertiesList:
            return obj
    return None


class CheckReportDialog(QtWidgets.QDialog):
    def __init__(self, doc, parent=None) -> None:
        super().__init__(parent)
        self.doc_name = doc.Name
        self.setWindowTitle("openGeoBIM check report - %s" % doc.Label)
        self.resize(900, 500)
        self.rows = []
        counts, stored, total = {}, 0, 0
        for root, report in reports(doc):
            for rule, n in report["counts"].items():
                counts[rule] = counts.get(rule, 0) + n
                total += n
            stored += report["stored"]
            self.rows += [row + [root.Label] for row in report["findings"]]

        self.summary = QtWidgets.QLabel(self._summary(counts, stored, total))
        self.summary.setWordWrap(True)
        self.filter = QtWidgets.QComboBox()
        self.filter.addItem(ALL_RULES)
        for rule in sorted(counts):
            self.filter.addItem("%s (%d)" % (RULES[rule].title, counts[rule]), rule)
        self.filter.currentIndexChanged.connect(self._fill)
        self.table = QtWidgets.QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(list(COLUMNS))
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemDoubleClicked.connect(self._select)
        hint = QtWidgets.QLabel("Double-click a row to select the feature in the model.")

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self.summary)
        layout.addWidget(self.filter)
        layout.addWidget(self.table)
        layout.addWidget(hint)
        self._fill()

    @staticmethod
    def _summary(counts, stored, total) -> str:
        if not total:
            return "The checks found nothing."
        errors = sum(n for rule, n in counts.items() if RULES[rule].severity == "error")
        text = "%d findings: %d errors, %d warnings." % (total, errors, total - errors)
        if stored < total:
            text += " The table shows the first %d; every feature lists its own findings " \
                    "in the property CheckFindings." % stored
        return text

    def _fill(self) -> None:
        wanted = self.filter.currentData()
        rows = [r for r in self.rows if wanted is None or r[0] == wanted]
        self.table.setRowCount(len(rows))
        for i, (rule, feature_id, _object_id, message, _value, _model) in enumerate(rows):
            info = RULES[rule]
            for column, text in enumerate((info.severity, info.title, feature_id, message)):
                item = QtWidgets.QTableWidgetItem(text)
                item.setToolTip(info.explanation)
                item.setData(QtCore.Qt.UserRole, feature_id)
                self.table.setItem(i, column, item)
        self.table.resizeColumnsToContents()

    def _select(self, item) -> None:
        try:
            doc = FreeCAD.getDocument(self.doc_name)
        except NameError:
            return
        obj = object_for(doc, item.data(QtCore.Qt.UserRole))
        if obj is None:
            return
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(obj)
        FreeCADGui.SendMsgToActiveView("ViewSelection")


def show(doc) -> CheckReportDialog:
    dialog = CheckReportDialog(doc, FreeCADGui.getMainWindow())
    dialog.setAttribute(QtCore.Qt.WA_DeleteOnClose)
    dialog.show()                            # not modal: the model stays usable
    return dialog

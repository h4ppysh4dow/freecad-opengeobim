# SPDX-License-Identifier: LGPL-2.1-or-later
"""Collections: named selections that are saved with the document."""
from __future__ import annotations

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

from . import details, fc_selection


class CollectionsDialog(QtWidgets.QDialog):
    def __init__(self, doc, parent=None) -> None:
        super().__init__(parent)
        self.doc_name = doc.Name
        self.setWindowTitle("openGeoBIM collections - %s" % doc.Label)
        self.resize(460, 380)
        self.list = QtWidgets.QListWidget()
        self.name = QtWidgets.QLineEdit()
        self.name.setPlaceholderText("name for the current selection")
        self.status = QtWidgets.QLabel()
        self.status.setWordWrap(True)
        save = QtWidgets.QPushButton("Save selection")
        use = QtWidgets.QPushButton("Select")
        add = QtWidgets.QPushButton("Add to selection")
        remove = QtWidgets.QPushButton("Remove from selection")
        delete = QtWidgets.QPushButton("Delete collection")
        top = QtWidgets.QHBoxLayout()
        top.addWidget(self.name)
        top.addWidget(save)
        row = QtWidgets.QHBoxLayout()
        for button in (use, add, remove, delete):
            row.addWidget(button)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.list)
        layout.addLayout(row)
        layout.addWidget(self.status)
        save.clicked.connect(self.save)
        self.name.returnPressed.connect(self.save)
        use.clicked.connect(lambda: self.recall(fc_selection.REPLACE))
        add.clicked.connect(lambda: self.recall(fc_selection.ADD))
        remove.clicked.connect(lambda: self.recall(fc_selection.REMOVE))
        delete.clicked.connect(self.delete)
        self.list.itemDoubleClicked.connect(lambda _item: self.recall(fc_selection.REPLACE))
        self.fill()

    def doc(self):
        try:
            return FreeCAD.getDocument(self.doc_name)
        except NameError:
            return None

    def fill(self) -> None:
        doc = self.doc()
        self.list.clear()
        if doc is None:
            return
        for name, size in fc_selection.collections(doc).items():
            item = QtWidgets.QListWidgetItem("%s  (%d)" % (name, size))
            item.setData(QtCore.Qt.UserRole, name)
            self.list.addItem(item)
        self.status.setText("%d city objects are selected." % fc_selection.count(doc))

    def current(self):
        item = self.list.currentItem()
        return item.data(QtCore.Qt.UserRole) if item is not None else None

    def save(self) -> None:
        doc = self.doc()
        if doc is None:
            return
        if fc_selection.count(doc) == 0:
            self.status.setText("Nothing is selected - select buildings first.")
            return
        try:
            fc_selection.save_collection(doc, self.name.text())
        except ValueError as error:
            self.status.setText(str(error))
            return
        self.name.clear()
        self.fill()

    def recall(self, mode: str) -> None:
        doc, name = self.doc(), self.current()
        if doc is None or name is None:
            self.status.setText("Choose a collection in the list.")
            return
        try:
            fc_selection.recall_collection(doc, name, mode)
        except details.DetailsError as error:
            self.status.setText(str(error))
            return
        self.status.setText("%d city objects are selected." % fc_selection.count(doc))

    def delete(self) -> None:
        doc, name = self.doc(), self.current()
        if doc is not None and name is not None:
            fc_selection.delete_collection(doc, name)
            self.fill()


def show(doc) -> CollectionsDialog:
    dialog = CollectionsDialog(doc, FreeCADGui.getMainWindow())
    dialog.setAttribute(QtCore.Qt.WA_DeleteOnClose)
    dialog.show()
    return dialog

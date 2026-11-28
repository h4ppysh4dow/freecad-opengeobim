# SPDX-License-Identifier: LGPL-2.1-or-later
"""Import report dialog: what each import of a document read, built and left out."""
from __future__ import annotations

import FreeCADGui
from PySide import QtCore, QtWidgets

from .reports import document_text


def show(doc):
    dialog = QtWidgets.QDialog(FreeCADGui.getMainWindow())
    dialog.setWindowTitle("openGeoBIM import report - %s" % doc.Label)
    dialog.resize(760, 520)
    text = QtWidgets.QPlainTextEdit(document_text(doc))
    text.setReadOnly(True)
    layout = QtWidgets.QVBoxLayout(dialog)
    layout.addWidget(text)
    dialog.setAttribute(QtCore.Qt.WA_DeleteOnClose)
    dialog.show()
    return dialog

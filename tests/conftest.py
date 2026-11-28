# SPDX-License-Identifier: LGPL-2.1-or-later
"""Unit tests run without FreeCAD: a stub stands in for the start-up registration."""
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "citygml"

sys.path.insert(0, str(ROOT))
if "FreeCAD" not in sys.modules:
    stub = types.ModuleType("FreeCAD")
    stub.registered_import_types = []
    stub.addImportType = lambda label, module: stub.registered_import_types.append((label, module))
    sys.modules["FreeCAD"] = stub

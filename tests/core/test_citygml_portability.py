"""AP03.1 Der Kern muss in FreeCAD (Python 3.11) und Rhino 8 (CPython 3.9) laufen.

Geprüft wird statisch: nur Standardbibliothek oder relative Importe, Grammatik
von Python 3.9, ``from __future__ import annotations`` in jedem Modul.
"""

import ast
import sys
from pathlib import Path

import pytest

CORE = Path(__file__).resolve().parents[2] / "freecad" / "opengeobim" / "citygml"
MODULES = sorted(CORE.glob("*.py"))


@pytest.mark.parametrize("path", MODULES, ids=lambda p: p.name)
def test_python39_grammar_and_stdlib_only(path):
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(path), feature_version=(3, 9))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:            # relativ innerhalb des Pakets
                continue
            names = [node.module]
        else:
            continue
        for name in names:
            assert name.split(".")[0] in sys.stdlib_module_names, "%s importiert %s" % (path.name, name)
    if path.name != "__init__.py":
        assert "from __future__ import annotations" in src


@pytest.mark.parametrize("path", MODULES, ids=lambda p: p.name)
def test_no_runtime_features_newer_than_39(path):
    src = path.read_text(encoding="utf-8")
    for token in ("slots=True", "kw_only", "strict=True", "TypeAlias", "ParamSpec"):
        assert token not in src, "%s nutzt %s" % (path.name, token)

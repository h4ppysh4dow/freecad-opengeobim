#!/bin/sh
# SPDX-License-Identifier: LGPL-2.1-or-later
# Run the tests in containers:  tools/test.sh [unit|freecad|all]
set -eu
cd "$(dirname "$0")/.."
what="${1:-all}"
if [ "$what" = unit ] || [ "$what" = all ]; then
  docker build -q -t freecad-opengeobim-test:py311 docker/test >/dev/null
  docker run --rm -v "$PWD":/addon:ro freecad-opengeobim-test:py311
fi
if [ "$what" = freecad ] || [ "$what" = all ]; then
  docker build -q -t freecad-opengeobim-test:fc114 docker/freecad >/dev/null
  mkdir -p tests/out
  docker run --rm -v "$PWD":/addon:ro -v "$PWD/tests/out":/out \
    -v "$PWD":/home/tester/.local/share/FreeCAD/v1-1/Mod/openGeoBIM:ro \
    freecad-opengeobim-test:fc114
fi

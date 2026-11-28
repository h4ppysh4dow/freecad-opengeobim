# openGeoBIM for FreeCAD

Import **CityGML 1.0, 2.0 and 3.0** city models into FreeCAD and keep what makes
them city models: the semantics.

> Status: early development (0.1.0). The import works and is tested; the
> add-on is not yet listed in the FreeCAD Addon Manager.

## What it does

- **File > Open / Import** for `*.gml`. For CityGML files named `*.xml` use
  *openGeoBIM > Import CityGML...* (FreeCAD assigns `*.xml` to another importer).
- One tree per file, nested like the data: Building > BuildingPart / Storey >
  BuildingRoom, BuildingUnit, constructive elements, windows and doors.
- Every thematic surface (roof, wall, ground, floor, ceiling, window ...) is
  its own object, coloured by type, with its attributes.
- Attributes become typed, read-only properties: thematic attributes, generic
  attributes, addresses, external references and relations (for example which
  rooms belong to a building unit). The original attribute name and unit are in
  the property tooltip.
- CityGML 3.0 **versions and version transitions** are imported as objects that
  link their member features. *openGeoBIM > Show version...* shows one version
  and hides the others.
- An import report (property `ImportReport` of the root group and the report
  view) says what was read, what was built and what was *not* imported.

Saved documents open without the add-on: only standard FreeCAD objects are used.

## Coordinates

City models use map coordinates such as UTM (x ≈ 640 000 m, y ≈ 5 360 000 m).
The 3D view computes in single precision, which is too coarse for such values.
The importer therefore subtracts a **project origin** (the lower corner of the
file's extent, rounded down to full kilometres) and stores it on the root group
(`OriginEasting`, `OriginNorthing`, `OriginHeight`, in metres):

    world = local + origin

All files imported into one document share the origin of the first, so
neighbouring tiles fit together. FreeCAD lengths are millimetres. The
coordinate reference system is recorded as declared in the file (`SrsName`);
nothing is reprojected.

## Geometry

Polygons are converted to faces without moving any vertex. Real data is often
not exactly planar; such faces are built on the best-fit plane with a tolerance
that covers the measured deviation, and the report counts them.

`ComputedArea` (m²) and, for solids, `ComputedVolume` (m³) are computed from
the geometry and are independent of area attributes in the data.

## Options

Set under *Tools > Edit parameters*, group
`BaseApp/Preferences/Mod/openGeoBIM` (a preferences page will follow):

| Parameter | Default | Effect |
| --- | --- | --- |
| `SurfaceObjects` (text) | `auto` | `each`: one object per thematic surface, with its attributes. `merged`: one object per surface type of a feature; far fewer objects, per-surface attributes are dropped, the surface ids are kept. `auto`: `merged` for files of 20 MB and more. |
| `BuildSolids` (boolean) | false | Also build closed solids for `lodXSolid` geometries whose faces are already shown as thematic surfaces (hidden; gives the volume). |

A 61 MB LoD2 tile (4033 buildings) needs about 50 s and 3.3 GB of memory
merged, and 107 s and 8.6 GB with one object per surface.

From Python:

```python
from freecad.opengeobim import importer, scene
report = importer.import_citygml("tile.gml", FreeCAD.ActiveDocument,
                                 scene.Options(merge_surfaces=True))
```

## Not imported yet

Appearances (textures, materials), implicit geometries, curves and point
geometries, and xlinks between different city objects. Feature types of all
CityGML modules are read generically; building models are what the tests cover.
Each import lists skipped elements in its report.

## Installation (development)

Requires FreeCAD 1.1 or newer; no extra Python packages. Clone or link the
repository into FreeCAD's `Mod` directory:

    git clone https://github.com/h4ppysh4dow/freecad-opengeobim \
        ~/.local/share/FreeCAD/v1-1/Mod/openGeoBIM

## Design

| Layer | Module | Depends on |
| --- | --- | --- |
| CityGML reader and neutral model | `freecad/opengeobim/citygml/` | standard library |
| Build plan: tree, properties, local coordinates | `scene.py`, `naming.py` | reader |
| Shapes, document objects, appearance | `fc_shapes.py`, `fc_document.py`, `fc_view.py` | FreeCAD |
| Entry points and GUI | `importer.py`, `init_gui.py`, `commands.py` | FreeCAD |

The reader is developed in
[openGeoBIM](https://github.com/h4ppysh4dow/openGeoBIM) and copied verbatim by
`tools/sync_core.py`, which records the source commit and file hashes in
`citygml/VENDORED.json`. Do not edit the copy.

## Tests

    tools/test.sh unit      # reader and build plan, plain Python 3.11
    tools/test.sh freecad   # import inside headless FreeCAD 1.1.4
    python3 tools/sync_core.py --check

Both run in containers. The FreeCAD image needs the official
`FreeCAD_1.1.4.AppImage` in `docker/freecad/`.

## Licence

LGPL-2.1-or-later, see `LICENSE`. The example files in
`tests/fixtures/citygml/ogc/` are from the OGC CityGML 3.0 encoding repository
(MIT, see the licence file there).

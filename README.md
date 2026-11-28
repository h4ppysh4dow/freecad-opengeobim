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
- **Checks** run during the import: unresolved geometry references, degenerate
  and non-planar polygons, solids that are not closed, duplicate ids, version
  members and related objects that are missing, and an area attribute that
  differs from the geometry. *openGeoBIM > Check report...* lists the findings;
  a double-click selects the feature, which also carries its findings in the
  property `CheckFindings`. These are consistency checks, not a schema
  validation (use for example `citygml-tools validate` for that).
- *openGeoBIM > Open specification* opens the entry of the CityGML standard for
  the class of the selected object.
- An import report (property `ImportReport` of the root group and the report
  view) says what was read, what was built and what was *not* imported.

## Network access

The add-on itself does not connect to anything. *Open specification* hands an
address on `docs.ogc.org` (CityGML 3.0) or `portal.ogc.org` (1.0, 2.0) to your
web browser, and *Help* the address of this repository on `github.com` - only
when you click them.

Saved documents open without the add-on: only standard FreeCAD objects are used.

## The workbench

The commands are grouped in sections, each a toolbar and a block of the menu:

| Section | Commands |
| --- | --- |
| File | Import CityGML (one or several files), Export CityGML, Detach file |
| Select | Select (drag an area, click buildings), Invert selection, Clear selection, Collections |
| Transform | Sets (create, merge, delete), Edit set (add selection, remove selection) |
| Details | Load details of the selected buildings of an overview |
| Data | Data table, Show version, Check report |
| Tools | Import report |
| Help | Open specification, Help |

Planned: a *Layers* section (layer view, level of information). Saving and loading documents are FreeCAD's own
commands; the CityGML export will join *File*.

### Selection

The selection is the central tool: details, and later extracts and exports,
work on the selected buildings. It spans all models of a document, is shown in
yellow in an overview and is saved with the document.

- *Select* starts a mode in the top view. **Drag from left to right** to add
  what lies completely inside the rectangle, **from right to left** to add
  everything it touches (tested against the bounding box of a building).
  **Shift+drag** removes, a **click** selects or unselects one building,
  **Esc** ends. A click on any part of a building means the whole building.
- *Invert selection* and *Clear selection* do what they say.
- The data table can make its filter result the selection (*Select listed*,
  *Add listed*, *Remove listed*).
- *Collections* saves the selection under a name and recalls it later.
- *Load details* loads the selected buildings; with nothing selected it starts
  a mode in which each click loads one building.

### Sets

A set is a named group of buildings. *Create set* moves the selected buildings
into a new one:

    Raw                      imported files
      640_5358.gml
      642_5358.gml
    Sets
      Old town               a set: one flat model
        GroundSurface        one mesh per surface type, whatever file a building is from
        RoofSurface
        WallSurface
        Details - Old town   buildings of the set that were loaded as CAD objects

The two drop-down tools of the *Transform* section:

| Tool | Command | What it does |
| --- | --- | --- |
| Sets | Create set | moves the selection into a new set |
| | Merge sets | moves the buildings of other sets into one set |
| | Delete set | moves the buildings of a set back to their files and removes the set |
| Edit set | Add selection to set | moves the selection into an existing set (from files or other sets) |
| | Remove selection from set | moves selected buildings of sets back to their files |

- Everything **moves**; nothing is copied. A building is in exactly one place:
  in the file it was imported with, or in one set. Hide *Raw* (eye symbol in
  the tree) to see the sets on their own.
- A set is **flat**. It may hold buildings from several files - this is how
  tiles are merged - and does not show which file a building came from. It
  remembers that internally, and every building loaded with details carries
  the property `SourceFile`.
- A set is a model like any other: select in it, load details on demand, list
  it in the data table.
- FreeCAD's undo does not cover these moves; *Remove selection from set* and
  *Delete set* put buildings back. The files are never changed.
- Two buildings with the same gml:id from different files cannot be in one set.

### Attached files

Importing a file attaches it: the document shows it, the data stays in the
file. *Detach file* removes an imported file from the document again (select
it in the tree first). Sets keep the buildings they took and keep working,
because a set holds its sources itself - as long as the files stay where they
are. Data is copied only when a set is exported.

Importing a file again does not duplicate anything: a file that is still in
the document is refused, and buildings that sets already hold from it are left
out - the file comes back with the rest. If buildings of a detached file are
put back, the file is attached again for them.

### Export

*Export CityGML* writes a set (or an imported file) to a new CityGML file.
Choose the set in the tree first, or pick it from the list.

- The city objects are **copied unchanged** from their source files. Nothing
  inside a building is interpreted or rewritten, so nothing can get lost.
- The new file has a fresh header (namespaces, an envelope of what was
  exported) and is independent of the source files.
- The export has the **CityGML version of its sources**. A set with buildings
  from files of different versions is refused. To get CityGML 3.0 from 1.0 or
  2.0 data, convert the exported file, for example with
  [citygml-tools](https://github.com/citygml4j/citygml-tools) `upgrade`.
- Not exported: what stands next to the city objects at the top of a file -
  global appearances and CityGML 3.0 versions and version transitions - and
  city objects without gml:id.

Checked with two Bavarian LoD2 tiles: a set of 756 buildings across the tile
border is exported in 0.02 s (13.8 MB), imports again with identical ids and
meshes, validates with citygml-tools 2.5.0, and its upgrade to CityGML 3.0
validates and reads back with the same buildings, surfaces and areas.

### Data table

*openGeoBIM > Data table...* lists the features of a model with their
attributes, one column per attribute. It reads the index of the source file,
so it works the same for overviews and for models imported as CAD objects.
The filters also select what to work with:

- **Type**, **Text** (in id, name or attributes), **only with check findings**
- **Area**: `x min, y min, x max, y max` in the coordinates of the file

A double-click shows the feature in the model (in an overview its details are
loaded first). The buttons turn the filter result into the selection or load
its details directly.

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
| `SurfaceObjects` (text) | `auto` | `each`: one CAD object per thematic surface, with its attributes. `merged`: one CAD object per surface type of a feature. `overview`: the whole file as a few meshes, details on demand (see below). `auto`: `overview` for files of 20 MB and more, `each` below. |
| `PlanarityTolerance` (number) | 0.01 | Polygons deviating more than this many metres from their best-fit plane are reported. |
| `CheckAreaAttribute` (text) | `Flaeche` | Generic attribute holding a surface area in m², compared with the geometry (German AdV LoD2 data use `Flaeche`). Empty: no comparison. |
| `BuildSolids` (boolean) | false | Also build closed solids for `lodXSolid` geometries whose faces are already shown as thematic surfaces (hidden; gives the volume). |

## Large data: overview and details

CAD objects for every surface are heavy: a 133 MB LoD2 tile (6141 buildings)
needs 5 GB of memory in the FreeCAD window, and four such tiles no longer fit
into 11 GB. Large files are therefore shown as an **overview**: one triangle
mesh per surface type (roofs, walls, ground). Forty tiles (1.2 GB of CityGML,
79 000 buildings) load in about 90 s and need 1.1 GB.

The semantics are not lost. While reading, an **index** of the file is written
(an SQLite file in FreeCAD's cache directory) with every object, its
attributes, the check findings and the position of each building in the file.
Choose *openGeoBIM > Load details* and click buildings in the overview (Esc
ends the pick mode): each clicked building is read again from the source
file and built as CAD objects with all surfaces and attributes in the group
"Details"; its facets leave the overview. The source file must stay where
it was.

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

The `citygml` package (reader, neutral model, inspector) is maintained here
and needs only the standard library. It works without FreeCAD:

    python -m freecad.opengeobim.citygml.inspect file.gml [--json]

## Tests

    tools/test.sh unit      # reader and build plan, plain Python 3.11
    tools/test.sh freecad   # import inside headless FreeCAD 1.1.4

Both run in containers. The FreeCAD image needs the official
`FreeCAD_1.1.4.AppImage` in `docker/freecad/`.

## Licence

LGPL-2.1-or-later, see `LICENSE`. The example files in
`tests/fixtures/citygml/ogc/` are from the OGC CityGML 3.0 encoding repository
(MIT, see the licence file there).

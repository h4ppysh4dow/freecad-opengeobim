# SPDX-License-Identifier: LGPL-2.1-or-later
"""Build plan from the fixtures of CityGML 1.0, 2.0 and 3.0 (no FreeCAD needed)."""
import json

import pytest
from conftest import FIXTURES

from freecad.opengeobim.citygml import CityModel, Feature, GenericAttribute, Polygon, Surface, stream
from freecad.opengeobim.citygml.geometry import ProjectOrigin
from freecad.opengeobim.scene import Options, PlanStats, clean_ring, first_point, plan_group

ORIGIN = ProjectOrigin(642000.0, 5357000.0, 0.0)


def plan(name, options=None, origin=ORIGIN):
    model, stats, roots = CityModel(), PlanStats(), []
    for group in stream(str(FIXTURES / name), model):
        roots += plan_group(group, origin, options, stats)
    return model, stats, roots


def props(node):
    return {p.name: p for p in node.props}


def walk(nodes):
    for n in nodes:
        yield n
        yield from walk(n.children)


def test_v1_tree_properties_and_local_coordinates():
    model, stats, roots = plan("v1_lod2_xlink_solid.gml")
    assert model.version == "1.0"
    assert [r.feature_id for r in roots] == ["B1", "B2"]
    b1, b2 = roots
    assert b1.label == "Building B1" and b2.label == "Building Werkstatt"
    assert [c.type for c in b2.children] == ["BuildingPart"]

    p = props(b1)
    assert p["FeatureType"].value == "bldg:Building"
    assert (p["MeasuredHeight"].kind, p["StoreysAboveGround"].kind) == ("float", "int")
    assert p["MeasuredHeight"].doc == "measuredHeight [m]" or "measuredHeight" in p["MeasuredHeight"].doc
    assert p["Methode"].kind == "int" and p["HoeheDach"].kind == "float"
    assert p["Addresses"].kind == "strings" and p["Addresses"].value

    assert [s.semantic_type for s in b1.shapes] == [
        "GroundSurface", "RoofSurface", "WallSurface", "WallSurface", "WallSurface", "WallSurface"]
    for shape in b1.shapes:
        for ring in shape.polygons[0]:
            assert all(abs(x) < 1000 and abs(y) < 1000 for x, y, _ in ring)
            assert ring[0] != ring[-1]                      # rings are open
    assert stats.features == {"Building": 2, "BuildingPart": 1}
    assert stats.polygons == 7 and stats.unresolved_refs == 0


def test_computed_area_matches_the_geometry():
    _, _, roots = plan("v1_lod2_xlink_solid.gml")
    ground = roots[0].shapes[0]
    (ring,) = ground.polygons[0][:1]
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    expected = (max(xs) - min(xs)) * (max(ys) - min(ys))   # axis-parallel rectangle
    assert props(ground)["ComputedArea"].value == pytest.approx(expected)


def test_solid_of_shared_faces_only_on_request_and_hidden():
    _, _, roots = plan("v1_lod2_xlink_solid.gml")
    assert not [s for s in roots[0].shapes if s.role == "geometry"]
    _, stats, roots = plan("v1_lod2_xlink_solid.gml", Options(solids=True))
    (solid,) = [s for s in roots[0].shapes if s.role == "geometry"]
    assert solid.solid and not solid.visible and len(solid.polygons) == 6
    assert stats.polygons == 7                              # shared faces are not counted twice


def test_solid_with_own_polygons_is_always_built_and_visible():
    _, _, roots = plan("v3_versions_interior.gml")
    building_e = roots[0]
    (solid,) = [s for s in building_e.shapes if s.role == "geometry"]
    assert solid.solid and solid.visible
    assert len(solid.polygons) == 6                         # 5 own + 1 owned by the WallSurface


def test_merge_surfaces_groups_by_type_and_keeps_ids():
    _, stats, roots = plan("v1_lod2_xlink_solid.gml", Options(merge_surfaces=True))
    shapes = {s.semantic_type: s for s in roots[0].shapes}
    assert sorted(shapes) == ["GroundSurface", "RoofSurface", "WallSurface"]
    assert len(shapes["WallSurface"].polygons) == 4
    assert props(shapes["WallSurface"])["SurfaceIds"].value == ["B1_S", "B1_E", "B1_N", "B1_W"]
    assert stats.surfaces == {"GroundSurface": 1, "RoofSurface": 2, "WallSurface": 4}


def test_v2_opening_and_room():
    model, _, roots = plan("v2_lod3_opening_room.gml")
    assert model.version == "2.0"
    (building,) = roots
    window = next(s for s in building.shapes if s.semantic_type == "WindowSurface")
    assert props(window)["ParentSurface"].value == "B3_S"
    (room,) = building.children
    assert room.type == "Room" and room.label == "Room Wohnen"
    assert props(building)["Function"].kind == "strings"


def test_v3_interior_tree_relations_and_versions():
    model, stats, roots = plan("v3_versions_interior.gml")
    assert model.version == "3.0"
    assert [v.members for v in model.versions] == [["B_E"], ["B_A"]]
    building_a = roots[1]
    types = [n.type for n in walk([building_a])]
    assert types == ["Building", "BuildingConstructiveElement", "Window", "Storey",
                     "BuildingRoom", "BuildingRoom", "BuildingUnit"]
    storey = next(n for n in walk([building_a]) if n.type == "Storey")
    assert [c.label for c in storey.children] == ["BuildingRoom Wohnen", "BuildingRoom Schlafen"]
    unit = next(n for n in walk([building_a]) if n.type == "BuildingUnit")
    assert props(unit)["BuildingRoom"].kind == "strings"
    wall = next(n for n in walk([building_a]) if n.type == "BuildingConstructiveElement")
    assert props(wall)["IsStructuralElement"].kind == "bool"
    assert stats.unresolved_refs == 0


def test_ogc_examples_plan_completely():
    _, stats, roots = plan("ogc/BuildingUnits_Storeys_xlink.gml",
                           origin=ProjectOrigin(457000.0, 5439000.0, 0.0))
    assert stats.features == {"Building": 1, "BuildingRoom": 3, "BuildingUnit": 2, "Storey": 2}
    storeys = [n for n in walk(roots) if n.type == "Storey"]
    assert all(s.shapes[0].visible for s in storeys)        # own geometry stays visible
    model, stats, roots = plan("ogc/historicalSuccession_CityGML_3.0_LOD2_Versioning.gml",
                               origin=ProjectOrigin(0.0, 0.0, 0.0))
    assert len(model.versions) == 2 and len(model.transitions) == 1
    assert stats.features == {"Building": 4, "BuildingPart": 5}
    assert roots[0].label == "Building A"                   # gml:name already says "Building"
    assert stats.max_planarity_deviation_m > 0.01           # real data is not exactly planar


def test_lower_lod_is_hidden_when_a_higher_one_exists():
    f = Feature(id="F", type="Building", module="bldg")
    square = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
    f.surfaces = [
        Surface(id="S1", type="GroundSurface", lod=1, polygons=[Polygon("P1", list(square))]),
        Surface(id="S2", type="GroundSurface", lod=2, polygons=[Polygon("P2", list(square))]),
    ]
    (node,) = plan_group([f], ProjectOrigin(0, 0, 0))
    assert [s.visible for s in node.shapes] == [False, True]


def test_attribute_values_become_typed_properties_without_loss():
    f = Feature(id="F", type="Building", module="bldg")
    f.attributes = {"Label": "collides", "big": 2 ** 40, "flag": True, "nested": {"a": [1, 2]},
                    "none": None, "Fläche": 1.5}
    f.uoms = {"Fläche": "m2"}
    f.generic_attributes = {
        "Label": GenericAttribute("generic", "string"),
        "set": GenericAttribute({"x": GenericAttribute(1.0, "measure", "m")}, "set"),
    }
    (node,) = plan_group([f], ProjectOrigin(0, 0, 0))
    p = props(node)
    assert p["Label_2"].value == "collides"                 # built-in Label is never overwritten
    assert (p["Big"].kind, p["Big"].value) == ("string", str(2 ** 40))
    assert (p["Flag"].kind, p["Flag"].value) == ("bool", True)
    assert json.loads(p["Nested"].value) == {"a": [1, 2]}
    assert "None" not in p
    assert p["Flaeche"].doc == "Fläche [m2]"
    assert p["Label_3"].value == "generic" and "generic string" in p["Label_3"].doc
    assert json.loads(p["Set"].value) == {"x": {"value": 1.0, "uom": "m"}}
    assert len({q.name for q in node.props}) == len(node.props)


def test_clean_ring_and_degenerate_polygons():
    origin = ProjectOrigin(10, 10, 0)
    ring = [(10, 10, 0), (10, 10, 0), (11, 10, 0), (11, 11, 0), (10, 10, 0)]
    assert clean_ring(ring, origin) == [(0, 0, 0), (1, 0, 0), (1, 1, 0)]
    f = Feature(id="F", type="Building", module="bldg")
    f.surfaces = [Surface(id="S", type="WallSurface", lod=2,
                          polygons=[Polygon("P", [(0, 0, 0), (1, 0, 0), (0, 0, 0)])])]
    stats = PlanStats()
    (node,) = plan_group([f], ProjectOrigin(0, 0, 0), stats=stats)
    assert node.shapes[0].polygons == [] and stats.degenerate_rings == 1
    assert first_point([f]) == (0, 0, 0)


def test_import_type_is_registered_for_gml_only():
    import FreeCAD
    import freecad.opengeobim  # noqa: F401
    if hasattr(FreeCAD, "registered_import_types"):
        assert FreeCAD.registered_import_types == [
            ("CityGML (*.gml)", "freecad.opengeobim.importer")]


def test_shapes_around_interior_features_are_flagged_as_enclosing():
    _, _, roots = plan("v3_versions_interior.gml")
    building_e, building_a = roots
    assert not any(s.encloses for s in building_e.shapes)      # no interior
    assert all(s.encloses for s in building_a.shapes)          # rooms inside
    rooms = [n for n in walk([building_a]) if n.type == "BuildingRoom"]
    assert not any(s.encloses for r in rooms for s in r.shapes)
    wall = next(n for n in walk([building_a]) if n.type == "BuildingConstructiveElement")
    assert all(s.encloses for s in wall.shapes)                # contains the window


def test_core_is_importable_and_usable_without_freecad():
    import subprocess
    import sys
    from conftest import ROOT
    code = ("import sys; from freecad.opengeobim import citygml; "
            "m = citygml.read(sys.argv[1]); assert 'FreeCAD' not in sys.modules; print(m.version)")
    out = subprocess.run([sys.executable, "-c", code, str(FIXTURES / "v3_versions_interior.gml")],
                         cwd=str(ROOT), capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "3.0"

"""AP03.1 CityGML-Kern: Lesen von 1.0/2.0/3.0 mit eigenen synthetischen Dateien.

Fixtures in tests/fixtures/citygml/ (Box 10 × 8 × 6 m bei 642500/5357000/480):
- v1_lod2_xlink_solid.gml   CityGML 1.0, AdV-artig, lod2Solid nur aus XLinks, Loch in der Südwand
- v2_lod3_opening_room.gml  CityGML 2.0, Fenster als bldg:opening, gml:pos/gml:coordinates, Room
- v3_versions_interior.gml  CityGML 3.0, Versionen E/A, Storey/BuildingRoom/BuildingUnit, Fenster
"""

import io
from pathlib import Path

import pytest

from freecad.opengeobim.citygml import detect_version, polygon_index, read, stream
from freecad.opengeobim.citygml.geometry import polygon_area, surface_area
from freecad.opengeobim.citygml.model import CityModel, Polygon

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "citygml"
V1 = FIX / "v1_lod2_xlink_solid.gml"
V2 = FIX / "v2_lod3_opening_room.gml"
V3 = FIX / "v3_versions_interior.gml"


@pytest.fixture(scope="module")
def m1():
    return read(str(V1))


@pytest.fixture(scope="module")
def m2():
    return read(str(V2))


@pytest.fixture(scope="module")
def m3():
    return read(str(V3))


def _by_id(model):
    return model.feature_index()


# ------------------------------------------------------------------ Version und Kopf

@pytest.mark.parametrize("path, version", [(V1, "1.0"), (V2, "2.0"), (V3, "3.0")])
def test_version_detection(path, version):
    assert detect_version(str(path)) == version
    assert read(str(path)).version == version


def test_version_detection_from_module_namespace_and_unknown():
    only_module = (b'<bldg:Building xmlns:bldg="http://www.opengis.net/citygml/building/2.0" '
                   b'xmlns:gml="http://www.opengis.net/gml" gml:id="X"/>')
    assert detect_version(io.BytesIO(only_module)) == "2.0"
    assert detect_version(io.BytesIO(b"<root xmlns='urn:x'/>")) is None


def test_header(m1, m3):
    assert m1.srs_name == "urn:adv:crs:ETRS89_UTM32*DE_DHHN2016_NH"
    assert m1.srs_dimension == 3
    assert m1.names == ["Testkachel_v1"]
    assert m1.envelope == ((642500.0, 5357000.0, 480.0), (642520.0, 5357008.0, 486.0))
    assert m3.srs_name == "http://www.opengis.net/def/crs/EPSG/0/25832"
    assert m1.skipped == {"app:Appearance": 1}


# ------------------------------------------------------------------ Semantische Flächen

def test_semantic_surfaces_v1(m1):
    b1 = _by_id(m1)["B1"]
    assert [s.type for s in b1.surfaces] == [
        "GroundSurface", "RoofSurface", "WallSurface", "WallSurface", "WallSurface", "WallSurface"]
    assert all(s.lod == 2 and s.feature == "B1" for s in b1.surfaces)
    areas = {s.id: surface_area(s.polygons) for s in b1.surfaces}
    assert areas == pytest.approx({"B1_G": 80, "B1_R": 80, "B1_S": 57, "B1_E": 48, "B1_N": 60, "B1_W": 48})
    for s in b1.surfaces:   # Flaeche (AdV) passt zur Polygonfläche
        assert surface_area(s.polygons) == pytest.approx(float(s.gen("Flaeche")))


def test_interior_ring_and_open_rings(m1):
    south = next(s for s in m1.iter_surfaces() if s.id == "B1_S")
    assert len(south.polygons) == 1
    assert len(south.interiors) == 1
    assert len(south.exterior) == 4                    # Schlusspunkt entfernt
    assert south.exterior[0] == (642500.0, 5357000.0, 480.0)
    assert polygon_area(south.exterior, south.interiors) == pytest.approx(57.0)


def test_xlink_solid_does_not_double_count(m1):
    b1 = _by_id(m1)["B1"]
    (solid,) = b1.geometries
    assert (solid.name, solid.lod, solid.type) == ("lod2Solid", 2, "Solid")
    assert solid.polygons == []
    assert solid.refs == ["B1_G_poly", "B1_R_poly", "B1_S_poly", "B1_E_poly", "B1_N_poly", "B1_W_poly"]
    own = list(b1.iter_polygons())
    assert len(own) == 6                                # jedes Polygon genau einmal
    idx = polygon_index(m1.features)
    assert all(r in idx for r in solid.refs)
    assert m1.unresolved_refs == 0


def test_reverse_xlink_surface_claims_solid_polygon(m3):
    """3.0: WallSurface → Polygon im lod2Solid; das Polygon gehört dann der Fläche."""
    be = _by_id(m3)["B_E"]
    (wall,) = be.surfaces
    (solid,) = be.geometries
    assert [p.id for p in wall.polygons] == ["B_E_S"]
    assert len(solid.polygons) == 5 and solid.refs == ["B_E_S"]
    assert len(list(be.iter_polygons())) == 6
    assert surface_area(wall.polygons) == pytest.approx(60.0)


def test_opening_v2_becomes_window_surface(m2):
    b3 = _by_id(m2)["B3"]
    by_id = {s.id: s for s in b3.surfaces}
    win = by_id["B3_WIN"]
    assert win.type == "WindowSurface" and win.parent_surface == "B3_S"
    assert win.names == ["Fenster 1"] and win.lod == 3
    assert surface_area(win.polygons) == pytest.approx(3.0)
    # gml:pos (Südwand mit Loch) und gml:coordinates (Ostwand)
    assert surface_area(by_id["B3_S"].polygons) == pytest.approx(57.0)
    assert surface_area(by_id["B3_E"].polygons) == pytest.approx(48.0)
    (solid,) = b3.geometries
    assert solid.name == "lod3Solid" and len(solid.refs) == 7 and solid.polygons == []


def test_room_v2_xlink_into_nested_surface(m2):
    room = _by_id(m2)["B3_R1"]
    assert room.type == "Room" and room.parent == "B3" and room.lod == 4
    (solid,) = room.geometries
    assert [p.id for p in solid.polygons] == ["B3_R1_ceiling"]
    assert solid.refs == ["B3_R1_F_poly"]
    (floor,) = room.surfaces
    assert floor.type == "FloorSurface" and surface_area(floor.polygons) == pytest.approx(20.0)


# ------------------------------------------------------------------ Attribute

def test_thematic_attributes_typed(m1, m2, m3):
    b1 = _by_id(m1)["B1"]
    assert b1.attributes["measuredHeight"] == 6.0 and b1.uoms["measuredHeight"] == "urn:adv:uom:m"
    assert b1.attributes["storeysAboveGround"] == 2
    assert b1.attributes["function"] == "31001_1000"
    assert b1.attributes["creationDate"] == "2020-06-29"
    b3 = _by_id(m2)["B3"]
    assert b3.attributes["function"] == ["1000", "2000"]          # wiederholt → Liste
    assert b3.attributes["yearOfConstruction"] == 1965
    ba = _by_id(m3)["B_A"]
    assert ba.attributes["height"] == {"highReference": "topOfConstruction",
                                       "lowReference": "lowestGroundPoint", "status": "measured",
                                       "value": 6.0, "value_uom": "m"}
    assert _by_id(m3)["B_A_wall"].attributes["isStructuralElement"] is True
    assert _by_id(m3)["B_A_st0"].attributes["sortKey"] == 0.0


def test_generic_attributes_v1_v2(m1, m2):
    ga = _by_id(m1)["B1"].generic_attributes
    assert ga["Gemeindeschluessel"] == ("09999000", "string", None)   # führende Null bleibt
    assert ga["Methode"] == (1000, "int", None)
    assert ga["HoeheDach"] == (486.0, "double", None)
    assert ga["Traufhoehe"] == (6.0, "measure", "urn:adv:uom:m")
    g2 = _by_id(m2)["B3"].generic_attributes
    assert g2["Erfasst"] == ("2024-01-31", "date", None)
    energie = g2["Energie"]
    assert energie.type == "set"
    assert energie.value["Uwert"].value == 1.4 and energie.value["Klasse"].value == "C"


def test_generic_attributes_v3(m3):
    be = _by_id(m3)["B_E"]
    assert be.gen("hypothesisId") == "E"
    assert be.generic_attributes["roomCount"] == (0, "int", None)
    assert be.generic_attributes["wallThickness"] == (0.36, "measure", "m")
    assert be.generic_attributes["quelle"].value["art"].value == "Aufmass"
    assert _by_id(m3)["B_A_r0"].gen("daylight_sDA300_50") == 0.4
    assert be.surfaces[0].gen("provenanceStatus") == "observed"


def test_identifier_and_external_reference(m1, m3):
    (r1,) = _by_id(m1)["B1"].external_references
    assert (r1.information_system, r1.target) == ("http://example.org/kataster", "OBJ_B1")
    be = _by_id(m3)["B_E"]
    (r3,) = be.external_references
    assert (r3.information_system, r3.target) == ("http://example.org/kataster", "OBJ_B1")
    assert (be.identifier, be.identifier_codespace) == ("TEST_BUILDING_1", "urn:test")
    assert be.names == ["E"]


def test_addresses_xal2_and_xal3(m1, m2, m3):
    (a1,) = _by_id(m1)["B1"].addresses
    assert (a1.country, a1.locality, a1.street, a1.postal_code) == (
        "Germany", "Augsburg", "Teststraße 1", "86150")
    assert a1.fields["AddressDetails/Country/Locality/Thoroughfare/ThoroughfareName"] == "Teststraße 1"
    (a2,) = _by_id(m2)["B3"].addresses
    assert (a2.id, a2.street, a2.house_number, a2.postal_code) == ("B3_ADR", "Musterweg", "12a", "86152")
    (a3,) = _by_id(m3)["B_A"].addresses
    assert (a3.country, a3.locality, a3.street, a3.house_number, a3.postal_code) == (
        "Germany", "Augsburg", "Teststraße", "1", "86150")


# ------------------------------------------------------------------ Hierarchie und Versionen (3.0)

def test_building_part_hierarchy_v1(m1):
    idx = _by_id(m1)
    assert idx["B2"].children == ["B2_P1"]
    part = idx["B2_P1"]
    assert part.type == "BuildingPart" and part.parent == "B2"
    assert part.gen("Teil") == "Anbau" and [s.type for s in part.surfaces] == ["RoofSurface"]
    assert [f.id for f in m1.top_level()] == ["B1", "B2"]


def test_storey_room_unit_hierarchy_v3(m3):
    idx = _by_id(m3)
    ba = idx["B_A"]
    assert ba.children == ["B_A_wall", "B_A_st0", "B_A_unit1"]
    storey = idx["B_A_st0"]
    assert storey.type == "Storey" and storey.parent == "B_A" and storey.names == ["EG"]
    assert storey.children == ["B_A_r0", "B_A_r1"]
    rooms = [idx[r] for r in storey.children]
    assert [r.type for r in rooms] == ["BuildingRoom", "BuildingRoom"]
    assert [r.attributes["usage"] for r in rooms] == ["living", "sleeping"]
    assert [r.lod for r in rooms] == [0, 0]
    assert [surface_area(r.geometries[0].polygons) for r in rooms] == pytest.approx([40.0, 40.0])
    unit = idx["B_A_unit1"]
    assert unit.type == "BuildingUnit" and unit.parent == "B_A" and unit.children == []
    assert unit.relations == {"buildingRoom": ["B_A_r0", "B_A_r1"], "storey": ["B_A_st0"]}


def test_constructive_element_window_and_filling_surface_v3(m3):
    idx = _by_id(m3)
    wall = idx["B_A_wall"]
    assert wall.type == "BuildingConstructiveElement" and wall.attributes["class"] == "wall"
    assert wall.children == ["B_A_win"]
    win = idx["B_A_win"]
    assert (win.type, win.module, win.parent, win.lod) == ("Window", "con", "B_A_wall", 2)
    assert surface_area(win.geometries[0].polygons) == pytest.approx(3.0)
    ws = [s for s in idx["B_A"].surfaces if s.type == "WindowSurface"]
    assert len(ws) == 1 and ws[0].parent_surface == "B_A_ws" and ws[0].gen("provenanceStatus") == "derived"


def test_versions_and_transitions_v3(m3):
    assert [(v.id, v.tag, v.members) for v in m3.versions] == [("V_E", "E", ["B_E"]), ("V_A", "A", ["B_A"])]
    (t,) = m3.transitions
    assert (t.id, t.from_version, t.to_version, t.type, t.clone_predecessor) == (
        "VT_E_A", "V_E", "V_A", "fork", False)
    assert t.reason == "Innenraum-Hypothese A"
    (tx,) = t.transactions
    assert (tx.type, tx.old_feature, tx.new_feature) == ("replace", "B_E", "B_A")
    idx = _by_id(m3)
    assert all(m in idx for v in m3.versions for m in v.members)


def test_no_versions_in_v1(m1):
    assert m1.versions == [] and m1.transitions == []


# ------------------------------------------------------------------ Streaming und Determinismus

def test_stream_groups_root_first_and_model_header():
    model = CityModel()
    groups = list(stream(str(V3), model))
    assert [g[0].id for g in groups] == ["B_E", "B_A"]
    assert [f.id for f in groups[1]] == ["B_A", "B_A_wall", "B_A_win", "B_A_st0", "B_A_r0", "B_A_r1",
                                         "B_A_unit1"]
    assert model.features == []                        # stream füllt nur Kopf und Versionen
    assert model.version == "3.0" and len(model.versions) == 2


def test_read_is_deterministic():
    assert read(str(V3)) == read(str(V3))


def test_polygons_are_float64_tuples(m1):
    p = next(m1.iter_surfaces()).polygons[0]
    assert isinstance(p, Polygon)
    assert all(isinstance(v, float) for pt in p.exterior for v in pt)
    assert all(len(pt) == 3 for pt in p.exterior)


def test_feature_without_gml_id_gets_generated_id():
    gml = (b'<CityModel xmlns="http://www.opengis.net/citygml/2.0" '
           b'xmlns:bldg="http://www.opengis.net/citygml/building/2.0">'
           b'<cityObjectMember><bldg:Building><bldg:function>1</bldg:function></bldg:Building>'
           b'</cityObjectMember></CityModel>')
    (f,) = read(io.BytesIO(gml)).features
    assert f.id_generated and f.id.startswith("#auto") and f.attributes == {"function": "1"}

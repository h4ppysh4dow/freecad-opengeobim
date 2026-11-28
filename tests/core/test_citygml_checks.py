# SPDX-License-Identifier: LGPL-2.1-or-later
from pathlib import Path

from freecad.opengeobim.citygml import docs
from freecad.opengeobim.citygml.checks import (
    RULES, Checker, Settings, check, count_by_rule, open_edges)
from freecad.opengeobim.citygml.model import (
    CityModel, Feature, GenericAttribute, Geometry, Polygon, Surface, Version, VersionTransition)

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "citygml"


def box(x=10.0, y=8.0, z=6.0):
    a, b, c, d = (0, 0, 0), (x, 0, 0), (x, y, 0), (0, y, 0)
    e, f, g, h = (0, 0, z), (x, 0, z), (x, y, z), (0, y, z)
    rings = [[a, d, c, b], [e, f, g, h], [a, b, f, e], [b, c, g, f], [c, d, h, g], [d, a, e, h]]
    return [Polygon("p%d" % i, r) for i, r in enumerate(rings)]


def building(polygons, solid=True):
    f = Feature(id="B", type="Building", module="bldg")
    f.geometries = [Geometry("lod2Solid", 2, "Solid" if solid else "MultiSurface", "G", polygons)]
    return f


def rules(findings):
    return sorted(count_by_rule(findings))


def test_clean_fixtures_have_only_the_expected_findings():
    # B1's south wall has a window hole: its solid is not closed (see FreeCAD tests).
    assert count_by_rule(check(str(FIX / "v1_lod2_xlink_solid.gml"))) == {"open-solid": 1}
    assert check(str(FIX / "v3_versions_interior.gml")) == []
    assert check(str(FIX / "ogc" / "BuildingUnits_Storeys_xlink.gml")) == []


def test_real_example_reports_non_planar_polygons_with_their_deviation():
    findings = check(str(FIX / "ogc" / "historicalSuccession_CityGML_3.0_LOD2_Versioning.gml"))
    assert rules(findings) == ["non-planar-polygon"]
    worst = max(f.value for f in findings)
    assert 0.031 < worst < 0.032
    assert all(f.feature_id and f.severity == "warning" for f in findings)
    loose = check(str(FIX / "ogc" / "historicalSuccession_CityGML_3.0_LOD2_Versioning.gml"),
                  Settings(planarity_tolerance_m=0.05))
    assert loose == []


def test_closed_and_open_solid():
    assert open_edges(box()) == 0
    assert Checker().add_group([building(box())]) == []
    (finding,) = Checker().add_group([building(box()[:-1])])
    assert finding.rule == "open-solid" and finding.value == 4.0
    assert Checker().add_group([building(box()[:-1], solid=False)]) == []


def test_degenerate_polygon_and_unresolved_xlink():
    f = Feature(id="B", type="Building", module="bldg")
    f.surfaces = [Surface(id="S", type="WallSurface", lod=2, unresolved=["missing"],
                          polygons=[Polygon("P", [(0, 0, 0), (1, 0, 0), (2, 0, 0)])])]
    f.geometries = [Geometry("lod2MultiSurface", 2, "MultiSurface", "G", [], ["nowhere"])]
    findings = Checker().add_group([f])
    assert rules(findings) == ["degenerate-polygon", "unresolved-xlink"]
    assert count_by_rule(findings)["unresolved-xlink"] == 2
    assert all(x.severity == "error" for x in findings)


def test_area_attribute_is_compared_only_when_configured():
    f = Feature(id="B", type="Building", module="bldg")
    square = [(0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 0)]
    f.surfaces = [
        Surface(id="ok", type="RoofSurface", polygons=[Polygon("a", list(square))],
                generic_attributes={"Flaeche": GenericAttribute("100.004")}),
        Surface(id="bad", type="RoofSurface", polygons=[Polygon("b", list(square))],
                generic_attributes={"Flaeche": GenericAttribute(15.386, "double")}),
        Surface(id="text", type="RoofSurface", polygons=[Polygon("c", list(square))],
                generic_attributes={"Flaeche": GenericAttribute("n/a")}),
    ]
    assert Checker().add_group([f]) == []
    (finding,) = Checker(Settings(area_attribute="Flaeche")).add_group([f])
    assert (finding.rule, finding.object_id) == ("area-attribute-mismatch", "bad")
    assert abs(finding.value - 84.614) < 1e-9


def test_file_level_rules():
    a = Feature(id="A", type="BuildingUnit", module="bldg", relations={"buildingRoom": ["R", "X"]})
    r = Feature(id="R", type="BuildingRoom", module="bldg")
    checker = Checker()
    assert checker.add_group([a]) == [] and checker.add_group([r]) == []
    (dup,) = checker.add_group([Feature(id="R", type="BuildingRoom", module="bldg")])
    assert dup.rule == "duplicate-id"
    model = CityModel(versions=[Version("V1", members=["A", "gone"])],
                      transitions=[VersionTransition("T", "V1", "V9")])
    findings = checker.finish(model)
    assert rules(findings) == ["unknown-relation-target", "unknown-version", "unknown-version-member"]
    assert [f.message for f in findings if f.rule == "unknown-relation-target"] == [
        "A: buildingRoom refers to X, which is not in the file"]


def test_every_rule_is_documented():
    assert all(r.severity in ("error", "warning") and r.title and r.explanation
               for r in RULES.values())


def test_documentation_links():
    base = "https://docs.ogc.org/is/20-010/20-010.html"
    assert docs.specification_url("3.0", "bldg", "BuildingRoom") == base + "#BuildingRoom-section"
    assert docs.specification_url("3.0", "vers", "NotAClass") == base + "#toc60"
    assert docs.specification_url("3.0", "ade", "NotAClass") == base
    assert docs.specification_url("2.0", "bldg", "Building").endswith("artifact_id=47842")
    assert docs.specification_url(None) is None
    assert docs.schema_url("3.0", "vers").endswith("/versioning/3.0/versioning.xsd")
    assert docs.schema_url("2.0", "core").endswith("/2.0/cityGMLBase.xsd")
    assert docs.schema_url("1.0", "con") == docs.SCHEMAS       # no such module in 1.0
    assert {"Building", "Storey", "BuildingUnit", "Version", "WallSurface"} <= docs.CLASSES_30

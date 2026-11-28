# SPDX-License-Identifier: LGPL-2.1-or-later
import os
import shutil
from pathlib import Path

import pytest

from freecad.opengeobim.citygml import read
from freecad.opengeobim.citygml.checks import Settings
from freecad.opengeobim.citygml.index import (
    Index, build_index, member_spans, open_if_current)

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "citygml"
ALL = ["v1_lod2_xlink_solid.gml", "v2_lod3_opening_room.gml", "v3_versions_interior.gml",
       "ogc/BuildingUnits_Storeys_xlink.gml",
       "ogc/historicalSuccession_CityGML_3.0_LOD2_Versioning.gml"]


@pytest.fixture
def v3(tmp_path):
    with build_index(str(FIX / "v3_versions_interior.gml"), str(tmp_path / "v3.sqlite")) as index:
        yield index


def test_features_surfaces_and_attributes(v3):
    assert v3.source["citygml_version"] == "3.0"
    assert v3.types() == {"Building": 2, "BuildingConstructiveElement": 1, "BuildingRoom": 2,
                          "BuildingUnit": 1, "Storey": 1, "Window": 1}
    assert [f["gml_id"] for f in v3.features(top_level_only=True)] == ["B_E", "B_A"]
    room = v3.feature("B_A_r0")
    assert (room["type"], room["top"], room["parent"], room["name"]) == \
        ("BuildingRoom", "B_A", "B_A_st0", "Wohnen")
    assert room["data"]["attributes"]["usage"] == "living"
    assert room["data"]["generic"]["daylight_sDA300_50"] == {"value": 0.4, "type": "double"}
    unit = v3.feature("B_A_unit1")
    assert unit["data"]["relations"]["buildingRoom"] == ["B_A_r0", "B_A_r1"]
    assert [p["gml_id"] for p in v3.parts("B_A")][0] == "B_A"
    (wall,) = [s for s in v3.surfaces("B_A") if s["type"] == "WallSurface"]
    assert wall["area"] == pytest.approx(60.0)
    assert v3.top_of("B_A_r1") == "B_A" and v3.top_of("nope") is None


def test_bounding_boxes_and_area_query(v3):
    b = v3.feature("B_A")
    assert (b["xmin"], b["ymin"], b["zmin"]) == (642500.0, 5357000.0, 480.0)
    assert (b["xmax"], b["ymax"], b["zmax"]) == (642510.0, 5357008.0, 486.0)
    room = v3.feature("B_A_r1")                             # the east room: x 642505..642510
    assert (room["xmin"], room["xmax"]) == (642505.0, 642510.0)
    east = [f["gml_id"] for f in v3.features(type_name="BuildingRoom",
                                              bbox=(642506.0, 5357001.0, 642507.0, 5357002.0))]
    assert east == ["B_A_r1"]
    assert list(v3.features(bbox=(0.0, 0.0, 1.0, 1.0))) == []
    assert len(list(v3.features(limit=3))) == 3


@pytest.mark.parametrize("name", ALL)
def test_members_read_by_position_equal_the_streamed_objects(name, tmp_path):
    path = str(FIX / name)
    model = read(path)
    tops = [f.id for f in model.top_level()]
    with build_index(path, str(tmp_path / "i.sqlite")) as index:
        assert index.has_random_access()
        assert index.count() == len(model.features)
        groups = index.read_members(reversed(tops))         # any order, any subset
        assert sorted(groups) == sorted(tops)
        by_id = model.feature_index()
        for top, group in groups.items():
            assert group[0].id == top
            for f in group:
                assert f == by_id[f.id]                     # dataclass equality: everything
        one = index.read_members([tops[-1]])
        assert list(one) == [tops[-1]]


def test_member_spans_are_complete_elements():
    path = str(FIX / "v1_lod2_xlink_solid.gml")
    spans, root, header_end = member_spans(path)
    raw = open(path, "rb").read()
    assert len(spans) == 2 and root == b"CityModel" and header_end == spans[0][0]
    for start, stop in spans:
        chunk = raw[start:stop]
        assert chunk.startswith(b"<") and chunk.rstrip().endswith(b"cityObjectMember>")
        assert chunk.count(b"cityObjectMember") == 2            # its start and its end tag


def test_findings_are_stored(tmp_path):
    path = str(FIX / "ogc" / "historicalSuccession_CityGML_3.0_LOD2_Versioning.gml")
    with build_index(path, str(tmp_path / "i.sqlite"), Settings(planarity_tolerance_m=0.01)) as index:
        counts = index.finding_counts()
        assert counts == {"non-planar-polygon": 4}
        some = index.findings()[0]
        assert index.findings(some["feature"])[0]["rule"] == "non-planar-polygon"
        assert index.feature(some["feature"]) is not None


def test_index_is_invalidated_when_the_source_changes(tmp_path):
    source = tmp_path / "copy.gml"
    shutil.copy(str(FIX / "v1_lod2_xlink_solid.gml"), str(source))
    db = str(tmp_path / "i.sqlite")
    build_index(str(source), db).close()
    index = open_if_current(db, str(source))
    assert index is not None
    index.close()
    assert open_if_current(db, str(tmp_path / "other.gml")) is None
    assert open_if_current(str(tmp_path / "missing.sqlite"), str(source)) is None
    with open(str(source), "ab") as fh:
        fh.write(b"\n")
    assert open_if_current(db, str(source)) is None
    stale = Index(db)
    with pytest.raises(ValueError):
        stale.read_members(["B1"])
    stale.close()


def test_fallback_to_streaming_without_positions(tmp_path):
    path = str(FIX / "v1_lod2_xlink_solid.gml")
    with build_index(path, str(tmp_path / "i.sqlite")) as index:
        index.db.execute("DELETE FROM member")
        assert not index.has_random_access()
        assert sorted(index.read_members(["B2", "B1", "unknown"])) == ["B1", "B2"]
        index.db.execute("INSERT INTO member VALUES ('B1', 0, 10)")     # a wrong range
        assert list(index.read_members(["B1"])) == ["B1"]


def test_generated_ids_never_equal_ids_from_the_file(tmp_path):
    # Found in review: with "<top>_auto<n>" an unnamed part of B collided with a real "B_auto1".
    xml = """<?xml version="1.0"?>
<CityModel xmlns="http://www.opengis.net/citygml/2.0" xmlns:gml="http://www.opengis.net/gml"
           xmlns:bldg="http://www.opengis.net/citygml/building/2.0">
 <cityObjectMember><bldg:Building gml:id="B">
   <bldg:consistsOfBuildingPart><bldg:BuildingPart/></bldg:consistsOfBuildingPart>
 </bldg:Building></cityObjectMember>
 <cityObjectMember><bldg:Building gml:id="B_auto1"/></cityObjectMember>
 <cityObjectMember><bldg:Building/></cityObjectMember>
</CityModel>"""
    path = tmp_path / "ids.gml"
    path.write_text(xml, encoding="utf-8")
    with build_index(str(path), str(tmp_path / "i.sqlite")) as index:
        ids = [f["gml_id"] for f in index.features()]
        assert len(set(ids)) == 4 and "B_auto1" in ids
        assert index.top_of("B_auto1") == "B_auto1"
        part = [f for f in index.features(type_name="BuildingPart")][0]
        assert part["top"] == "B" and "#" in part["gml_id"]
        anonymous = [i for i in ids if i.startswith("#")]
        assert len(anonymous) == 1
        # an object without gml:id has no stable address: it is found by streaming
        assert sorted(index.read_members(ids)) == sorted(["B", "B_auto1"] + anonymous)
        assert index.db.execute("SELECT count(*) FROM member").fetchone()[0] == 2


def test_bounding_box_includes_geometry_referenced_by_xlink(tmp_path):
    # Found in review: a solid made only of xlinks left its feature without a bounding box.
    path = str(FIX / "v1_lod2_xlink_solid.gml")
    model = read(path)
    b1 = model.feature_index()["B1"]
    assert any(g.refs and not g.polygons for g in b1.geometries)
    from freecad.opengeobim.citygml.index import _bounds
    from freecad.opengeobim.citygml.model import Feature, polygon_index
    only_solid = Feature(id="X", type="BuildingPart", module="bldg", geometries=list(b1.geometries))
    assert _bounds([only_solid], {}) == (None,) * 6
    box = _bounds([only_solid], polygon_index([b1]))
    assert box == (642500.0, 5357000.0, 480.0, 642510.0, 5357008.0, 486.0)


def test_versions_and_transitions_are_stored(tmp_path):
    path = str(FIX / "ogc" / "historicalSuccession_CityGML_3.0_LOD2_Versioning.gml")
    with build_index(path, str(tmp_path / "i.sqlite")) as index:
        versions = index.versions()
        assert [v["tags"] for v in versions] == [["v1.0"], ["v2.0"]]
        assert versions[0]["members"] == ["BU_69381AL47_2000-01-01", "BU_69381AL49_2000-01-01"]
        (transition,) = index.version_transitions()
        assert transition["type"] == "historicalSuccession"
        assert (transition["from"], transition["to"]) == (versions[0]["gml_id"], versions[1]["gml_id"])
        assert transition["transactions"]
        assert all(index.feature(m) is not None for v in versions for m in v["members"])


def test_text_and_findings_filters(v3, tmp_path):
    assert [f["gml_id"] for f in v3.features(text="living")] == ["B_A_r0"]
    assert [f["gml_id"] for f in v3.features(text="WOHNEN")] == ["B_A_r0"]     # name, any case
    assert v3.count_features(text="B_A_r") == 3            # two rooms and the unit that refers to them
    assert v3.count_features(text="100%") == 0 and v3.count_features(text="_") == v3.count_features(text="B_")
    assert v3.count_features(type_name="BuildingRoom", bbox=(642506.0, 5357001.0, 642507.0, 5357002.0)) == 1
    assert all(f["findings"] == 0 for f in v3.features())
    assert v3.count_features(with_findings=True) == 0
    path = str(FIX / "ogc" / "historicalSuccession_CityGML_3.0_LOD2_Versioning.gml")
    with build_index(path, str(tmp_path / "lyon.sqlite")) as index:
        flagged = list(index.features(with_findings=True))
        assert sum(f["findings"] for f in flagged) == 4 and index.count_features(with_findings=True) == len(flagged)
        assert len(list(index.features(limit=2))) == 2 and index.count_features() == index.count()


def test_root_element_is_found_behind_a_comment_that_mentions_tags(tmp_path):
    # Found while building the export: the Lyon example starts with a comment that contains
    # "<tag>" and "<versionMember>"; the first of them was taken for the root element.
    from freecad.opengeobim.citygml.index import root_tag_name
    path = str(FIX / "ogc" / "historicalSuccession_CityGML_3.0_LOD2_Versioning.gml")
    spans, root, _ = member_spans(path)
    assert root == b"core:CityModel" and len(spans) == 4
    assert root_tag_name(b'<?xml version="1.0"?><!-- <a> --><!DOCTYPE x><r:Root x="1">') == b"r:Root"
    with build_index(path, str(tmp_path / "i.sqlite")) as index:
        assert index.source["root_tag"] == "core:CityModel"
        index.db.execute("UPDATE source SET path = path")           # keep the source current
        tops = [f["gml_id"] for f in index.features(top_level_only=True)]
        # reading by position works on its own: no fallback to streaming is needed
        import freecad.opengeobim.citygml.index as module
        original = module.stream
        calls = []

        def counting(source, *args):
            calls.append(isinstance(source, str))
            return original(source, *args)
        module.stream = counting
        try:
            assert sorted(index.read_members(tops)) == sorted(tops)
        finally:
            module.stream = original
        assert calls and not any(calls)                              # only fragments were parsed

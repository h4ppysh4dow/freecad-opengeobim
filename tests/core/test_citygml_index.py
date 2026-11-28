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

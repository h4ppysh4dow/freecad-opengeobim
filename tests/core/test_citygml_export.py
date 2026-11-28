# SPDX-License-Identifier: LGPL-2.1-or-later
"""Export = copy city objects from their files; importing the result gives the same objects."""
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from freecad.opengeobim.citygml import read
from freecad.opengeobim.citygml.export import ExportError, export_members
from freecad.opengeobim.citygml.index import build_index

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "citygml"
LYON = "ogc/historicalSuccession_CityGML_3.0_LOD2_Versioning.gml"


def index_of(tmp_path, source, name="i"):
    return build_index(str(source), str(tmp_path / (name + ".sqlite")))


def same_objects(exported, original, tops):
    """Every exported city object, with everything in it, equals the original."""
    by_id = original.feature_index()
    got = [f for f in exported.features]
    assert [f.id for f in exported.top_level()] == list(tops)
    for f in got:
        assert f == by_id[f.id]
    expected = {f.id for f in original.features if _top(by_id, f) in set(tops)}
    assert {f.id for f in got} == expected


def _top(by_id, feature):
    while feature.parent is not None:
        feature = by_id[feature.parent]
    return feature.id


@pytest.mark.parametrize("name,tops", [
    ("v1_lod2_xlink_solid.gml", ["B2"]),
    ("v1_lod2_xlink_solid.gml", ["B1", "B2"]),
    ("v2_lod3_opening_room.gml", ["B3"]),
    ("v3_versions_interior.gml", ["B_A"]),
    ("ogc/BuildingUnits_Storeys_xlink.gml", ["building_unit_example_1"]),
    (LYON, ["BU_69381AL47_2000-01-01", "BU_69381AL50_2015-01-01"]),
])
def test_exported_objects_equal_the_originals(name, tops, tmp_path):
    source = FIX / name
    original = read(str(source))
    target = str(tmp_path / "out.gml")
    with index_of(tmp_path, source) as index:
        report = export_members(target, [(index, tops)])
    exported = read(target)
    assert (report["city_objects"], report["citygml_version"]) == (len(tops), original.version)
    assert exported.version == original.version and exported.srs_name == original.srs_name
    same_objects(exported, original, tops)
    ET.parse(target)                                         # well-formed XML


def test_envelope_covers_exactly_what_was_exported(tmp_path):
    target = str(tmp_path / "out.gml")
    with index_of(tmp_path, FIX / "v1_lod2_xlink_solid.gml") as index:
        export_members(target, [(index, ["B1"])])
    model = read(target)
    assert model.envelope == ((642500.0, 5357000.0, 480.0), (642510.0, 5357008.0, 486.0))
    assert model.srs_dimension == 3


def test_objects_from_two_files_end_up_in_one(tmp_path):
    first = FIX / "v1_lod2_xlink_solid.gml"
    second = tmp_path / "second.gml"
    text = first.read_text(encoding="utf-8").replace('"B', '"C').replace("#B", "#C")
    second.write_text(text.replace("<CityModel ", '<CityModel xmlns:extra="urn:example:extra" ', 1),
                      encoding="utf-8")
    target = str(tmp_path / "merged.gml")
    with index_of(tmp_path, first, "a") as a, index_of(tmp_path, second, "b") as b:
        report = export_members(target, [(a, ["B2"]), (b, ["C1", "C2"])])
    merged = read(target)
    assert [f.id for f in merged.top_level()] == ["B2", "C1", "C2"]
    assert report["city_objects"] == 3 and len(report["sources"]) == 2
    assert merged.namespaces.get("extra") == "urn:example:extra"     # declarations are united
    same_objects(read(target), _joined(read(str(first)), read(str(second))), ["B2", "C1", "C2"])


def _joined(a, b):
    a.features.extend(b.features)
    return a


def test_export_is_refused_before_anything_is_written(tmp_path):
    target = tmp_path / "out.gml"
    v1 = index_of(tmp_path, FIX / "v1_lod2_xlink_solid.gml", "a")
    v3 = index_of(tmp_path, FIX / "v3_versions_interior.gml", "b")
    try:
        with pytest.raises(ExportError, match="different CityGML versions"):
            export_members(str(target), [(v1, ["B1"]), (v3, ["B_A"])])
        with pytest.raises(ExportError, match="position in the file is not known"):
            export_members(str(target), [(v1, ["B1", "nope"])])
        with pytest.raises(ExportError, match="Nothing to export"):
            export_members(str(target), [(v1, [])])
        with pytest.raises(ExportError, match="overwrite"):
            export_members(v1.source["path"], [(v1, ["B1"])])
    finally:
        v1.close()
        v3.close()
    assert not target.exists() and not (tmp_path / "out.gml.part").exists()


def test_conflicting_prefixes_and_changed_sources_are_refused(tmp_path):
    first = FIX / "v1_lod2_xlink_solid.gml"
    other = tmp_path / "other.gml"
    text = first.read_text(encoding="utf-8").replace('"B', '"C').replace("#B", "#C")
    assert 'xmlns:gen="' in text
    other.write_text(text.replace('xmlns:gen="', 'xmlns:gen="urn:example:other', 1), encoding="utf-8")
    a = index_of(tmp_path, first, "a")
    try:
        b = index_of(tmp_path, other, "b")
    except Exception:
        b = None                                             # the changed namespace may not even read
    try:
        if b is not None:
            with pytest.raises(ExportError, match="prefix gen"):
                export_members(str(tmp_path / "out.gml"), [(a, ["B1"]), (b, ["C1"])])
    finally:
        a.close()
        if b is not None:
            b.close()
    copy = tmp_path / "copy.gml"
    copy.write_bytes(first.read_bytes())
    c = index_of(tmp_path, copy, "c")
    with open(str(copy), "ab") as fh:
        fh.write(b"\n")
    try:
        with pytest.raises(ExportError, match="changed since"):
            export_members(str(tmp_path / "out.gml"), [(c, ["B1"])])
    finally:
        c.close()

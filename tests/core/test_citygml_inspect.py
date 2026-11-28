"""AP03.1 Semantischer Inspektor (Zusammenfassung, Textausgabe, JSON)."""

import json
from pathlib import Path

from freecad.opengeobim.citygml.inspect import format_text, main, summarize

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "citygml"


def test_summary_v1():
    s = summarize(str(FIX / "v1_lod2_xlink_solid.gml"))
    assert s["citygml_version"] == "1.0"
    c = s["counts"]
    assert c["top_level"] == {"Building": 2}
    assert c["features"] == {"Building": 2, "BuildingPart": 1}
    assert c["surfaces"] == {"GroundSurface": 1, "RoofSurface": 2, "WallSurface": 4}
    assert (c["surfaces_total"], c["polygons"], c["interior_rings"]) == (7, 7, 1)
    assert s["surface_area_m2"] == {"GroundSurface": 80.0, "RoofSurface": 96.0, "WallSurface": 213.0}
    assert s["geometries"] == {"lod2Solid (Solid)": {"count": 1, "own_polygons": 0, "refs": 6}}
    assert s["hierarchy"] == {"Building > BuildingPart": 1}
    attrs = s["attributes"]["Building"]
    assert attrs["count"] == 2
    assert attrs["thematic"]["function"] == {"count": 2, "fill": 1.0}
    assert attrs["thematic"]["address"] == {"count": 1, "fill": 0.5}
    assert attrs["generic"]["Gemeindeschluessel"]["fill"] == 0.5
    assert s["surface_attributes"]["WallSurface"]["generic"]["Flaeche"]["fill"] == 1.0
    area = s["checks"]["area_vs_Flaeche"]
    assert area["n"] == 7 and area["gt_1pct"] == 0 and area["median_rel"] < 1e-9
    assert s["checks"]["skipped"] == {"app:Appearance": 1}
    assert s["bbox"] == {"lower": [642500.0, 5357000.0, 480.0], "upper": [642519.0, 5357008.0, 486.0]}


def test_summary_v3_versions_and_hierarchy():
    s = summarize(str(FIX / "v3_versions_interior.gml"))
    assert s["citygml_version"] == "3.0"
    assert s["counts"]["features"] == {"Building": 2, "BuildingConstructiveElement": 1,
                                       "BuildingRoom": 2, "BuildingUnit": 1, "Storey": 1, "Window": 1}
    assert s["counts"]["surfaces"] == {"WallSurface": 2, "WindowSurface": 1}
    assert s["hierarchy"]["Storey > BuildingRoom"] == 2
    assert s["relations"] == {"BuildingUnit.buildingRoom": 2, "BuildingUnit.storey": 1}
    assert [v["tags"] for v in s["versions"]] == [["E"], ["A"]]
    assert s["transitions"] == [{"id": "VT_E_A", "from": "V_E", "to": "V_A", "type": "fork",
                                 "reason": "Innenraum-Hypothese A",
                                 "transactions": [{"type": "replace", "old": "B_E", "new": "B_A"}]}]
    assert s["counts"]["polygons"] == 17
    assert s["lod"] == {"features": {"0": 2, "2": 4}, "surfaces": {"2": 3}}


def test_cli_text_and_json_are_deterministic(capsys):
    path = str(FIX / "v3_versions_interior.gml")
    assert main([path]) == 0
    text1 = capsys.readouterr().out
    main([path])
    assert capsys.readouterr().out == text1
    assert "CityGML      3.0" in text1
    assert "V_E → V_A (fork)" in text1
    assert "Storey > BuildingRoom 2" in text1
    main([path, "--json"])
    data = json.loads(capsys.readouterr().out)
    assert data == json.loads(json.dumps(summarize(path)))
    assert format_text(data).splitlines()[1] == "CityGML      3.0"

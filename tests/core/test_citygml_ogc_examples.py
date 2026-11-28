"""Gegenprobe mit offiziellen OGC-Beispielen (tests/fixtures/citygml/ogc, MIT)."""

from collections import Counter
from pathlib import Path

from freecad.opengeobim.citygml.reader import read

OGC = Path(__file__).resolve().parents[1] / "fixtures" / "citygml" / "ogc"


def test_storeys_rooms_units():
    model = read(OGC / "BuildingUnits_Storeys_xlink.gml")
    assert model.version == "3.0"
    types = Counter(f.type for f in model.features)
    assert types["Building"] == 1
    assert types["Storey"] == 2
    assert types["BuildingRoom"] == 3
    assert types["BuildingUnit"] == 2


def test_historical_succession_versioning():
    model = read(OGC / "historicalSuccession_CityGML_3.0_LOD2_Versioning.gml")
    assert len(model.versions) == 2
    assert {v.tag for v in model.versions} == {"v1.0", "v2.0"}
    assert len(model.transitions) == 1
    assert model.transitions[0].type == "historicalSuccession"

# SPDX-License-Identifier: LGPL-2.1-or-later
from freecad.opengeobim.naming import RESERVED, UniqueNames, identifier, property_name


def test_identifier_is_ascii_and_keeps_meaning():
    assert identifier("Fläche") == "Flaeche"
    assert identifier("Straße 1-a") == "Strasse_1_a"
    assert identifier("2000-01-01") == "_2000_01_01"
    assert identifier("§§", fallback="Building") == "Building"
    assert identifier("日本").isidentifier()


def test_property_name_starts_upper_case():
    assert property_name("measuredHeight") == "MeasuredHeight"
    assert property_name("Flaeche", "Gen_") == "Gen_Flaeche"
    assert property_name("1st") == "_1st"


def test_unique_names_never_return_a_builtin_property():
    names = UniqueNames()
    assert names.claim("Label") == "Label_2"
    assert names.claim("Label") == "Label_3"
    assert names.claim("Height") == "Height"
    assert names.claim("Height") == "Height_2"
    assert {"Shape", "Group", "Placement", "Visibility"} <= RESERVED

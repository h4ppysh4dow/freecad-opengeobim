# SPDX-License-Identifier: LGPL-2.1-or-later
"""Integration tests inside FreeCAD:  freecadcmd tests/freecad/run.py

The add-on must be installed (or linked) in FreeCAD's Mod directory, exactly as
a user has it. ``tools/test.sh freecad`` does this in a container.
"""
import json
import os
import sys
import tempfile
import unittest

import FreeCAD

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(os.path.dirname(HERE), "fixtures", "citygml")
MM2_PER_M2 = 1e6


def fixture(name):
    return os.path.join(FIXTURES, name)


def by_gml_id(doc, gml_id):
    found = [o for o in doc.Objects if getattr(o, "GmlId", None) == gml_id]
    assert len(found) == 1, "%s: %d objects" % (gml_id, len(found))
    return found[0]


class ImportTest(unittest.TestCase):
    def setUp(self):
        from freecad.opengeobim import importer, scene
        self.importer, self.scene = importer, scene
        self.doc = FreeCAD.newDocument("T")

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def run_import(self, name, **options):
        return self.importer.import_citygml(fixture(name), self.doc, self.scene.Options(**options))

    def root(self):
        (root,) = [o for o in self.doc.Objects if "OriginEasting" in o.PropertiesList]
        return root

    def test_file_type_is_registered(self):
        self.assertEqual(FreeCAD.getImportType("gml"), ["freecad.opengeobim.importer"])

    def test_v1_tree_shapes_and_typed_properties(self):
        report = self.run_import("v1_lod2_xlink_solid.gml")
        root = self.root()
        self.assertEqual((root.CityGMLVersion, root.OriginEasting, root.OriginNorthing),
                         ("1.0", 642000.0, 5357000.0))
        self.assertEqual([o.GmlId for o in root.Group], ["B1", "B2"])
        b1 = by_gml_id(self.doc, "B1")
        self.assertEqual(b1.TypeId, "App::DocumentObjectGroup")
        self.assertEqual(b1.Label, "Building B1")
        self.assertIsInstance(b1.MeasuredHeight, float)
        self.assertIsInstance(b1.StoreysAboveGround, int)
        self.assertEqual(b1.getGroupOfProperty("MeasuredHeight"), "Attributes")
        self.assertIn("ReadOnly", b1.getEditorMode("MeasuredHeight"))
        self.assertEqual(len(b1.Group), 6)
        for surface in b1.Group:
            self.assertEqual(surface.TypeId, "Part::Feature")
            self.assertTrue(surface.Shape.isValid())
            self.assertEqual(len(surface.Shape.Faces), 1)
            self.assertAlmostEqual(surface.Shape.Area / MM2_PER_M2, surface.ComputedArea, places=6)
            box = surface.Shape.BoundBox                    # local millimetres, not UTM
            self.assertLess(max(abs(box.XMax), abs(box.YMax)), 1e6)
        part = by_gml_id(self.doc, "B2_P1")
        self.assertEqual(part.getParentGroup().GmlId, "B2")
        self.assertEqual(report["shapes"]["faces_failed"], 0)
        self.assertEqual(json.loads(root.ImportReport)["city_objects"], 2)

    def test_world_coordinates_are_recoverable(self):
        self.run_import("v1_lod2_xlink_solid.gml")
        root = self.root()
        ground = by_gml_id(self.doc, "B1_G")
        box = ground.Shape.BoundBox
        self.assertAlmostEqual(box.XMin / 1000.0 + root.OriginEasting, 642500.0, places=6)
        self.assertAlmostEqual(box.YMin / 1000.0 + root.OriginNorthing, 5357000.0, places=6)
        self.assertAlmostEqual(box.ZMin / 1000.0 + root.OriginHeight, 480.0, places=6)

    def test_solids_option_reports_an_open_solid_honestly(self):
        # The south wall of B1 has a window hole, so its six faces do not close.
        report = self.run_import("v1_lod2_xlink_solid.gml", solids=True)
        (solid,) = [o for o in self.doc.Objects if getattr(o, "GeometryProperty", "") == "lod2Solid"]
        self.assertFalse(solid.ClosedSolid)
        self.assertEqual(solid.ComputedVolume, 0.0)
        self.assertEqual(len(solid.Shape.Faces), 6)
        self.assertFalse(solid.Visibility)                      # repeats the thematic surfaces
        self.assertEqual((report["shapes"]["solids_closed"], report["shapes"]["solids_open"]), (0, 1))

    def test_closed_solid_has_the_volume_of_the_box(self):
        self.run_import("v3_versions_interior.gml")
        solid = [o for o in by_gml_id(self.doc, "B_E").Group
                 if getattr(o, "GeometryProperty", "") == "lod2Solid"][0]
        self.assertTrue(solid.ClosedSolid and solid.Visibility)
        self.assertEqual(solid.Shape.ShapeType, "Solid")
        self.assertAlmostEqual(solid.ComputedVolume, 10.0 * 8.0 * 6.0, places=6)

    def test_merge_surfaces_option(self):
        self.run_import("v1_lod2_xlink_solid.gml", merge_surfaces=True)
        b1 = by_gml_id(self.doc, "B1")
        walls = [o for o in b1.Group if o.SurfaceType == "WallSurface"]
        self.assertEqual(len(b1.Group), 3)
        self.assertEqual(len(walls[0].Shape.Faces), 4)
        self.assertEqual(len(walls[0].SurfaceIds), 4)

    def test_v2_opening_room_and_hole(self):
        report = self.run_import("v2_lod3_opening_room.gml")
        window = by_gml_id(self.doc, "B3_WIN")
        self.assertEqual(window.ParentSurface, "B3_S")
        wall = by_gml_id(self.doc, "B3_S")
        self.assertEqual(len(wall.Shape.Faces[0].Wires), 2)     # the wall has a hole for the window
        self.assertAlmostEqual(wall.Shape.Area / MM2_PER_M2, wall.ComputedArea, places=6)
        room = by_gml_id(self.doc, "B3_R1")
        self.assertEqual(room.getParentGroup().GmlId, "B3")
        self.assertEqual(report["citygml_version"], "2.0")

    def test_v3_versions_link_their_members(self):
        report = self.run_import("v3_versions_interior.gml")
        self.assertEqual((report["versions"], report["citygml_version"]), (2, "3.0"))
        versions = {o.GmlId: o for o in self.doc.Objects if "Members" in o.PropertiesList}
        self.assertEqual(sorted(versions), ["V_A", "V_E"])
        self.assertEqual([m.GmlId for m in versions["V_A"].Members], ["B_A"])
        self.assertEqual(versions["V_A"].MissingMembers, [])
        self.assertEqual(versions["V_E"].Tags, ["E"])
        storey = by_gml_id(self.doc, "B_A_st0")
        self.assertEqual([o.GmlId for o in storey.Group], ["B_A_r0", "B_A_r1"])
        unit = by_gml_id(self.doc, "B_A_unit1")
        self.assertEqual(unit.BuildingRoom, ["B_A_r0", "B_A_r1"])

    def test_show_version_toggles_members_and_keeps_default_hidden(self):
        from freecad.opengeobim import versions
        self.run_import("v3_versions_interior.gml")
        (holder,) = versions.holders(self.doc)
        by_tag = {v.Tags[0]: v for v in versions.versions_of(holder)}
        e, a = by_gml_id(self.doc, "B_E"), by_gml_id(self.doc, "B_A")
        room = by_gml_id(self.doc, "B_A_r0")
        versions.show(holder, by_tag["E"])
        self.assertEqual((e.Visibility, a.Visibility, room.Visibility), (True, False, False))
        self.assertFalse(any(o.Visibility for o in room.Group))
        self.assertEqual(holder.ActiveVersion, "V_E")
        versions.show(holder, by_tag["A"])
        self.assertEqual((e.Visibility, a.Visibility, room.Visibility), (False, True, True))
        self.assertEqual(versions.holder_of(by_tag["A"]).Name, holder.Name)
        versions.show(holder, None)
        self.assertTrue(e.Visibility and a.Visibility)
        self.assertEqual(holder.ActiveVersion, "")

    def test_default_hidden_shapes_stay_hidden_when_a_version_is_shown(self):
        from freecad.opengeobim import versions
        self.run_import("ogc/historicalSuccession_CityGML_3.0_LOD2_Versioning.gml", solids=True)
        (holder,) = versions.holders(self.doc)
        first, second = versions.versions_of(holder)
        versions.show(holder, second)
        versions.show(holder, first)
        solids = [o for o in self.doc.Objects if getattr(o, "GeometryProperty", "") == "lod2Solid"]
        self.assertTrue(solids and all(o.HiddenByDefault and not o.Visibility for o in solids))
        shown = [m.GmlId for m in first.Members]
        for member in second.Members:
            self.assertEqual(member.Visibility, member.GmlId in shown)

    def test_ogc_examples(self):
        report = self.run_import("ogc/BuildingUnits_Storeys_xlink.gml")
        self.assertEqual(report["shapes"]["faces_failed"], 0)
        self.assertEqual(report["plan"]["features"]["BuildingRoom"], 3)
        report = self.run_import("ogc/historicalSuccession_CityGML_3.0_LOD2_Versioning.gml", solids=True)
        shapes = report["shapes"]
        self.assertEqual(shapes["faces_failed"], 0)
        self.assertGreater(shapes["faces_fitted"], 0)           # real, slightly non-planar data
        self.assertEqual(report["version_transitions"], 1)
        transition = [o for o in self.doc.Objects if "TransitionType" in o.PropertiesList][0]
        self.assertEqual(transition.TransitionType, "historicalSuccession")
        self.assertEqual((transition.From.Tags, transition.To.Tags), (["v1.0"], ["v2.0"]))
        self.assertTrue(report["warnings"])                     # second file, far from the origin

    def test_second_import_shares_the_origin(self):
        self.run_import("v1_lod2_xlink_solid.gml")
        self.run_import("v2_lod3_opening_room.gml")
        roots = [o for o in self.doc.Objects if "OriginEasting" in o.PropertiesList]
        self.assertEqual(len(roots), 2)
        self.assertEqual(len({(r.OriginEasting, r.OriginNorthing, r.OriginHeight) for r in roots}), 1)

    def test_saved_file_reopens_with_semantics(self):
        self.run_import("v3_versions_interior.gml")
        path = os.path.join(tempfile.mkdtemp(), "roundtrip.FCStd")
        self.doc.saveAs(path)
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = FreeCAD.openDocument(path)
        building = by_gml_id(self.doc, "B_A")
        self.assertEqual(building.FeatureType, "bldg:Building")
        self.assertIsInstance(building.StoreysAboveGround, int)
        version = by_gml_id(self.doc, "V_A")
        self.assertEqual([m.GmlId for m in version.Members], ["B_A"])
        self.assertTrue(by_gml_id(self.doc, "B_A_ws").Shape.isValid())

    def test_findings_are_attached_to_features_and_stored_in_the_report(self):
        from freecad.opengeobim.citygml.checks import Settings
        report = self.importer.import_citygml(
            fixture("ogc/historicalSuccession_CityGML_3.0_LOD2_Versioning.gml"), self.doc,
            self.scene.Options(), Settings())
        n = report["checks"]["non-planar-polygon"]
        self.assertGreater(n, 0)
        stored = json.loads(self.root().CheckReport)
        self.assertEqual((stored["counts"], stored["stored"]), (report["checks"], n))
        rule, feature_id, _object_id, message, value = stored["findings"][0]
        self.assertEqual(rule, "non-planar-polygon")
        feature = by_gml_id(self.doc, feature_id)
        self.assertIn(message, feature.CheckFindings)
        self.assertGreater(value, 0.01)
        attached = sum(len(o.CheckFindings) for o in self.doc.Objects
                       if "CheckFindings" in o.PropertiesList)
        self.assertEqual(attached, n)

    def test_clean_file_has_an_empty_check_report(self):
        report = self.run_import("v3_versions_interior.gml")
        self.assertEqual(report["checks"], {})
        self.assertEqual(json.loads(self.root().CheckReport)["findings"], [])
        self.assertFalse(any("CheckFindings" in o.PropertiesList for o in self.doc.Objects))

    def test_specification_links_for_objects(self):
        from freecad.opengeobim import links
        base = "https://docs.ogc.org/is/20-010/20-010.html"
        self.run_import("v3_versions_interior.gml")
        self.assertEqual(links.specification_url(by_gml_id(self.doc, "B_A_r0")),
                         base + "#BuildingRoom-section")
        self.assertEqual(links.specification_url(by_gml_id(self.doc, "B_A_ws")),
                         base + "#WallSurface-section")
        self.assertEqual(links.specification_url(by_gml_id(self.doc, "V_A")),
                         base + "#Version-section")
        self.assertEqual(links.specification_url(self.root()), base + "#CityModel-section")
        box = self.doc.addObject("Part::Feature", "Foreign")
        self.assertIsNone(links.specification_url(box))
        self.run_import("v1_lod2_xlink_solid.gml")
        self.assertTrue(links.specification_url(by_gml_id(self.doc, "B1")).endswith("28802"))

    def test_overview_meshes_map_facets_to_city_objects(self):
        from freecad.opengeobim import fc_overview
        report = self.run_import("ogc/historicalSuccession_CityGML_3.0_LOD2_Versioning.gml",
                                 overview=True)
        meshes = [o for o in self.doc.Objects if fc_overview.is_overview(o)]
        self.assertEqual(sorted(o.SurfaceType for o in meshes),
                         ["GroundSurface", "RoofSurface", "WallSurface"])
        self.assertEqual(len(self.doc.Objects), 1 + 1 + 3)          # Raw, root group, three meshes
        self.assertEqual(report["overview"]["failed_polygons"], 0)
        self.assertEqual(sum(o.Mesh.CountFacets for o in meshes), report["overview"]["triangles"])
        buildings = {"BU_69381AL47_2000-01-01", "BU_69381AL49_2000-01-01",
                     "BU_69381AL49_2015-01-01", "BU_69381AL50_2015-01-01"}
        for mesh in meshes:
            self.assertTrue(mesh.FacetIndexValid)
            self.assertEqual(set(mesh.FeatureIds), buildings)
            owners = [fc_overview.feature_at(mesh, i) for i in range(mesh.Mesh.CountFacets)]
            self.assertNotIn(None, owners)
            for gml_id in buildings:
                first, end = fc_overview.facet_range(mesh, gml_id)
                self.assertEqual(set(owners[first:end]), {gml_id})
                self.assertEqual(owners.count(gml_id), end - first)
            self.assertIsNone(fc_overview.feature_at(mesh, mesh.Mesh.CountFacets))
        # the area of the roof mesh equals the roof area of the CAD import
        roof = [o for o in meshes if o.SurfaceType == "RoofSurface"][0]
        other = FreeCAD.newDocument("Cad")
        try:
            self.importer.import_citygml(
                fixture("ogc/historicalSuccession_CityGML_3.0_LOD2_Versioning.gml"), other,
                self.scene.Options())
            cad = sum(o.ComputedArea for o in other.Objects
                      if getattr(o, "SurfaceType", "").endswith("RoofSurface"))
        finally:
            FreeCAD.closeDocument(other.Name)
        self.assertAlmostEqual(roof.Mesh.Area / MM2_PER_M2, cad, delta=cad * 2e-3)

    def test_facets_that_collapse_in_single_precision_do_not_shift_the_index(self):
        # Found in review: 20 km from the origin a 1 mm edge collapses in single precision;
        # the mesh kernel drops that facet and every later facet index would be off by one.
        from freecad.opengeobim import fc_overview
        from freecad.opengeobim.scene import FeatureNode, ShapeNode
        far = 20000.0

        def node(gml_id, x, tiny):
            rings = [[(x, 0.0, 0.0), (x + (0.0005 if tiny else 5.0), 0.0, 0.0), (x, 5.0, 0.0)]]
            good = [[(x, 10.0, 0.0), (x + 5.0, 10.0, 0.0), (x, 15.0, 0.0)]]
            shape = ShapeNode(gml_id, gml_id, "surface", "RoofSurface", 2, [rings, good])
            return FeatureNode(gml_id, gml_id, gml_id, "Building", shapes=[shape])
        builder = fc_overview.OverviewBuilder()
        builder.add(node("A", far, True))          # first facet of A collapses
        builder.add(node("B", far + 10.0, False))
        root = self.doc.addObject("App::DocumentObjectGroup", "R")
        (mesh,) = builder.build(self.doc, root)
        self.assertTrue(mesh.FacetIndexValid)
        self.assertEqual((mesh.Mesh.CountFacets, builder.triangles), (3, 3))
        self.assertEqual([fc_overview.feature_at(mesh, i) for i in range(3)], ["A", "B", "B"])
        self.assertEqual(fc_overview.facet_range(mesh, "A"), (0, 1))
        self.assertEqual(fc_overview.facet_range(mesh, "B"), (1, 3))

    def test_pick_point_leads_to_the_city_object(self):
        from freecad.opengeobim import fc_overview
        self.run_import("v1_lod2_xlink_solid.gml", overview=True)
        roof = [o for o in self.doc.Objects
                if fc_overview.is_overview(o) and o.SurfaceType == "RoofSurface"][0]
        self.assertEqual(sorted(roof.FeatureIds), ["B1", "B2"])
        for gml_id in roof.FeatureIds:
            first, _end = fc_overview.facet_range(roof, gml_id)
            a, b, c = roof.Mesh.Facets[first].Points
            centre = tuple((a[k] + b[k] + c[k]) / 3.0 for k in range(3))
            self.assertEqual(fc_overview.feature_at_point(roof, centre, (0.3, 0.2, -1.0)), gml_id)
        self.assertIsNone(fc_overview.feature_at_point(roof, (-1e6, -1e6, 0.0), (0.0, 0.0, -1.0)))

    def test_details_are_loaded_from_the_index_and_leave_the_overview(self):
        from freecad.opengeobim import details, fc_overview
        self.run_import("ogc/historicalSuccession_CityGML_3.0_LOD2_Versioning.gml", overview=True)
        root = self.root()
        self.assertTrue(os.path.exists(root.IndexFile))
        meshes = {o.SurfaceType: o for o in self.doc.Objects if fc_overview.is_overview(o)}
        before = {k: (o.Mesh.CountFacets, o.Mesh.Area) for k, o in meshes.items()}
        top = "BU_69381AL50_2015-01-01"
        own = {k: fc_overview.facet_range(o, top) for k, o in meshes.items()}
        (created,) = details.load_details(root, [top])
        self.assertEqual((created.GmlId, created.FeatureType), (top, "bldg:Building"))
        self.assertEqual(created.getParentGroup().Label, "Details - " + root.Label)
        self.assertEqual(details.loaded(root), [top])
        part = by_gml_id(self.doc, "BU_69381AL50_1")
        self.assertTrue(part.CheckFindings)                     # findings come from the index
        roofs = [o for o in part.Group if o.SurfaceType.endswith("RoofSurface")]
        self.assertEqual(len(roofs), 6)
        self.assertTrue(all(o.Shape.isValid() for o in part.Group if hasattr(o, "Shape")))
        for kind, mesh in meshes.items():
            first, end = own[kind]
            self.assertEqual(mesh.Mesh.CountFacets, before[kind][0] - (end - first))
            self.assertTrue(mesh.FacetIndexValid)
            self.assertNotIn(top, mesh.FeatureIds)
            self.assertIsNone(fc_overview.facet_range(mesh, top))
            for gml_id in mesh.FeatureIds:                      # the others still map to themselves
                a, b = fc_overview.facet_range(mesh, gml_id)
                self.assertEqual({fc_overview.feature_at(mesh, i) for i in range(a, b)}, {gml_id})
        roof_cad = sum(o.ComputedArea for o in roofs)
        self.assertAlmostEqual((before["RoofSurface"][1] - meshes["RoofSurface"].Mesh.Area) / MM2_PER_M2,
                               roof_cad, delta=roof_cad * 2e-3)
        self.assertEqual(details.load_details(root, [top, None]), [])   # already loaded

    def test_old_overview_rejects_the_index_of_a_newer_import(self):
        # Found in review: the index is cached per file path. After the file is replaced and
        # imported again, the index is "current" but no longer describes the older overview.
        import shutil
        from freecad.opengeobim import details
        copy = os.path.join(tempfile.mkdtemp(), "tile.gml")
        shutil.copy(fixture("v1_lod2_xlink_solid.gml"), copy)
        self.importer.import_citygml(copy, self.doc, self.scene.Options(overview=True))
        old_root = self.root()
        shutil.copy(fixture("v2_lod3_opening_room.gml"), copy)
        os.utime(copy, (1, 1))
        newer = FreeCAD.newDocument("Newer")
        try:
            self.importer.import_citygml(copy, newer, self.scene.Options(overview=True))
            new_root = [o for o in newer.Objects if "IndexFile" in o.PropertiesList][0]
            self.assertEqual(old_root.IndexFile, new_root.IndexFile)
            self.assertNotEqual(old_root.IndexStamp, new_root.IndexStamp)
            with self.assertRaises(details.DetailsError):
                details.load_details(old_root, ["B1"])
            self.assertEqual(len(details.load_details(new_root, ["B3"])), 1)
        finally:
            FreeCAD.closeDocument(newer.Name)

    def test_building_that_cannot_be_built_completely_stays_in_the_overview(self):
        # Found in review: if a polygon cannot become a CAD face, removing the building from
        # the overview would make that polygon disappear from the screen.
        from freecad.opengeobim import details, fc_overview, fc_shapes
        self.run_import("v1_lod2_xlink_solid.gml", overview=True)
        root = self.root()
        meshes = [o for o in self.doc.Objects if fc_overview.is_overview(o)]
        before = {o.Name: o.Mesh.CountFacets for o in meshes}
        original = fc_shapes.make_face
        calls = []

        def failing(rings, stats):
            calls.append(1)
            if len(calls) == 1:                 # the first polygon cannot be built
                stats.faces_failed += 1
                return None
            return original(rings, stats)
        fc_shapes.make_face = failing
        try:
            created = details.load_details(root, ["B1"])
        finally:
            fc_shapes.make_face = original
        self.assertEqual(len(created), 1)
        self.assertEqual({o.Name: o.Mesh.CountFacets for o in meshes}, before)
        self.assertEqual(details.loaded(root), ["B1"])
        self.assertEqual(details.load_details(root, ["B2"])[0].GmlId, "B2")     # a clean one
        self.assertLess(sum(o.Mesh.CountFacets for o in meshes), sum(before.values()))

    def test_overview_warns_about_versions_and_indexes_them(self):
        from freecad.opengeobim.citygml.index import Index
        report = self.run_import("v3_versions_interior.gml", overview=True)
        self.assertTrue(any("versions" in w for w in report["warnings"]))
        with Index(self.root().IndexFile) as index:
            self.assertEqual([v["tags"] for v in index.versions()], [["E"], ["A"]])

    def test_full_import_gets_an_index_on_demand_and_features_are_found(self):
        from freecad.opengeobim import details
        self.run_import("v3_versions_interior.gml")
        root = self.root()
        self.assertNotIn("IndexFile", root.PropertiesList)
        with details.open_index(root) as index:
            self.assertEqual(index.count(), 8)
            row = index.feature("B_A_r0")
        self.assertTrue(os.path.exists(root.IndexFile) and root.IndexStamp)
        room = details.show_feature(root, row["gml_id"], row["top"])
        self.assertEqual((room.GmlId, room.Label), ("B_A_r0", "BuildingRoom Wohnen"))
        self.assertIsNone(details.show_feature(root, "unknown", "unknown"))
        with self.assertRaises(details.DetailsError):
            details.load_details(root, ["B_A"])              # nothing to load: all is there

    def test_show_feature_loads_details_in_an_overview(self):
        from freecad.opengeobim import details
        self.run_import("v3_versions_interior.gml", overview=True)
        root = self.root()
        self.assertIsNone(details.find_object(root, "B_A_r1"))
        room = details.show_feature(root, "B_A_r1", "B_A")
        self.assertEqual(room.GmlId, "B_A_r1")
        self.assertEqual(details.loaded(root), ["B_A"])

    def test_selection_modes_area_invert_and_collections(self):
        from freecad.opengeobim import fc_selection as sel
        self.assertEqual(sel.combine(["a", "b"], ["b", "c"], sel.ADD), ["a", "b", "c"])
        self.assertEqual(sel.combine(["a", "b"], ["b", "c"], sel.REMOVE), ["a"])
        self.assertEqual(sel.combine(["a", "b"], ["b", "c"], sel.TOGGLE), ["a", "c"])
        self.assertEqual(sel.combine(["a", "b"], ["c", "c", None], sel.REPLACE), ["c"])
        self.run_import("v1_lod2_xlink_solid.gml", overview=True)      # B1 x 500..510, B2 further east
        self.run_import("v3_versions_interior.gml", overview=True)     # B_E, B_A x 500..510
        v1, v3 = sel.models(self.doc)
        self.assertEqual(sel.universe(v1), ["B1", "B2"])
        west = (642499.0, 5356999.0, 642511.0, 5357009.0)
        self.assertEqual(sel.select_area(self.doc, west), 3)
        self.assertEqual((sel.selected(v1), sel.selected(v3)), (["B1"], ["B_E", "B_A"]))
        self.assertEqual(sel.count(self.doc), 3)
        # touching counts; "inside only" does not accept a building that sticks out
        edge = (642505.0, 5356999.0, 642600.0, 5357009.0)
        sel.clear(self.doc)
        self.assertEqual(sel.select_area(self.doc, edge), 4)
        sel.clear(self.doc)
        self.assertEqual(sel.select_area(self.doc, edge, inside_only=True), 1)
        self.assertEqual(sel.selected(v1), ["B2"])
        sel.invert_all(self.doc)
        self.assertEqual((sel.selected(v1), sel.selected(v3)), (["B1"], ["B_E", "B_A"]))
        self.assertEqual(sel.save_collection(self.doc, " west "), 3)
        sel.select_area(self.doc, west, sel.REMOVE)
        self.assertEqual(sel.count(self.doc), 0)
        self.assertEqual(sel.collections(self.doc), {"west": 3})
        self.assertEqual(sel.recall_collection(self.doc, "west"), 3)
        self.assertEqual(sel.selected(v3), ["B_E", "B_A"])
        sel.delete_collection(self.doc, "west")
        self.assertEqual(sel.collections(self.doc), {})
        with self.assertRaises(ValueError):
            sel.save_collection(self.doc, "  ")
        bbox = sel.world_bbox(v1, (510000.0, 8000.0, 0.0), (500000.0, 0.0, 0.0))
        self.assertEqual(bbox, (642500.0, 5357000.0, 642510.0, 5357008.0))

    def test_highlight_keeps_facets_and_follows_loaded_details(self):
        from freecad.opengeobim import details, fc_overview, fc_selection as sel
        self.run_import("ogc/historicalSuccession_CityGML_3.0_LOD2_Versioning.gml", overview=True)
        root = self.root()
        meshes = [o for o in self.doc.Objects if fc_overview.is_overview(o)]
        before = {o.Name: [tuple(f.Points) for f in o.Mesh.Facets] for o in meshes}
        a, b = "BU_69381AL47_2000-01-01", "BU_69381AL50_2015-01-01"
        sel.select(root, [a, b])
        for o in meshes:
            self.assertEqual(o.Mesh.countSegments(), 2)         # selected, and everything else
            ranges = [fc_overview.facet_range(o, i) for i in (a, b)]
            expected = [i for first, end in ranges for i in range(first, end)]
            self.assertEqual(sorted(o.Mesh.getSegment(0)), sorted(expected))
            self.assertEqual(sorted(list(o.Mesh.getSegment(0)) + list(o.Mesh.getSegment(1))),
                             list(range(o.Mesh.CountFacets)))
        sel.select(root, [a], sel.REMOVE)                       # changing never piles up segments
        sel.select(root, [a], sel.ADD)
        self.assertTrue(all(o.Mesh.countSegments() == 2 for o in meshes))
        self.assertEqual({o.Name: [tuple(f.Points) for f in o.Mesh.Facets] for o in meshes}, before)
        details.load_details(root, [b])                         # its facets leave the overview
        for o in meshes:
            first, end = fc_overview.facet_range(o, a)
            self.assertEqual(sorted(o.Mesh.getSegment(0)), list(range(first, end)))
            self.assertTrue(o.FacetIndexValid)
        sel.clear(self.doc)
        self.assertTrue(all(o.Mesh.countSegments() == 0 for o in meshes))
        self.assertEqual(sel.selected(root), [])

    def test_loaded_details_are_part_of_the_selection(self):
        # Everything in a selected area is selected - buildings still in the overview and
        # buildings already loaded as CAD objects alike.
        from freecad.opengeobim import details, fc_overview, fc_selection as sel
        self.run_import("ogc/historicalSuccession_CityGML_3.0_LOD2_Versioning.gml", overview=True)
        root = self.root()
        loaded_id = "BU_69381AL50_2015-01-01"
        details.load_details(root, [loaded_id])
        self.assertEqual(sel.highlighted_objects(root), [])
        with details.open_index(root) as index:
            box = index.source
        everything = (box["xmin"] - 1, box["ymin"] - 1, box["xmax"] + 1, box["ymax"] + 1) \
            if box["xmin"] is not None else (-1e12, -1e12, 1e12, 1e12)
        self.assertEqual(sel.select_area(self.doc, everything), 4)
        self.assertIn(loaded_id, sel.selected(root))
        self.assertEqual(len(sel.selected(root)), 4)
        shapes = details.shapes_by_top(root)
        self.assertEqual(list(shapes), [loaded_id])
        self.assertEqual(len(shapes[loaded_id]), 17)            # 6 roofs, 10 walls, 1 ground
        self.assertEqual(sel.highlighted_objects(root), sorted(o.Name for o in shapes[loaded_id]))
        # a click on any part of a loaded building means that building
        part = by_gml_id(self.doc, "BU_69381AL50_1")
        self.assertEqual(details.top_of(part), loaded_id)
        self.assertEqual(details.top_of(part.Group[0]), loaded_id)
        self.assertEqual(details.top_of(by_gml_id(self.doc, loaded_id)), loaded_id)
        self.assertIsNone(details.top_of(root))
        sel.select(root, [loaded_id], sel.TOGGLE)
        self.assertEqual(sel.highlighted_objects(root), [])
        # a building that is selected first and loaded afterwards stays selected and marked
        other = "BU_69381AL47_2000-01-01"
        self.assertIn(other, sel.selected(root))
        details.load_details(root, [other])
        self.assertIn(other, sel.selected(root))
        self.assertTrue(sel.highlighted_objects(root))
        sel.invert(root)
        self.assertEqual(sel.selected(root), [loaded_id])

    def test_full_import_objects_are_selectable_too(self):
        from freecad.opengeobim import details, fc_selection as sel
        self.run_import("v1_lod2_xlink_solid.gml")
        root = self.root()
        self.assertEqual(sel.select_area(self.doc, (642499.0, 5356999.0, 642511.0, 5357009.0)), 1)
        self.assertEqual(sel.selected(root), ["B1"])
        self.assertEqual(len(sel.highlighted_objects(root)), 6)
        self.assertEqual(details.top_of(by_gml_id(self.doc, "B2_P1")), "B2")

    def test_create_set_moves_buildings_into_one_flat_set(self):
        from freecad.opengeobim import details, fc_overview, fc_selection as sel, model_data, sets
        from freecad.opengeobim.fc_document import CONTAINER_PROPERTY
        self.run_import("ogc/historicalSuccession_CityGML_3.0_LOD2_Versioning.gml", overview=True)
        self.run_import("v1_lod2_xlink_solid.gml", overview=True)
        lyon, v1 = sel.models(self.doc)
        raw = lyon.getParentGroup()
        self.assertEqual((raw.Label, getattr(raw, CONTAINER_PROPERTY)), ("Raw", "Raw"))
        self.assertEqual(v1.getParentGroup().Name, raw.Name)        # one Raw group for all files
        self.assertTrue(sets.is_raw(lyon))
        a, b, c, d = sel.universe(lyon)

        def meshes(root):
            return {o.SurfaceType: o for o in root.Group if fc_overview.is_overview(o)}

        def facet_points(mesh, gml_id):
            first, end = fc_overview.facet_range(mesh, gml_id)
            return [tuple(mesh.Mesh.Facets[i].Points) for i in range(first, end)]
        before = {(kind, i): facet_points(m, i) for root in (lyon, v1)
                  for kind, m in meshes(root).items() for i in m.FeatureIds}
        total_before = sum(m.Mesh.CountFacets for root in (lyon, v1) for m in meshes(root).values())
        details.load_details(lyon, [a])                             # a is loaded as CAD objects
        loaded_shapes = len(details.shapes_by_top(lyon)[a])
        loaded_facets = sum(len(v) for (kind, i), v in before.items() if i == a)
        sel.select(lyon, [a, b])
        sel.select(v1, ["B2"])
        self.assertEqual([(r.Label, n) for r, n in sets.scope(self.doc)],
                         [(lyon.Label, 2), (v1.Label, 1)])
        with self.assertRaises(ValueError):
            sets.create_set(self.doc, "  ")
        target = sets.create_set(self.doc, "Old town")

        # one flat model: meshes per surface type and Details, nothing per file
        self.assertEqual((target.Label, target.SetName, target.getParentGroup().Label),
                         ("Old town", "Old town", "Sets"))
        self.assertEqual(sorted(o.Label.split(" (")[0] for o in target.Group),
                         ["Details - Old town", "GroundSurface", "RoofSurface", "WallSurface"])
        self.assertFalse(sets.is_raw(target))
        self.assertEqual(sets.set_models(self.doc), [target])
        # it remembers its sources and where each building comes from
        self.assertEqual([s.path for s in model_data.sources(target)], [lyon.SourceFile, v1.SourceFile])
        self.assertEqual(model_data.member_sources(target), {a: 0, b: 0, "B2": 1})
        self.assertEqual((sel.universe(target), sel.universe(lyon), sel.universe(v1)),
                         ([a, b, "B2"], [c, d], ["B1"]))
        self.assertEqual(sel.count(self.doc), 0)
        # nothing is copied or lost: every facet is in exactly one place, unchanged
        after = meshes(target)
        self.assertEqual(list(after["RoofSurface"].FeatureIds), [b, "B2"])      # a is loaded
        self.assertEqual(list(after["WallSurface"].FeatureIds), [b])            # B2 has no walls
        for kind, mesh in after.items():
            self.assertTrue(mesh.FacetIndexValid)
            for gml_id in mesh.FeatureIds:
                self.assertEqual(facet_points(mesh, gml_id), before[(kind, gml_id)])
        for root in (lyon, v1):
            for kind, mesh in meshes(root).items():
                for gml_id in mesh.FeatureIds:
                    self.assertEqual(facet_points(mesh, gml_id), before[(kind, gml_id)])
        total_after = sum(m.Mesh.CountFacets for root in (lyon, v1, target) for m in meshes(root).values())
        self.assertEqual(total_after, total_before - loaded_facets)
        # the loaded building moved as it is
        self.assertEqual((details.loaded(target), details.loaded(lyon)), ([a], []))
        self.assertEqual(len(details.shapes_by_top(target)[a]), loaded_shapes)
        self.assertEqual(by_gml_id(self.doc, a).getParentGroup().Label, "Details - Old town")
        # the set works like any model, across its sources
        self.assertEqual([o.GmlId for o in details.load_details(target, [b, "B2", c])], [b, "B2"])
        self.assertEqual(details.loaded(target), [a, b, "B2"])
        self.assertTrue(by_gml_id(self.doc, "B2_P1").Group[0].Shape.isValid())
        self.assertEqual(details.load_details(lyon, [a]), [])       # a is no longer in the file
        self.assertEqual(sel.select_area(self.doc, (-1e12, -1e12, 1e12, 1e12)), 6)
        self.assertEqual((sel.selected(target), sel.selected(lyon), sel.selected(v1)),
                         ([a, b, "B2"], [c, d], ["B1"]))
        sel.select(lyon, [a, c], sel.REPLACE)                       # a model selects only its own
        self.assertEqual(sel.selected(lyon), [c])
        rows, total = model_data.features(target, top_level_only=True)
        self.assertEqual(([(r["gml_id"], r["source"]) for r in rows], total),
                         ([(a, 0), (b, 0), ("B2", 1)], 3))
        rows, total = model_data.features(target, limit=2)
        self.assertEqual((len(rows), total), (2, 6))                # 3 buildings + 3 parts
        self.assertEqual(sorted(model_data.types(target)), ["Building", "BuildingPart"])
        self.assertIsNotNone(model_data.extent(target))
        # a file that gave buildings away no longer equals its index: no cheap counts
        self.assertEqual(model_data.types(v1), {"Building": None, "BuildingPart": None})
        # a smaller set can be taken from a set; it keeps only the sources it needs
        sel.clear(self.doc)
        sel.select(target, ["B2"])
        second = sets.create_set(self.doc, "Second")
        self.assertEqual((sel.universe(second), sel.universe(target)), (["B2"], [a, b]))
        self.assertEqual([s.path for s in model_data.sources(second)], [v1.SourceFile])
        self.assertEqual(model_data.member_sources(target), {a: 0, b: 0})
        self.assertEqual(details.loaded(second), ["B2"])
        self.assertEqual([m.Label for m in sets.set_models(self.doc)], ["Old town", "Second"])
        sel.clear(self.doc)
        with self.assertRaises(ValueError):
            sets.create_set(self.doc, "Empty")

    def test_detached_file_leaves_its_set_working(self):
        from freecad.opengeobim import details, fc_selection as sel, sets
        self.run_import("ogc/historicalSuccession_CityGML_3.0_LOD2_Versioning.gml", overview=True)
        root = self.root()
        a, b, c, d = sel.universe(root)
        sel.select(root, [a, b])
        target = sets.create_set(self.doc, "Kept")
        names = [root.Name] + [o.Name for o in root.Group]
        self.assertEqual(sets.detach(root), len(names))
        self.assertTrue(all(self.doc.getObject(n) is None for n in names))
        self.assertEqual(sel.models(self.doc), [target])
        self.assertEqual(details.load_details(target, [a])[0].GmlId, a)     # read from the file
        self.assertEqual(sel.select_area(self.doc, (-1e12, -1e12, 1e12, 1e12)), 2)

    def test_add_remove_merge_and_delete_keep_every_building_in_one_place(self):
        from freecad.opengeobim import details, fc_overview, fc_selection as sel, model_data, sets
        self.run_import("ogc/historicalSuccession_CityGML_3.0_LOD2_Versioning.gml", overview=True)
        self.run_import("v1_lod2_xlink_solid.gml", overview=True)
        lyon, v1 = sel.models(self.doc)
        a, b, c, d = sel.universe(lyon)

        def facets(roots):
            return sum(o.Mesh.CountFacets for r in roots for o in r.Group if fc_overview.is_overview(o))

        def where():
            return {m.Label: sel.universe(m) for m in sel.models(self.doc)}
        total = facets([lyon, v1])
        sel.select(lyon, [a])
        one = sets.create_set(self.doc, "One")
        with self.assertRaises(ValueError):
            sel.select(lyon, [b]); sets.create_set(self.doc, "One")     # name is taken
        # add: from a file and from another set
        two = sets.create_set(self.doc, "Two")                           # b
        sel.select(v1, ["B1"]); sel.select(two, [b])
        self.assertEqual(sets.add_selection(self.doc, one), 2)
        self.assertEqual(where(), {lyon.Label: [c, d], v1.Label: ["B2"], "One": [a, "B1", b], "Two": []})
        self.assertEqual(model_data.member_sources(one), {a: 0, "B1": 1, b: 0})
        self.assertEqual(facets([lyon, v1, one, two]), total)
        with self.assertRaises(ValueError):
            sets.add_selection(self.doc, one)                            # nothing selected
        roof = [o for o in one.Group if fc_overview.is_overview(o) and o.SurfaceType == "RoofSurface"][0]
        self.assertEqual(list(roof.FeatureIds), [a, "B1", b])
        self.assertTrue(roof.FacetIndexValid)
        self.assertEqual({fc_overview.feature_at(roof, i) for i in range(*fc_overview.facet_range(roof, "B1"))}, {"B1"})
        # remove: back to the file it came from
        details.load_details(one, [b])
        sel.select(one, ["B1", b])
        self.assertEqual(sets.remove_selection(self.doc), 2)
        self.assertEqual(where(), {lyon.Label: [c, d, b], v1.Label: ["B2", "B1"], "One": [a], "Two": []})
        self.assertEqual((details.loaded(lyon), details.loaded(one)), ([b], []))      # loaded moved too
        self.assertEqual([s.path for s in model_data.sources(one)], [lyon.SourceFile])  # v1 no longer needed
        with self.assertRaises(ValueError):
            sets.remove_selection(self.doc)
        # merge: Two takes B2, then One swallows Two
        sel.select(v1, ["B2"]); sets.add_selection(self.doc, two)
        self.assertEqual(sets.merge_sets(self.doc, one, [two]), 1)
        self.assertEqual([m.Label for m in sets.set_models(self.doc)], ["One"])
        self.assertEqual(where(), {lyon.Label: [c, d, b], v1.Label: ["B1"], "One": [a, "B2"]})
        # delete: everything goes back; a detached file is attached again for its buildings
        sets.detach(v1)
        self.assertEqual(sets.delete_set(self.doc, one), 2)
        self.assertEqual(sets.set_models(self.doc), [])
        back = {m.Label: sel.universe(m) for m in sel.models(self.doc)}
        self.assertEqual(back[lyon.Label], [c, d, b, a])
        self.assertEqual(back["v1_lod2_xlink_solid.gml"], ["B2"])        # B1 left with the detach
        reattached = [m for m in sel.models(self.doc) if m.Label == "v1_lod2_xlink_solid.gml"][0]
        self.assertTrue(sets.is_raw(reattached))
        self.assertEqual(details.load_details(reattached, ["B2"])[0].GmlId, "B2")
        # every building of lyon is back in its file, each facet exactly once
        self.assertEqual(sorted(sel.universe(lyon)), sorted([a, b, c, d]))
        ids = [i for o in lyon.Group if fc_overview.is_overview(o) and o.SurfaceType == "RoofSurface"
               for i in o.FeatureIds]
        self.assertEqual(sorted(ids + details.loaded(lyon)), sorted([a, b, c, d]))

    def test_importing_a_file_again_does_not_duplicate_what_sets_hold(self):
        # The real case: take buildings into a set, detach the file, save and reopen, attach
        # the file again. The buildings of the set must not come in a second time.
        from freecad.opengeobim import details, fc_overview, fc_selection as sel, sets
        source = fixture("ogc/historicalSuccession_CityGML_3.0_LOD2_Versioning.gml")
        self.importer.import_citygml(source, self.doc, self.scene.Options(overview=True))
        root = self.root()
        a, b, c, d = sel.universe(root)
        with self.assertRaises(self.importer.AlreadyAttached):           # the file is still attached
            self.importer.import_citygml(source, self.doc, self.scene.Options(overview=True))
        sel.select(root, [a, b])
        kept = sets.create_set(self.doc, "Kept")
        sets.detach(root)
        path = os.path.join(tempfile.mkdtemp(), "session.FCStd")
        self.doc.saveAs(path)
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = FreeCAD.openDocument(path)
        kept = sets.set_models(self.doc)[0]
        self.assertEqual(sel.universe(kept), [a, b])
        report = self.importer.import_citygml(source, self.doc, self.scene.Options(overview=True))
        self.assertTrue(any("already in sets" in w for w in report["warnings"]))
        again = [m for m in sel.models(self.doc) if not sets.is_set(m)][0]
        self.assertEqual((sel.universe(again), sel.universe(kept)), ([c, d], [a, b]))
        for mesh in [o for o in again.Group if fc_overview.is_overview(o)]:
            self.assertEqual(sorted(mesh.FeatureIds), sorted([c, d]))
        self.assertEqual(sel.select_area(self.doc, (-1e12, -1e12, 1e12, 1e12)), 4)     # each once
        self.assertEqual(details.load_details(kept, [a])[0].GmlId, a)    # the set still reads the file
        self.assertEqual(details.load_details(again, [a]), [])
        # the same in a full import (CAD objects)
        other = FreeCAD.newDocument("Full")
        try:
            self.importer.import_citygml(source, other, self.scene.Options())
            full = [o for o in other.Objects if "OriginEasting" in o.PropertiesList][0]
            sel.select(full, [a])
            sets.create_set(other, "S")
            sets.detach(full)
            self.importer.import_citygml(source, other, self.scene.Options())
            new = [m for m in sel.models(other) if not sets.is_set(m)][0]
            self.assertEqual(sel.universe(new), [b, c, d])
            self.assertEqual(len([o for o in other.Objects if getattr(o, "GmlId", None) == a]), 1)
        finally:
            FreeCAD.closeDocument(other.Name)

    def test_loaded_buildings_record_the_file_they_came_from(self):
        from freecad.opengeobim import details, fc_selection as sel, sets
        self.run_import("v1_lod2_xlink_solid.gml", overview=True)
        self.run_import("v3_versions_interior.gml")                      # full import
        v1, v3 = sel.models(self.doc)
        (b1,) = details.load_details(v1, ["B1"])
        self.assertEqual(b1.SourceFile, v1.SourceFile)
        self.assertEqual(b1.getGroupOfProperty("SourceFile"), "Georeference")
        self.assertEqual(by_gml_id(self.doc, "B_A").SourceFile, v3.SourceFile)
        self.assertNotIn("SourceFile", by_gml_id(self.doc, "B_A_r0").PropertiesList)   # parts inherit
        sel.select(v1, ["B1", "B2"]); sel.select(v3, ["B_A"])
        mixed = sets.create_set(self.doc, "Mixed")
        (b2,) = details.load_details(mixed, ["B2"])
        self.assertEqual({o.GmlId: o.SourceFile for o in details.details_group(mixed).Group},
                         {"B1": v1.SourceFile, "B2": v1.SourceFile, "B_A": v3.SourceFile})

    def test_many_set_operations_on_larger_meshes_keep_every_facet(self):
        # Regression: deleting facets in place crashed FreeCAD on meshes that had been merged
        # and edited before (found with real tiles). Meshes are rebuilt instead; this runs the
        # same kind of sequence on two files with 600 buildings each and checks after every
        # step that each building is in exactly one model with its facets unchanged.
        import random
        from freecad.opengeobim import details, fc_overview, fc_selection as sel, sets
        folder = tempfile.mkdtemp()

        def write(name, prefix, x0):
            rng = random.Random(len(prefix))
            parts = ['<?xml version="1.0"?>\n<CityModel xmlns="http://www.opengis.net/citygml/2.0" '
                     'xmlns:gml="http://www.opengis.net/gml" '
                     'xmlns:bldg="http://www.opengis.net/citygml/building/2.0">']
            for i in range(600):
                x, y = x0 + 12.0 * (i % 30), 12.0 * (i // 30)
                w, d, h = rng.uniform(4, 9), rng.uniform(4, 9), rng.uniform(3, 12)
                corners = [(x, y), (x + w, y), (x + w, y + d), (x, y + d)]

                def poly(points):
                    points = points + [points[0]]
                    return ("<gml:surfaceMember><gml:Polygon><gml:exterior><gml:LinearRing><gml:posList>"
                            + " ".join("%.3f %.3f %.3f" % p for p in points)
                            + "</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember>")
                surfaces = [("GroundSurface", [(cx, cy, 0.0) for cx, cy in reversed(corners)]),
                            ("RoofSurface", [(cx, cy, h) for cx, cy in corners])]
                for k in range(4):
                    (ax, ay), (bx, by) = corners[k], corners[(k + 1) % 4]
                    surfaces.append(("WallSurface", [(ax, ay, 0.0), (bx, by, 0.0), (bx, by, h), (ax, ay, h)]))
                body = "".join(
                    "<bldg:boundedBy><bldg:%s><bldg:lod2MultiSurface><gml:MultiSurface>%s"
                    "</gml:MultiSurface></bldg:lod2MultiSurface></bldg:%s></bldg:boundedBy>"
                    % (kind, poly(points), kind) for kind, points in surfaces)
                parts.append('<cityObjectMember><bldg:Building gml:id="%s%d">%s</bldg:Building>'
                             '</cityObjectMember>' % (prefix, i, body))
            parts.append("</CityModel>")
            path = os.path.join(folder, name)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("\n".join(parts))
            return path
        for name, prefix, x0 in (("west.gml", "W", 0.0), ("east.gml", "E", 400.0)):
            self.importer.import_citygml(write(name, prefix, x0), self.doc, self.scene.Options(overview=True))
        west, east = sel.models(self.doc)

        def snapshot():
            found = {}
            for model in sel.models(self.doc):
                for obj in model.Group:
                    if fc_overview.is_overview(obj):
                        self.assertTrue(obj.FacetIndexValid, obj.Label)
                        facets = obj.Mesh.Facets
                        for gml_id in obj.FeatureIds:
                            first, end = fc_overview.facet_range(obj, gml_id)
                            key = (gml_id, obj.SurfaceType)
                            self.assertNotIn(key, found)
                            found[key] = [tuple(facets[i].Points) for i in range(first, end)]
            return found
        reference = snapshot()
        self.assertEqual(len(reference), 2 * 600 * 3)

        def check(step):
            now = snapshot()
            self.assertEqual(now, reference, step)
            members = [i for m in sel.models(self.doc) for i in sel.universe(m)]
            self.assertEqual((len(members), len(set(members))), (1200, 1200), step)
        w, e = sel.universe(west), sel.universe(east)
        sel.select(west, w[100:300]); sel.select(east, e[:150])
        a = sets.create_set(self.doc, "A"); check("create A")
        sel.select(west, w[300:450]); sel.select(east, e[400:600]); sets.add_selection(self.doc, a); check("add")
        sel.select(a, sel.universe(a)[:100]); sets.remove_selection(self.doc); check("remove")
        sel.select(a, sel.universe(a)[:50]); b = sets.create_set(self.doc, "B"); check("create B from A")
        sel.select(a, sel.universe(a)[50:120]); sets.add_selection(self.doc, b); check("A to B")
        sel.select(b, sel.universe(b)[::3]); sel.select(west, sel.universe(west)[::7])
        sets.add_selection(self.doc, a); check("B and west to A")
        sel.select(a, sel.universe(a)[::2]); sets.remove_selection(self.doc); check("half of A back")
        sets.merge_sets(self.doc, a, [b]); check("merge")
        sets.detach(east)
        put_back = sets.delete_set(self.doc, a)
        self.assertGreater(put_back, 0)
        self.assertEqual(sets.set_models(self.doc), [])
        self.assertEqual(sorted(sel.universe(west)), sorted(w))      # west is complete again
        west_now = {k: v for k, v in snapshot().items() if k[0].startswith("W")}
        self.assertEqual(west_now, {k: v for k, v in reference.items() if k[0].startswith("W")})

    def test_exported_set_imports_as_the_same_buildings(self):
        # Export and import tested against each other: a set from two files is exported,
        # the export imported again (as overview and as CAD objects) and compared.
        import shutil
        from freecad.opengeobim import details, fc_overview, fc_selection as sel, model_data, sets
        folder = tempfile.mkdtemp()
        first = fixture("v1_lod2_xlink_solid.gml")
        second = os.path.join(folder, "second.gml")
        with open(first, encoding="utf-8") as fh:
            text = fh.read().replace('"B', '"C').replace("#B", "#C").replace("642500", "642600").replace("642510", "642610").replace("642520", "642620")
        with open(second, "w", encoding="utf-8") as fh:
            fh.write(text)
        self.run_import("v1_lod2_xlink_solid.gml", overview=True)
        self.importer.import_citygml(second, self.doc, self.scene.Options(overview=True))
        one, two = sel.models(self.doc)
        sel.select(one, ["B1"]); sel.select(two, ["C1", "C2"])
        merged = sets.create_set(self.doc, "Merged")

        def measures(root):
            return {o.SurfaceType: (o.Mesh.CountFacets, round(o.Mesh.Area, 3), sorted(o.FeatureIds))
                    for o in root.Group if fc_overview.is_overview(o)}
        expected = measures(merged)
        target = os.path.join(folder, "merged.gml")
        report = model_data.export(merged, target)
        self.assertEqual((report["city_objects"], report["citygml_version"], len(report["sources"])),
                         (3, "1.0", 2))
        # the export stands on its own: it works after the sources are gone from the document
        again = FreeCAD.newDocument("Again")
        try:
            imported = self.importer.import_citygml(target, again, self.scene.Options(overview=True))
            (root,) = sel.models(again)
            self.assertEqual(sel.universe(root), ["B1", "C1", "C2"])
            self.assertEqual(measures(root), expected)
            self.assertEqual(imported["checks"], {"open-solid": 2})          # B1 and C1, as before
            self.assertEqual((root.CityGMLVersion, root.SrsName), (one.CityGMLVersion, one.SrsName))
            (c1,) = details.load_details(root, ["C1"])
            self.assertEqual((c1.SourceFile, c1.MeasuredHeight), (target, by_gml_id(again, "C1").MeasuredHeight))
        finally:
            FreeCAD.closeDocument(again.Name)
        full = FreeCAD.newDocument("FullAgain")
        try:
            self.importer.import_citygml(target, full, self.scene.Options())
            original = FreeCAD.newDocument("Original")
            try:
                self.importer.import_citygml(second, original, self.scene.Options())

                def describe(doc, gml_id):
                    obj = [o for o in doc.Objects if getattr(o, "GmlId", None) == gml_id][0]
                    props = {p: getattr(obj, p) for p in obj.PropertiesList
                             if obj.getGroupOfProperty(p) in ("Attributes", "Generic attributes", "Semantics")}
                    shapes = sorted((o.SurfaceType, round(o.Shape.Area, 3)) for o in obj.Group
                                    if "SurfaceType" in o.PropertiesList)
                    return props, shapes
                for gml_id in ("C1", "C2", "C2_P1"):
                    self.assertEqual(describe(full, gml_id), describe(original, gml_id), gml_id)
            finally:
                FreeCAD.closeDocument(original.Name)
        finally:
            FreeCAD.closeDocument(full.Name)
        # an imported file can be exported as well; an empty model cannot
        rest = os.path.join(folder, "rest.gml")
        self.assertEqual(sel.universe(one), ["B2"])                  # what the set left behind
        self.assertEqual(model_data.export(one, rest)["city_objects"], 1)
        self.assertEqual(sel.universe(two), [])
        with self.assertRaises(ValueError):
            model_data.export(two, os.path.join(folder, "empty.gml"))
        self.assertFalse(os.path.exists(os.path.join(folder, "empty.gml")))

    def test_export_of_mixed_versions_is_refused_with_a_reason(self):
        from freecad.opengeobim import fc_selection as sel, model_data, sets
        self.run_import("v1_lod2_xlink_solid.gml", overview=True)
        self.run_import("v3_versions_interior.gml", overview=True)
        v1, v3 = sel.models(self.doc)
        sel.select(v1, ["B1"]); sel.select(v3, ["B_A"])
        mixed = sets.create_set(self.doc, "Mixed")
        target = os.path.join(tempfile.mkdtemp(), "mixed.gml")
        with self.assertRaises(ValueError) as error:
            model_data.export(mixed, target)
        self.assertIn("different CityGML versions", str(error.exception))
        self.assertFalse(os.path.exists(target))
        # a set of one version exports as that version, here CityGML 3.0 with its interior
        sel.select(mixed, ["B1"]); sets.remove_selection(self.doc)
        report = model_data.export(mixed, target)
        self.assertEqual((report["city_objects"], report["citygml_version"]), (1, "3.0"))
        other = FreeCAD.newDocument("V3")
        try:
            self.importer.import_citygml(target, other, self.scene.Options())
            rooms = [o.Label for o in other.Objects if getattr(o, "FeatureType", "") == "bldg:BuildingRoom"]
            self.assertEqual(rooms, ["BuildingRoom Wohnen", "BuildingRoom Schlafen"])
        finally:
            FreeCAD.closeDocument(other.Name)

    def test_same_id_from_two_files_cannot_share_a_set(self):
        import shutil
        from freecad.opengeobim import fc_selection as sel, sets
        copy = os.path.join(tempfile.mkdtemp(), "copy.gml")
        shutil.copy(fixture("v1_lod2_xlink_solid.gml"), copy)
        self.run_import("v1_lod2_xlink_solid.gml", overview=True)
        self.importer.import_citygml(copy, self.doc, self.scene.Options(overview=True))
        one, two = sel.models(self.doc)
        sel.select(one, ["B1"])
        sel.select(two, ["B1"])
        objects = len(self.doc.Objects)
        with self.assertRaises(ValueError) as error:
            sets.create_set(self.doc, "Twice")
        self.assertIn("same gml:id", str(error.exception))
        self.assertEqual(len(self.doc.Objects), objects)            # nothing was changed
        self.assertEqual((sel.selected(one), sel.universe(one)), (["B1"], ["B1", "B2"]))

    def test_create_set_from_a_full_import_moves_the_cad_objects(self):
        from freecad.opengeobim import details, fc_selection as sel, sets
        self.run_import("v3_versions_interior.gml")
        root = self.root()
        sel.select(root, ["B_A"])
        target = sets.create_set(self.doc, "Variant A")
        self.assertEqual([o.Label for o in target.Group], ["Details - Variant A"])
        self.assertEqual(details.loaded(target), ["B_A"])
        self.assertEqual(by_gml_id(self.doc, "B_A_r0").getParentGroup().GmlId, "B_A_st0")
        self.assertEqual(details.top_of(by_gml_id(self.doc, "B_A_r0")), "B_A")
        self.assertEqual((sel.universe(target), sel.universe(root)), (["B_A"], ["B_E"]))
        self.assertIn("B_E", [o.GmlId for o in root.Group if "GmlId" in o.PropertiesList])
        self.assertIsNone(details.find_object(root, "B_A"))
        self.assertEqual(details.find_object(target, "B_A_r0").GmlId, "B_A_r0")

    def test_details_report_a_changed_source_in_plain_words(self):
        import shutil
        from freecad.opengeobim import details
        copy = os.path.join(tempfile.mkdtemp(), "copy.gml")
        shutil.copy(fixture("v1_lod2_xlink_solid.gml"), copy)
        self.importer.import_citygml(copy, self.doc, self.scene.Options(overview=True))
        root = self.root()
        with open(copy, "ab") as fh:
            fh.write(b"\n")
        with self.assertRaises(details.DetailsError):
            details.load_details(root, ["B1"])
        other = FreeCAD.newDocument("Full")
        try:
            self.importer.import_citygml(fixture("v1_lod2_xlink_solid.gml"), other, self.scene.Options())
            full_root = [o for o in other.Objects if "OriginEasting" in o.PropertiesList][0]
            with self.assertRaises(details.DetailsError):
                details.load_details(full_root, ["B1"])
        finally:
            FreeCAD.closeDocument(other.Name)

    def test_overview_keeps_holes_and_skips_hidden_duplicates(self):
        from freecad.opengeobim import fc_overview
        self.run_import("v1_lod2_xlink_solid.gml", overview=True, solids=True)
        walls = [o for o in self.doc.Objects
                 if fc_overview.is_overview(o) and o.SurfaceType == "WallSurface"][0]
        # four walls of 10x6, 8x6, 10x6, 8x6 m, one with a 2x1.5 m window hole
        self.assertAlmostEqual(walls.Mesh.Area / MM2_PER_M2, 2 * 60 + 2 * 48 - 3, places=6)
        self.assertFalse([o for o in self.doc.Objects if "GeometryProperty" in o.PropertiesList])

    def test_import_report_text_names_what_was_built_and_skipped(self):
        from freecad.opengeobim import reports
        self.run_import("v1_lod2_xlink_solid.gml", solids=True)
        self.run_import("ogc/historicalSuccession_CityGML_3.0_LOD2_Versioning.gml", overview=True)
        text = reports.document_text(self.doc)
        for expected in ("v1_lod2_xlink_solid.gml", "CityGML 1.0", "Building: 2", "WallSurface: 4",
                         "Solids: 0 closed, 1 not closed", "not imported: app:Appearance (1)",
                         "Solid is not closed: 1", "CityGML 3.0", "Shown as overview:",
                         "Polygon is not planar: 4", "Versions: 2, transitions: 1"):
            self.assertIn(expected, text)

    def test_surface_objects_preference(self):
        params = FreeCAD.ParamGet(self.importer.PARAMETERS)
        small = fixture("v1_lod2_xlink_solid.gml")
        try:
            auto = self.importer.options_from_preferences(small)
            self.assertEqual((auto.merge_surfaces, auto.overview), (False, False))
            params.SetString("SurfaceObjects", "merged")
            self.assertTrue(self.importer.options_from_preferences(small).merge_surfaces)
            params.SetString("SurfaceObjects", "overview")
            self.assertTrue(self.importer.options_from_preferences(small).overview)
            params.SetString("SurfaceObjects", "auto")
            limit, self.importer.AUTO_OVERVIEW_BYTES = self.importer.AUTO_OVERVIEW_BYTES, 1
            self.assertTrue(self.importer.options_from_preferences(small).overview)
            self.importer.AUTO_OVERVIEW_BYTES = limit
        finally:
            params.RemString("SurfaceObjects")

    def test_open_and_insert_entry_points(self):
        doc = self.importer.open(fixture("v1_lod2_xlink_solid.gml"))
        try:
            self.assertEqual(doc.Label, "v1_lod2_xlink_solid")
            self.importer.insert(fixture("v2_lod3_opening_room.gml"), doc.Name)
            self.assertEqual(len([o for o in doc.Objects if "OriginEasting" in o.PropertiesList]), 2)
        finally:
            FreeCAD.closeDocument(doc.Name)


suite = unittest.defaultTestLoader.loadTestsFromTestCase(ImportTest)
result = unittest.TextTestRunner(stream=sys.stdout, verbosity=1).run(suite)
sys.stdout.flush()
os._exit(0 if result.wasSuccessful() else 1)

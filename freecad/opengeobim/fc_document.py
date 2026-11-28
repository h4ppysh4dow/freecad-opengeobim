# SPDX-License-Identifier: LGPL-2.1-or-later
"""Carry a build plan out in a FreeCAD document.

Tree: one root group per imported file -> feature groups (Building, Storey,
BuildingRoom …, nested like in CityGML) -> ``Part::Feature`` objects for
thematic surfaces and LoD geometries. Semantics are stored as typed, read-only
properties; nothing depends on a Python proxy class, so the saved file opens
without this add-on installed.
"""
from __future__ import annotations

import json
from typing import Dict, Iterable, List, Optional

import FreeCAD

from . import fc_shapes, fc_view
from .citygml import CityModel
from .citygml.geometry import ProjectOrigin
from .scene import GROUP_CORE, FeatureNode, Prop, ShapeNode

PROPERTY_TYPE = {
    "string": "App::PropertyString",
    "int": "App::PropertyInteger",
    "float": "App::PropertyFloat",
    "bool": "App::PropertyBool",
    "strings": "App::PropertyStringList",
}
GROUP_GEOREF = "Georeference"
GROUP_VERSION = "Versioning"
GROUP_CHECKS = "Checks"
FINDINGS_PROPERTY = "CheckFindings"
CHECK_REPORT_PROPERTY = "CheckReport"
INDEX_PROPERTY = "IndexFile"
INDEX_STAMP_PROPERTY = "IndexStamp"
CONTAINER_PROPERTY = "ContainerKind"
RAW, SETS = "Raw", "Sets"
MEMBERS_PROPERTY = "MemberIds"
FEATURE_SOURCE_PROPERTY = "SourceFile"
ROOT_MARKER = "OriginEasting"           # property that identifies a root group


def add_property(obj, kind: str, name: str, group: str, doc: str, value) -> None:
    obj.addProperty(PROPERTY_TYPE.get(kind, kind), name, group, doc)
    setattr(obj, name, value)
    obj.setEditorMode(name, ["ReadOnly"])


def add_properties(obj, props: Iterable[Prop]) -> None:
    for p in props:
        add_property(obj, p.kind, p.name, p.group, p.doc, p.value)


def container(doc, kind: str):
    """Top-level group of the document for imported files (``Raw``) or for sets (``Sets``);
    created on first use."""
    for obj in doc.Objects:
        if getattr(obj, CONTAINER_PROPERTY, None) == kind:
            return obj
    group = doc.addObject("App::DocumentObjectGroup", kind)
    group.Label = kind
    add_property(group, "string", CONTAINER_PROPERTY, "openGeoBIM",
                 "what this group holds: imported files (Raw) or sets extracted from them (Sets)",
                 kind)
    return group


def existing_origin(doc) -> Optional[ProjectOrigin]:
    """Origin of an earlier import into ``doc``: all files of a document share one."""
    for obj in doc.Objects:
        if ROOT_MARKER in obj.PropertiesList:
            return ProjectOrigin(obj.OriginEasting, obj.OriginNorthing, obj.OriginHeight)
    return None


class ModelBuilder:
    def __init__(self, doc, label: str, source: str, origin: ProjectOrigin, root=None,
                 parent=None) -> None:
        """Builds below a new root group (placed in ``parent``, by default the document's
        ``Raw`` group), or below ``root`` of an earlier import."""
        self.doc = doc
        self.origin = origin
        self.shape_stats = fc_shapes.ShapeStats()
        self.objects: Dict[str, str] = {}       # feature gml:id -> object name
        if root is not None:
            self.root = root
            return
        self.root = doc.addObject("App::DocumentObjectGroup", "CityModel")
        self.root.Label = label
        (parent if parent is not None else container(doc, RAW)).addObject(self.root)
        add_property(self.root, "string", "SourceFile", GROUP_GEOREF, "imported file", source)
        add_property(self.root, "float", "OriginEasting", GROUP_GEOREF,
                     "project origin in metres: world x = local x + origin", origin.x)
        add_property(self.root, "float", "OriginNorthing", GROUP_GEOREF,
                     "project origin in metres: world y = local y + origin", origin.y)
        add_property(self.root, "float", "OriginHeight", GROUP_GEOREF,
                     "project origin in metres: world z = local z + origin", origin.z)

    @classmethod
    def for_root(cls, root) -> "ModelBuilder":
        """Builder that adds to the model of an earlier import."""
        origin = ProjectOrigin(root.OriginEasting, root.OriginNorthing, root.OriginHeight)
        return cls(root.Document, root.Label, root.SourceFile, origin, root=root)

    # ------------------------------------------------------------ features

    def add(self, node: FeatureNode, parent=None,
            findings: Optional[Dict[str, List[str]]] = None,
            source_file: Optional[str] = None) -> None:
        """Create ``node`` and its subtree; ``findings`` maps feature ids to check messages.
        ``source_file`` is recorded on the object of ``node`` (a top-level city object), so
        it stays traceable where it came from when it is moved into a set."""
        group = self.doc.addObject("App::DocumentObjectGroup", node.name)
        group.Label = node.label
        add_properties(group, node.props)
        if source_file:
            add_property(group, "string", FEATURE_SOURCE_PROPERTY, GROUP_GEOREF,
                         "CityGML file this city object was read from", source_file)
        if findings and node.feature_id in findings:
            add_property(group, "strings", FINDINGS_PROPERTY, GROUP_CHECKS,
                         "what the checks found on this feature", findings[node.feature_id])
        (parent or self.root).addObject(group)
        self.objects[node.feature_id] = group.Name
        for shape_node in node.shapes:
            self._add_shape(shape_node, group)
        for child in node.children:
            self.add(child, group, findings)

    def add_findings(self, feature_id: str, messages: List[str]) -> None:
        """Attach findings that are only known after the whole file was read."""
        name = self.objects.get(feature_id)
        obj = self.doc.getObject(name) if name else None
        if obj is None:
            return
        if FINDINGS_PROPERTY in obj.PropertiesList:
            setattr(obj, FINDINGS_PROPERTY, list(getattr(obj, FINDINGS_PROPERTY)) + messages)
        else:
            add_property(obj, "strings", FINDINGS_PROPERTY, GROUP_CHECKS,
                         "what the checks found on this feature", messages)

    def _add_shape(self, node: ShapeNode, group) -> None:
        shape, volume = fc_shapes.make_shape(node, self.shape_stats)
        if shape.isNull():
            return
        obj = self.doc.addObject("Part::Feature", node.name)
        obj.Label = node.label
        obj.Shape = shape
        add_properties(obj, node.props)
        if node.solid:
            add_property(obj, "bool", "ClosedSolid", GROUP_CORE,
                         "the faces form a closed, valid solid", volume is not None)
            add_property(obj, "float", "ComputedVolume", GROUP_CORE,
                         "volume in m³, computed from the geometry (0 if not closed)",
                         volume or 0.0)
        if not node.visible:
            add_property(obj, "bool", "HiddenByDefault", GROUP_CORE,
                         "a more detailed representation of the same feature is shown instead",
                         True)
            obj.Visibility = False
        fc_view.style(obj, node)
        group.addObject(obj)

    # ------------------------------------------------------------ header, versions

    def set_header(self, model: CityModel) -> None:
        add_property(self.root, "string", "CityGMLVersion", GROUP_CORE, "CityGML version of the file",
                     model.version or "")
        add_property(self.root, "string", "SrsName", GROUP_GEOREF,
                     "coordinate reference system as declared in the file", model.srs_name or "")

    def add_versions(self, model: CityModel) -> None:
        """CityGML 3.0 versions and transitions as objects that link their members."""
        if not model.versions and not model.transitions:
            return
        holder = self.doc.addObject("App::DocumentObjectGroup", "Versions")
        holder.Label = "Versions"
        add_property(holder, "string", "ActiveVersion", GROUP_VERSION,
                     "gml:id of the version currently shown (empty: all versions)", "")
        self.root.addObject(holder)
        version_objects: Dict[str, object] = {}
        for v in model.versions:
            obj = self.doc.addObject("App::FeaturePython", "Version")
            obj.Label = "Version %s" % (v.tag or (v.names[0] if v.names else v.id))
            add_property(obj, "string", "GmlId", GROUP_CORE, "gml:id", v.id)
            add_property(obj, "strings", "Tags", GROUP_VERSION, "vers:tag", list(v.tags))
            if v.description:
                add_property(obj, "string", "Description", GROUP_CORE, "gml:description",
                             v.description)
            found, missing = self._resolve(v.members)
            add_property(obj, "App::PropertyLinkList", "Members", GROUP_VERSION,
                         "features that belong to this version", found)
            add_property(obj, "strings", "MissingMembers", GROUP_VERSION,
                         "member ids that are not part of the imported file", missing)
            holder.addObject(obj)
            version_objects[v.id] = obj
        for t in model.transitions:
            obj = self.doc.addObject("App::FeaturePython", "VersionTransition")
            obj.Label = "Transition %s" % (t.type or t.id)
            add_property(obj, "string", "GmlId", GROUP_CORE, "gml:id", t.id)
            add_property(obj, "string", "TransitionType", GROUP_VERSION, "vers:type", t.type or "")
            add_property(obj, "string", "Reason", GROUP_VERSION, "vers:reason", t.reason or "")
            add_property(obj, "App::PropertyLink", "From", GROUP_VERSION, "vers:from",
                         version_objects.get(t.from_version))
            add_property(obj, "App::PropertyLink", "To", GROUP_VERSION, "vers:to",
                         version_objects.get(t.to_version))
            add_property(obj, "strings", "Transactions", GROUP_VERSION,
                         "type: old feature -> new feature",
                         ["%s: %s -> %s" % (x.type or "?", x.old_feature or "-",
                                            x.new_feature or "-") for x in t.transactions])
            holder.addObject(obj)

    def _resolve(self, ids: Iterable[str]):
        found: List[object] = []
        missing: List[str] = []
        for gml_id in ids:
            name = self.objects.get(gml_id)
            obj = self.doc.getObject(name) if name else None
            if obj is None:
                missing.append(gml_id)
            else:
                found.append(obj)
        return found, missing

    def set_index_file(self, path: str, stamp: str) -> None:
        add_property(self.root, "string", INDEX_PROPERTY, GROUP_GEOREF,
                     "index of the source file (semantics and positions of the city objects)", path)
        add_property(self.root, "string", INDEX_STAMP_PROPERTY, GROUP_GEOREF,
                     "size and modification time of the source file when it was imported", stamp)

    def set_check_report(self, report: dict) -> None:
        add_property(self.root, "string", CHECK_REPORT_PROPERTY, GROUP_CHECKS,
                     "findings of the checks (JSON)",
                     json.dumps(report, ensure_ascii=False))

    def set_report(self, report: dict) -> None:
        add_property(self.root, "string", "ImportReport", GROUP_CORE,
                     "what the import read, built and skipped (JSON)",
                     json.dumps(report, ensure_ascii=False, sort_keys=True))

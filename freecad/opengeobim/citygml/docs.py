# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where the CityGML standard documents a module or class.

Pure data plus two lookups; nothing is fetched. All addresses were checked on
2026-11-28 (HTTP 200; anchors read from the published HTML of OGC 20-010).

CityGML 3.0 has a browsable HTML standard with one anchor per class in the
data dictionary. CityGML 1.0 and 2.0 are published as PDF only, so the lookup
returns the document as a whole.
"""
from __future__ import annotations

from typing import Optional

CONCEPTUAL_MODEL_30 = "https://docs.ogc.org/is/20-010/20-010.html"
GML_ENCODING_30 = "https://docs.ogc.org/is/21-006r2/21-006r2.html"
SPECIFICATION = {
    "1.0": "https://portal.ogc.org/files/?artifact_id=28802",    # OGC 08-007r1 (PDF)
    "2.0": "https://portal.ogc.org/files/?artifact_id=47842",    # OGC 12-019 (PDF)
    "3.0": CONCEPTUAL_MODEL_30,
}
SCHEMAS = "https://schemas.opengis.net/citygml/"

# module prefix -> anchor of its data dictionary section in OGC 20-010 (chapter 8)
MODULE_ANCHOR_30 = {
    "core": "toc49", "app": "toc50", "frn": "toc51", "grp": "toc52", "dyn": "toc53",
    "gen": "toc54", "luse": "toc55", "pcl": "toc56", "dem": "toc57", "tran": "toc58",
    "veg": "toc59", "vers": "toc60", "wtr": "toc61", "con": "toc62", "brid": "toc63",
    "bldg": "toc64", "tun": "toc65",
}

# classes with their own "<Name>-section" anchor in the data dictionary of OGC 20-010
CLASSES_30 = frozenset("""
    AbstractAppearance AbstractAtomicTimeseries AbstractBridge AbstractBuilding
    AbstractBuildingSubdivision AbstractCityObject AbstractConstruction
    AbstractConstructionSurface AbstractConstructiveElement AbstractDynamizer AbstractFeature
    AbstractFeatureWithLifespan AbstractFillingElement AbstractFillingSurface AbstractFurniture
    AbstractGenericAttribute AbstractInstallation AbstractLogicalSpace AbstractOccupiedSpace
    AbstractPhysicalSpace AbstractPointCloud AbstractReliefComponent AbstractSpace
    AbstractSpaceBoundary AbstractSurfaceData AbstractTexture AbstractTextureParameterization
    AbstractThematicSurface AbstractTimeseries AbstractTransportationSpace AbstractTunnel
    AbstractUnoccupiedSpace AbstractVegetationObject AbstractVersion AbstractVersionTransition
    AbstractWaterBoundarySurface Address AnyFeature Appearance Area AuthenticationTypeValue
    AuxiliaryTrafficArea AuxiliaryTrafficAreaClassValue AuxiliaryTrafficAreaFunctionValue
    AuxiliaryTrafficAreaUsageValue AuxiliaryTrafficSpace AuxiliaryTrafficSpaceClassValue
    AuxiliaryTrafficSpaceFunctionValue AuxiliaryTrafficSpaceUsageValue Boolean BreaklineRelief
    Bridge BridgeClassValue BridgeConstructiveElement BridgeConstructiveElementClassValue
    BridgeConstructiveElementFunctionValue BridgeConstructiveElementUsageValue
    BridgeFunctionValue BridgeFurniture BridgeFurnitureClassValue BridgeFurnitureFunctionValue
    BridgeFurnitureUsageValue BridgeInstallation BridgeInstallationClassValue
    BridgeInstallationFunctionValue BridgeInstallationUsageValue BridgePart BridgeRoom
    BridgeRoomClassValue BridgeRoomFunctionValue BridgeRoomUsageValue BridgeUsageValue Building
    BuildingClassValue BuildingConstructiveElement BuildingConstructiveElementClassValue
    BuildingConstructiveElementFunctionValue BuildingConstructiveElementUsageValue
    BuildingFunctionValue BuildingFurniture BuildingFurnitureClassValue
    BuildingFurnitureFunctionValue BuildingFurnitureUsageValue BuildingInstallation
    BuildingInstallationClassValue BuildingInstallationFunctionValue
    BuildingInstallationUsageValue BuildingPart BuildingRoom BuildingRoomClassValue
    BuildingRoomFunctionValue BuildingRoomUsageValue BuildingSubdivisionClassValue
    BuildingSubdivisionFunctionValue BuildingSubdivisionUsageValue BuildingUnit
    BuildingUsageValue CV_DiscreteGridPointCoverage CeilingSurface Character CharacterString
    CityFurniture CityFurnitureClassValue CityFurnitureFunctionValue CityFurnitureUsageValue
    CityGML CityModel CityModelMember CityObjectGroup CityObjectGroupClassValue
    CityObjectGroupFunctionValue CityObjectGroupUsageValue CityObjectRelation ClearanceSpace
    ClearanceSpaceClassValue ClosureSurface Code CodeAttribute Color ColorPlusOpacity
    CompositeTimeseries ConditionOfConstructionValue ConstructionEvent Date DateAttribute
    DateTime DirectPosition Door DoorClassValue DoorFunctionValue DoorSurface DoorUsageValue
    DoubleAttribute DoubleList DoubleOrNilReason DoubleOrNilReasonList Dynamizer Elevation
    ElevationReferenceValue EngineeringCRS EventValue ExternalReference FloorSurface
    GM_MultiCurve GM_MultiPoint GM_MultiSurface GM_Object GM_Point GM_Solid GM_Surface GM_Tin
    GM_TriangulatedSurface GenericAttributeSet GenericLogicalSpace GenericLogicalSpaceClassValue
    GenericLogicalSpaceFunctionValue GenericLogicalSpaceUsageValue GenericName
    GenericOccupiedSpace GenericOccupiedSpaceClassValue GenericOccupiedSpaceFunctionValue
    GenericOccupiedSpaceUsageValue GenericThematicSurface GenericThematicSurfaceClassValue
    GenericThematicSurfaceFunctionValue GenericThematicSurfaceUsageValue GenericTimeseries
    GenericUnoccupiedSpace GenericUnoccupiedSpaceClassValue GenericUnoccupiedSpaceFunctionValue
    GenericUnoccupiedSpaceUsageValue GeoreferencedTexture GranularityValue GroundSurface Height
    HeightStatusValue Hole HoleClassValue HoleSurface HollowSpace HollowSpaceClassValue
    HollowSpaceFunctionValue HollowSpaceUsageValue ID ImplicitGeometry IntAttribute Integer
    InteriorWallSurface Intersection IntersectionClassValue IntervalValue LandUse
    LandUseClassValue LandUseFunctionValue LandUseUsageValue Length Marking MarkingClassValue
    MassPointRelief Measure MeasureAttribute MeasureOrNilReasonList MimeTypeValue NilReason
    NilReasonEnumeration Occupancy OccupantTypeValue OtherConstruction
    OtherConstructionClassValue OtherConstructionFunctionValue OtherConstructionUsageValue
    OtherRelationTypeValue OuterCeilingSurface OuterFloorSurface ParameterizedTexture PlantCover
    PlantCoverClassValue PlantCoverFunctionValue PlantCoverUsageValue PointCloud QualifiedArea
    QualifiedAreaTypeValue QualifiedVolume QualifiedVolumeTypeValue Railway RailwayClassValue
    RailwayFunctionValue RailwayUsageValue RasterRelief Real RelationToConstruction
    RelationTypeValue RelativeToTerrain RelativeToWater ReliefFeature Road RoadClassValue
    RoadFunctionValue RoadUsageValue Role RoofSurface RoofTypeValue RoomElevationReferenceValue
    RoomHeight SC_CRS ScopedName Section SectionClassValue SensorConnection
    SensorConnectionTypeValue SolitaryVegetationObject SolitaryVegetationObjectClassValue
    SolitaryVegetationObjectFunctionValue SolitaryVegetationObjectUsageValue SpaceType
    SpeciesValue Square SquareClassValue SquareFunctionValue SquareUsageValue
    StandardFileTimeseries StandardFileTypeValue Storey StringAttribute SurfaceMaterialValue
    TINRelief TM_Duration TM_Position TabulatedFileTimeseries TabulatedFileTypeValue
    TemporalRelationTypeValue TexCoordGen TexCoordList TextureAssociation TextureType
    TimeValuePair TimeseriesComponent TimeseriesTypeValue TopologicalRelationTypeValue Track
    TrackClassValue TrackFunctionValue TrackUsageValue TrafficArea TrafficAreaClassValue
    TrafficAreaFunctionValue TrafficAreaUsageValue TrafficDirectionValue TrafficSpace
    TrafficSpaceClassValue TrafficSpaceFunctionValue TrafficSpaceUsageValue Transaction
    TransactionTypeValue TransitionTypeValue Tunnel TunnelClassValue TunnelConstructiveElement
    TunnelConstructiveElementClassValue TunnelConstructiveElementFunctionValue
    TunnelConstructiveElementUsageValue TunnelFunctionValue TunnelFurniture
    TunnelFurnitureClassValue TunnelFurnitureFunctionValue TunnelFurnitureUsageValue
    TunnelInstallation TunnelInstallationClassValue TunnelInstallationFunctionValue
    TunnelInstallationUsageValue TunnelPart TunnelUsageValue URI UnitOfMeasure UriAttribute
    Version VersionTransition Volume WallSurface WaterBody WaterBodyClassValue
    WaterBodyFunctionValue WaterBodyUsageValue WaterGroundSurface WaterLevelValue WaterSurface
    Waterway WaterwayClassValue WaterwayFunctionValue WaterwayUsageValue Window WindowClassValue
    WindowFunctionValue WindowSurface WindowUsageValue WrapMode XALAddress conformance
    conventions overview rc_overview
""".split())

# module prefix -> schema directory name, and the versions whose
# "<dir>/<version>/<dir>.xsd" exists on schemas.opengis.net
_SCHEMA_DIR = {
    "bldg": ("building", ("1.0", "2.0", "3.0")),
    "con": ("construction", ("3.0",)),
    "gen": ("generics", ("1.0", "2.0", "3.0")),
    "vers": ("versioning", ("3.0",)),
    "app": ("appearance", ("1.0", "2.0", "3.0")),
    "brid": ("bridge", ("2.0", "3.0")),
    "tun": ("tunnel", ("2.0", "3.0")),
    "dyn": ("dynamizer", ("3.0",)),
    "dem": ("relief", ("1.0", "2.0", "3.0")),
    "tran": ("transportation", ("1.0", "2.0", "3.0")),
    "veg": ("vegetation", ("1.0", "2.0", "3.0")),
}
_CORE_SCHEMA = {
    "1.0": SCHEMAS + "1.0/cityGMLBase.xsd",
    "2.0": SCHEMAS + "2.0/cityGMLBase.xsd",
    "3.0": SCHEMAS + "3.0/core.xsd",
}


def specification_url(version: Optional[str], module: str = "", type_name: str = "") -> Optional[str]:
    """Most specific address in the standard for a class of a CityGML version.

    3.0: the class entry, else the module section, else the document.
    1.0/2.0: the document. Unknown version: ``None``.
    """
    base = SPECIFICATION.get(version or "")
    if base is None:
        return None
    if version != "3.0":
        return base
    if type_name in CLASSES_30:
        return "%s#%s-section" % (base, type_name)
    anchor = MODULE_ANCHOR_30.get(module)
    return "%s#%s" % (base, anchor) if anchor else base


def schema_url(version: Optional[str], module: str = "") -> Optional[str]:
    """XML schema file of a module, or the schema directory if the file name is not known."""
    if version not in SPECIFICATION:
        return None
    if module == "core":
        return _CORE_SCHEMA[version]
    entry = _SCHEMA_DIR.get(module)
    if entry and version in entry[1]:
        return "%s%s/%s/%s.xsd" % (SCHEMAS, entry[0], version, entry[0])
    return SCHEMAS

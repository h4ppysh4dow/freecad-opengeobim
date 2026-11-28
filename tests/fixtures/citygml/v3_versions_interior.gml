<?xml version="1.0" encoding="UTF-8"?>
<!-- Synthetische Testdatei (CityGML 3.0): Bestand E und Hypothese A als Versionen (fork).
     WallSurface verweist per XLink auf ein Polygon im lod2Solid (umgekehrte Richtung wie AdV). -->
<CityModel xmlns="http://www.opengis.net/citygml/3.0" xmlns:gml="http://www.opengis.net/gml/3.2"
    xmlns:bldg="http://www.opengis.net/citygml/building/3.0" xmlns:con="http://www.opengis.net/citygml/construction/3.0"
    xmlns:gen="http://www.opengis.net/citygml/generics/3.0" xmlns:vers="http://www.opengis.net/citygml/versioning/3.0"
    xmlns:xAL="urn:oasis:names:tc:ciq:xal:3" xmlns:xlink="http://www.w3.org/1999/xlink">
  <gml:boundedBy>
    <gml:Envelope srsName="http://www.opengis.net/def/crs/EPSG/0/25832" srsDimension="3">
      <gml:lowerCorner>642500 5357000 480</gml:lowerCorner>
      <gml:upperCorner>642510 5357008 486</gml:upperCorner>
    </gml:Envelope>
  </gml:boundedBy>
  <cityObjectMember>
   <bldg:Building gml:id="B_E">
    <gml:identifier codeSpace="urn:test">TEST_BUILDING_1</gml:identifier>
    <gml:name>E</gml:name>
    <externalReference>
      <ExternalReference>
        <targetResource>OBJ_B1</targetResource>
        <informationSystem>http://example.org/kataster</informationSystem>
      </ExternalReference>
    </externalReference>
    <genericAttribute><gen:StringAttribute><gen:name>hypothesisId</gen:name><gen:value>E</gen:value></gen:StringAttribute></genericAttribute>
    <genericAttribute><gen:IntAttribute><gen:name>roomCount</gen:name><gen:value>0</gen:value></gen:IntAttribute></genericAttribute>
    <genericAttribute><gen:MeasureAttribute><gen:name>wallThickness</gen:name><gen:value uom="m">0.36</gen:value></gen:MeasureAttribute></genericAttribute>
    <genericAttribute>
      <gen:GenericAttributeSet>
        <gen:name>quelle</gen:name>
        <gen:genericAttribute><gen:StringAttribute><gen:name>art</gen:name><gen:value>Aufmass</gen:value></gen:StringAttribute></gen:genericAttribute>
      </gen:GenericAttributeSet>
    </genericAttribute>
    <boundary>
      <con:WallSurface gml:id="B_E_ws">
        <genericAttribute><gen:StringAttribute><gen:name>provenanceStatus</gen:name><gen:value>observed</gen:value></gen:StringAttribute></genericAttribute>
        <lod2MultiSurface><gml:MultiSurface><gml:surfaceMember xlink:href="#B_E_S"/></gml:MultiSurface></lod2MultiSurface>
      </con:WallSurface>
    </boundary>
    <lod2Solid>
      <gml:Solid>
        <gml:exterior>
          <gml:Shell>
            <gml:surfaceMember><gml:Polygon gml:id="B_E_G"><gml:exterior><gml:LinearRing><gml:posList>642500.000 5357000.000 480.000 642500.000 5357008.000 480.000 642510.000 5357008.000 480.000 642510.000 5357000.000 480.000 642500.000 5357000.000 480.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember>
            <gml:surfaceMember><gml:Polygon gml:id="B_E_R"><gml:exterior><gml:LinearRing><gml:posList>642500.000 5357000.000 486.000 642510.000 5357000.000 486.000 642510.000 5357008.000 486.000 642500.000 5357008.000 486.000 642500.000 5357000.000 486.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember>
            <gml:surfaceMember><gml:Polygon gml:id="B_E_S"><gml:exterior><gml:LinearRing><gml:posList>642500.000 5357000.000 480.000 642510.000 5357000.000 480.000 642510.000 5357000.000 486.000 642500.000 5357000.000 486.000 642500.000 5357000.000 480.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember>
            <gml:surfaceMember><gml:Polygon gml:id="B_E_E"><gml:exterior><gml:LinearRing><gml:posList>642510.000 5357000.000 480.000 642510.000 5357008.000 480.000 642510.000 5357008.000 486.000 642510.000 5357000.000 486.000 642510.000 5357000.000 480.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember>
            <gml:surfaceMember><gml:Polygon gml:id="B_E_N"><gml:exterior><gml:LinearRing><gml:posList>642510.000 5357008.000 480.000 642500.000 5357008.000 480.000 642500.000 5357008.000 486.000 642510.000 5357008.000 486.000 642510.000 5357008.000 480.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember>
            <gml:surfaceMember><gml:Polygon gml:id="B_E_W"><gml:exterior><gml:LinearRing><gml:posList>642500.000 5357008.000 480.000 642500.000 5357000.000 480.000 642500.000 5357000.000 486.000 642500.000 5357008.000 486.000 642500.000 5357008.000 480.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember>
          </gml:Shell>
        </gml:exterior>
      </gml:Solid>
    </lod2Solid>
    <con:height>
      <con:Height>
        <con:highReference>topOfConstruction</con:highReference>
        <con:lowReference>lowestGroundPoint</con:lowReference>
        <con:status>measured</con:status>
        <con:value uom="m">6.0</con:value>
      </con:Height>
    </con:height>
    <bldg:function>31001_1000</bldg:function>
    <bldg:storeysAboveGround>1</bldg:storeysAboveGround>
    <bldg:address>
      <Address>
        <xalAddress>
          <xAL:Address>
            <xAL:Country><xAL:NameElement xAL:NameType="Name">Germany</xAL:NameElement></xAL:Country>
            <xAL:Locality xAL:Type="Town"><xAL:NameElement xAL:NameType="Name">Augsburg</xAL:NameElement></xAL:Locality>
            <xAL:Thoroughfare xAL:Type="Street"><xAL:NameElement>Teststraße</xAL:NameElement><xAL:Number>1</xAL:Number></xAL:Thoroughfare>
            <xAL:PostCode><xAL:Identifier>86150</xAL:Identifier></xAL:PostCode>
          </xAL:Address>
        </xalAddress>
      </Address>
    </bldg:address>
   </bldg:Building>
  </cityObjectMember>
  <cityObjectMember>
   <bldg:Building gml:id="B_A">
    <gml:identifier codeSpace="urn:test">TEST_BUILDING_1</gml:identifier>
    <gml:name>A</gml:name>
    <externalReference>
      <ExternalReference>
        <targetResource>OBJ_B1</targetResource>
        <informationSystem>http://example.org/kataster</informationSystem>
      </ExternalReference>
    </externalReference>
    <genericAttribute><gen:StringAttribute><gen:name>hypothesisId</gen:name><gen:value>A</gen:value></gen:StringAttribute></genericAttribute>
    <genericAttribute><gen:IntAttribute><gen:name>roomCount</gen:name><gen:value>2</gen:value></gen:IntAttribute></genericAttribute>
    <genericAttribute><gen:MeasureAttribute><gen:name>wallThickness</gen:name><gen:value uom="m">0.36</gen:value></gen:MeasureAttribute></genericAttribute>
    <genericAttribute>
      <gen:GenericAttributeSet>
        <gen:name>quelle</gen:name>
        <gen:genericAttribute><gen:StringAttribute><gen:name>art</gen:name><gen:value>Aufmass</gen:value></gen:StringAttribute></gen:genericAttribute>
      </gen:GenericAttributeSet>
    </genericAttribute>
    <boundary>
      <con:WallSurface gml:id="B_A_ws">
        <genericAttribute><gen:StringAttribute><gen:name>provenanceStatus</gen:name><gen:value>observed</gen:value></gen:StringAttribute></genericAttribute>
        <lod2MultiSurface><gml:MultiSurface><gml:surfaceMember xlink:href="#B_A_S"/></gml:MultiSurface></lod2MultiSurface>
        <con:fillingSurface>
          <con:WindowSurface gml:id="B_A_wins">
            <genericAttribute><gen:StringAttribute><gen:name>provenanceStatus</gen:name><gen:value>derived</gen:value></gen:StringAttribute></genericAttribute>
            <lod2MultiSurface><gml:MultiSurface><gml:surfaceMember><gml:Polygon gml:id="B_A_wins_p"><gml:exterior><gml:LinearRing><gml:posList>642502.000 5357000.000 481.000 642504.000 5357000.000 481.000 642504.000 5357000.000 482.500 642502.000 5357000.000 482.500 642502.000 5357000.000 481.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember></gml:MultiSurface></lod2MultiSurface>
          </con:WindowSurface>
        </con:fillingSurface>
      </con:WallSurface>
    </boundary>
    <lod2Solid>
      <gml:Solid>
        <gml:exterior>
          <gml:Shell>
            <gml:surfaceMember><gml:Polygon gml:id="B_A_G"><gml:exterior><gml:LinearRing><gml:posList>642500.000 5357000.000 480.000 642500.000 5357008.000 480.000 642510.000 5357008.000 480.000 642510.000 5357000.000 480.000 642500.000 5357000.000 480.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember>
            <gml:surfaceMember><gml:Polygon gml:id="B_A_R"><gml:exterior><gml:LinearRing><gml:posList>642500.000 5357000.000 486.000 642510.000 5357000.000 486.000 642510.000 5357008.000 486.000 642500.000 5357008.000 486.000 642500.000 5357000.000 486.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember>
            <gml:surfaceMember><gml:Polygon gml:id="B_A_S"><gml:exterior><gml:LinearRing><gml:posList>642500.000 5357000.000 480.000 642510.000 5357000.000 480.000 642510.000 5357000.000 486.000 642500.000 5357000.000 486.000 642500.000 5357000.000 480.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember>
            <gml:surfaceMember><gml:Polygon gml:id="B_A_E"><gml:exterior><gml:LinearRing><gml:posList>642510.000 5357000.000 480.000 642510.000 5357008.000 480.000 642510.000 5357008.000 486.000 642510.000 5357000.000 486.000 642510.000 5357000.000 480.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember>
            <gml:surfaceMember><gml:Polygon gml:id="B_A_N"><gml:exterior><gml:LinearRing><gml:posList>642510.000 5357008.000 480.000 642500.000 5357008.000 480.000 642500.000 5357008.000 486.000 642510.000 5357008.000 486.000 642510.000 5357008.000 480.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember>
            <gml:surfaceMember><gml:Polygon gml:id="B_A_W"><gml:exterior><gml:LinearRing><gml:posList>642500.000 5357008.000 480.000 642500.000 5357000.000 480.000 642500.000 5357000.000 486.000 642500.000 5357008.000 486.000 642500.000 5357008.000 480.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember>
          </gml:Shell>
        </gml:exterior>
      </gml:Solid>
    </lod2Solid>
    <con:height>
      <con:Height>
        <con:highReference>topOfConstruction</con:highReference>
        <con:lowReference>lowestGroundPoint</con:lowReference>
        <con:status>measured</con:status>
        <con:value uom="m">6.0</con:value>
      </con:Height>
    </con:height>
    <bldg:function>31001_1000</bldg:function>
    <bldg:storeysAboveGround>1</bldg:storeysAboveGround>
    <bldg:buildingConstructiveElement>
      <bldg:BuildingConstructiveElement gml:id="B_A_wall">
        <genericAttribute><gen:StringAttribute><gen:name>thickness_m</gen:name><gen:value>0.36</gen:value></gen:StringAttribute></genericAttribute>
        <lod2MultiSurface><gml:MultiSurface><gml:surfaceMember><gml:Polygon gml:id="B_A_wall_p"><gml:exterior><gml:LinearRing><gml:posList>642500.000 5357000.000 480.000 642510.000 5357000.000 480.000 642510.000 5357000.000 483.000 642500.000 5357000.000 483.000 642500.000 5357000.000 480.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember></gml:MultiSurface></lod2MultiSurface>
        <con:isStructuralElement>true</con:isStructuralElement>
        <con:filling>
          <con:Window gml:id="B_A_win">
            <lod2MultiSurface><gml:MultiSurface><gml:surfaceMember><gml:Polygon gml:id="B_A_win_p"><gml:exterior><gml:LinearRing><gml:posList>642502.000 5357000.000 481.000 642504.000 5357000.000 481.000 642504.000 5357000.000 482.500 642502.000 5357000.000 482.500 642502.000 5357000.000 481.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember></gml:MultiSurface></lod2MultiSurface>
          </con:Window>
        </con:filling>
        <bldg:class>wall</bldg:class>
      </bldg:BuildingConstructiveElement>
    </bldg:buildingConstructiveElement>
    <bldg:buildingSubdivision>
      <bldg:Storey gml:id="B_A_st0">
        <gml:name>EG</gml:name>
        <bldg:sortKey>0</bldg:sortKey>
        <bldg:buildingRoom>
          <bldg:BuildingRoom gml:id="B_A_r0">
            <gml:name>Wohnen</gml:name>
            <genericAttribute><gen:DoubleAttribute><gen:name>daylight_sDA300_50</gen:name><gen:value>0.4</gen:value></gen:DoubleAttribute></genericAttribute>
            <lod0MultiSurface><gml:MultiSurface><gml:surfaceMember><gml:Polygon gml:id="B_A_r0_p"><gml:exterior><gml:LinearRing><gml:posList>642500.000 5357000.000 480.000 642500.000 5357008.000 480.000 642505.000 5357008.000 480.000 642505.000 5357000.000 480.000 642500.000 5357000.000 480.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember></gml:MultiSurface></lod0MultiSurface>
            <bldg:usage>living</bldg:usage>
          </bldg:BuildingRoom>
        </bldg:buildingRoom>
        <bldg:buildingRoom>
          <bldg:BuildingRoom gml:id="B_A_r1">
            <gml:name>Schlafen</gml:name>
            <lod0MultiSurface><gml:MultiSurface><gml:surfaceMember><gml:Polygon gml:id="B_A_r1_p"><gml:exterior><gml:LinearRing><gml:posList>642505.000 5357000.000 480.000 642505.000 5357008.000 480.000 642510.000 5357008.000 480.000 642510.000 5357000.000 480.000 642505.000 5357000.000 480.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember></gml:MultiSurface></lod0MultiSurface>
            <bldg:usage>sleeping</bldg:usage>
          </bldg:BuildingRoom>
        </bldg:buildingRoom>
      </bldg:Storey>
    </bldg:buildingSubdivision>
    <bldg:buildingSubdivision>
      <bldg:BuildingUnit gml:id="B_A_unit1">
        <gml:name>WE1</gml:name>
        <bldg:buildingRoom xlink:href="#B_A_r0"/>
        <bldg:buildingRoom xlink:href="#B_A_r1"/>
        <bldg:storey xlink:href="#B_A_st0"/>
      </bldg:BuildingUnit>
    </bldg:buildingSubdivision>
    <bldg:address>
      <Address>
        <xalAddress>
          <xAL:Address>
            <xAL:Country><xAL:NameElement xAL:NameType="Name">Germany</xAL:NameElement></xAL:Country>
            <xAL:Locality xAL:Type="Town"><xAL:NameElement xAL:NameType="Name">Augsburg</xAL:NameElement></xAL:Locality>
            <xAL:Thoroughfare xAL:Type="Street"><xAL:NameElement>Teststraße</xAL:NameElement><xAL:Number>1</xAL:Number></xAL:Thoroughfare>
            <xAL:PostCode><xAL:Identifier>86150</xAL:Identifier></xAL:PostCode>
          </xAL:Address>
        </xalAddress>
      </Address>
    </bldg:address>
   </bldg:Building>
  </cityObjectMember>
  <versionMember>
    <vers:Version gml:id="V_E">
      <vers:tag>E</vers:tag>
      <vers:versionMember xlink:href="#B_E"/>
    </vers:Version>
  </versionMember>
  <versionMember>
    <vers:Version gml:id="V_A">
      <vers:tag>A</vers:tag>
      <vers:versionMember xlink:href="#B_A"/>
    </vers:Version>
  </versionMember>
  <versionTransitionMember>
    <vers:VersionTransition gml:id="VT_E_A">
      <vers:reason>Innenraum-Hypothese A</vers:reason>
      <vers:clonePredecessor>false</vers:clonePredecessor>
      <vers:type>fork</vers:type>
      <vers:from xlink:href="#V_E"/>
      <vers:to xlink:href="#V_A"/>
      <vers:transaction>
        <vers:Transaction>
          <vers:type>replace</vers:type>
          <vers:oldFeature xlink:href="#B_E"/>
          <vers:newFeature xlink:href="#B_A"/>
        </vers:Transaction>
      </vers:transaction>
    </vers:VersionTransition>
  </versionTransitionMember>
</CityModel>

<?xml version="1.0" encoding="UTF-8"?>
<!-- Synthetische Testdatei (CityGML 1.0, AdV-artig): Box 10 x 8 x 6 m, Südwand mit Loch 2 x 1,5 m;
     lod2Solid verweist per XLink auf die Polygone der thematischen Flächen. -->
<CityModel xmlns="http://www.opengis.net/citygml/1.0" xmlns:gml="http://www.opengis.net/gml"
    xmlns:bldg="http://www.opengis.net/citygml/building/1.0" xmlns:gen="http://www.opengis.net/citygml/generics/1.0"
    xmlns:app="http://www.opengis.net/citygml/appearance/1.0"
    xmlns:xAL="urn:oasis:names:tc:ciq:xsdschema:xAL:2.0" xmlns:xlink="http://www.w3.org/1999/xlink">
  <gml:name>Testkachel_v1</gml:name>
  <gml:boundedBy>
    <gml:Envelope srsName="urn:adv:crs:ETRS89_UTM32*DE_DHHN2016_NH" srsDimension="3">
      <gml:lowerCorner>642500 5357000 480</gml:lowerCorner>
      <gml:upperCorner>642520 5357008 486</gml:upperCorner>
    </gml:Envelope>
  </gml:boundedBy>
  <cityObjectMember>
   <bldg:Building gml:id="B1">
    <creationDate>2020-06-29</creationDate>
    <externalReference>
      <informationSystem>http://example.org/kataster</informationSystem>
      <externalObject><name>OBJ_B1</name></externalObject>
    </externalReference>
    <gen:stringAttribute name="Gemeindeschluessel"><gen:value>09999000</gen:value></gen:stringAttribute>
    <gen:intAttribute name="Methode"><gen:value>1000</gen:value></gen:intAttribute>
    <gen:doubleAttribute name="HoeheDach"><gen:value>486.0</gen:value></gen:doubleAttribute>
    <gen:measureAttribute name="Traufhoehe"><gen:value uom="urn:adv:uom:m">6.0</gen:value></gen:measureAttribute>
    <bldg:function>31001_1000</bldg:function>
    <bldg:roofType>1000</bldg:roofType>
    <bldg:measuredHeight uom="urn:adv:uom:m">6.0</bldg:measuredHeight>
    <bldg:storeysAboveGround>2</bldg:storeysAboveGround>
    <bldg:lod2Solid>
      <gml:Solid srsDimension="3">
        <gml:exterior>
          <gml:CompositeSurface>
            <gml:surfaceMember xlink:href="#B1_G_poly"/>
            <gml:surfaceMember xlink:href="#B1_R_poly"/>
            <gml:surfaceMember xlink:href="#B1_S_poly"/>
            <gml:surfaceMember xlink:href="#B1_E_poly"/>
            <gml:surfaceMember xlink:href="#B1_N_poly"/>
            <gml:surfaceMember xlink:href="#B1_W_poly"/>
          </gml:CompositeSurface>
        </gml:exterior>
      </gml:Solid>
    </bldg:lod2Solid>
    <bldg:boundedBy>
      <bldg:GroundSurface gml:id="B1_G">
        <gen:stringAttribute name="Flaeche"><gen:value>80.000</gen:value></gen:stringAttribute>
        <bldg:lod2MultiSurface>
          <gml:MultiSurface srsDimension="3">
            <gml:surfaceMember>
              <gml:Polygon gml:id="B1_G_poly">
                <gml:exterior><gml:LinearRing><gml:posList>642500.000 5357000.000 480.000 642500.000 5357008.000 480.000 642510.000 5357008.000 480.000 642510.000 5357000.000 480.000 642500.000 5357000.000 480.000</gml:posList></gml:LinearRing></gml:exterior>
              </gml:Polygon>
            </gml:surfaceMember>
          </gml:MultiSurface>
        </bldg:lod2MultiSurface>
      </bldg:GroundSurface>
    </bldg:boundedBy>
    <bldg:boundedBy>
      <bldg:RoofSurface gml:id="B1_R">
        <gen:stringAttribute name="Flaeche"><gen:value>80.000</gen:value></gen:stringAttribute>
        <bldg:lod2MultiSurface>
          <gml:MultiSurface srsDimension="3">
            <gml:surfaceMember>
              <gml:Polygon gml:id="B1_R_poly">
                <gml:exterior><gml:LinearRing><gml:posList>642500.000 5357000.000 486.000 642510.000 5357000.000 486.000 642510.000 5357008.000 486.000 642500.000 5357008.000 486.000 642500.000 5357000.000 486.000</gml:posList></gml:LinearRing></gml:exterior>
              </gml:Polygon>
            </gml:surfaceMember>
          </gml:MultiSurface>
        </bldg:lod2MultiSurface>
      </bldg:RoofSurface>
    </bldg:boundedBy>
    <bldg:boundedBy>
      <bldg:WallSurface gml:id="B1_S">
        <gen:stringAttribute name="Flaeche"><gen:value>57.000</gen:value></gen:stringAttribute>
        <bldg:lod2MultiSurface>
          <gml:MultiSurface srsDimension="3">
            <gml:surfaceMember>
              <gml:Polygon gml:id="B1_S_poly">
                <gml:exterior><gml:LinearRing><gml:posList>642500.000 5357000.000 480.000 642510.000 5357000.000 480.000 642510.000 5357000.000 486.000 642500.000 5357000.000 486.000 642500.000 5357000.000 480.000</gml:posList></gml:LinearRing></gml:exterior><gml:interior><gml:LinearRing><gml:posList>642502.000 5357000.000 481.000 642502.000 5357000.000 482.500 642504.000 5357000.000 482.500 642504.000 5357000.000 481.000 642502.000 5357000.000 481.000</gml:posList></gml:LinearRing></gml:interior>
              </gml:Polygon>
            </gml:surfaceMember>
          </gml:MultiSurface>
        </bldg:lod2MultiSurface>
      </bldg:WallSurface>
    </bldg:boundedBy>
    <bldg:boundedBy>
      <bldg:WallSurface gml:id="B1_E">
        <gen:stringAttribute name="Flaeche"><gen:value>48.000</gen:value></gen:stringAttribute>
        <bldg:lod2MultiSurface>
          <gml:MultiSurface srsDimension="3">
            <gml:surfaceMember>
              <gml:Polygon gml:id="B1_E_poly">
                <gml:exterior><gml:LinearRing><gml:posList>642510.000 5357000.000 480.000 642510.000 5357008.000 480.000 642510.000 5357008.000 486.000 642510.000 5357000.000 486.000 642510.000 5357000.000 480.000</gml:posList></gml:LinearRing></gml:exterior>
              </gml:Polygon>
            </gml:surfaceMember>
          </gml:MultiSurface>
        </bldg:lod2MultiSurface>
      </bldg:WallSurface>
    </bldg:boundedBy>
    <bldg:boundedBy>
      <bldg:WallSurface gml:id="B1_N">
        <gen:stringAttribute name="Flaeche"><gen:value>60.000</gen:value></gen:stringAttribute>
        <bldg:lod2MultiSurface>
          <gml:MultiSurface srsDimension="3">
            <gml:surfaceMember>
              <gml:Polygon gml:id="B1_N_poly">
                <gml:exterior><gml:LinearRing><gml:posList>642510.000 5357008.000 480.000 642500.000 5357008.000 480.000 642500.000 5357008.000 486.000 642510.000 5357008.000 486.000 642510.000 5357008.000 480.000</gml:posList></gml:LinearRing></gml:exterior>
              </gml:Polygon>
            </gml:surfaceMember>
          </gml:MultiSurface>
        </bldg:lod2MultiSurface>
      </bldg:WallSurface>
    </bldg:boundedBy>
    <bldg:boundedBy>
      <bldg:WallSurface gml:id="B1_W">
        <gen:stringAttribute name="Flaeche"><gen:value>48.000</gen:value></gen:stringAttribute>
        <bldg:lod2MultiSurface>
          <gml:MultiSurface srsDimension="3">
            <gml:surfaceMember>
              <gml:Polygon gml:id="B1_W_poly">
                <gml:exterior><gml:LinearRing><gml:posList>642500.000 5357008.000 480.000 642500.000 5357000.000 480.000 642500.000 5357000.000 486.000 642500.000 5357008.000 486.000 642500.000 5357008.000 480.000</gml:posList></gml:LinearRing></gml:exterior>
              </gml:Polygon>
            </gml:surfaceMember>
          </gml:MultiSurface>
        </bldg:lod2MultiSurface>
      </bldg:WallSurface>
    </bldg:boundedBy>
    <bldg:address>
      <Address>
        <xalAddress>
          <xAL:AddressDetails>
            <xAL:Country>
              <xAL:CountryName>Germany</xAL:CountryName>
              <xAL:Locality Type="Town">
                <xAL:LocalityName>Augsburg</xAL:LocalityName>
                <xAL:Thoroughfare Type="Street">
                  <xAL:ThoroughfareName>Teststraße 1</xAL:ThoroughfareName>
                </xAL:Thoroughfare>
                <xAL:PostalCode><xAL:PostalCodeNumber>86150</xAL:PostalCodeNumber></xAL:PostalCode>
              </xAL:Locality>
            </xAL:Country>
          </xAL:AddressDetails>
        </xalAddress>
      </Address>
    </bldg:address>
   </bldg:Building>
  </cityObjectMember>
  <cityObjectMember>
   <bldg:Building gml:id="B2">
    <gml:name>Werkstatt</gml:name>
    <bldg:function>31001_2000</bldg:function>
    <bldg:consistsOfBuildingPart>
      <bldg:BuildingPart gml:id="B2_P1">
        <gen:stringAttribute name="Teil"><gen:value>Anbau</gen:value></gen:stringAttribute>
    <bldg:boundedBy>
      <bldg:RoofSurface gml:id="B2_P1_R">
        <gen:stringAttribute name="Flaeche"><gen:value>16.000</gen:value></gen:stringAttribute>
        <bldg:lod2MultiSurface>
          <gml:MultiSurface srsDimension="3">
            <gml:surfaceMember>
              <gml:Polygon gml:id="B2_P1_R_poly">
                <gml:exterior><gml:LinearRing><gml:posList>642515.000 5357000.000 483.000 642519.000 5357000.000 483.000 642519.000 5357004.000 483.000 642515.000 5357004.000 483.000 642515.000 5357000.000 483.000</gml:posList></gml:LinearRing></gml:exterior>
              </gml:Polygon>
            </gml:surfaceMember>
          </gml:MultiSurface>
        </bldg:lod2MultiSurface>
      </bldg:RoofSurface>
    </bldg:boundedBy>
      </bldg:BuildingPart>
    </bldg:consistsOfBuildingPart>
   </bldg:Building>
  </cityObjectMember>
  <app:appearanceMember>
    <app:Appearance><app:theme>rgb</app:theme></app:Appearance>
  </app:appearanceMember>
</CityModel>

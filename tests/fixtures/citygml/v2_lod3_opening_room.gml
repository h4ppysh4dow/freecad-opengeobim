<?xml version="1.0" encoding="UTF-8"?>
<!-- Synthetische Testdatei (CityGML 2.0, LoD3/LoD4): Box mit Fenster als bldg:opening,
     gml:pos- und gml:coordinates-Ringe, generisches Attributset, Innenraum (LoD4). -->
<CityModel xmlns="http://www.opengis.net/citygml/2.0" xmlns:gml="http://www.opengis.net/gml"
    xmlns:bldg="http://www.opengis.net/citygml/building/2.0" xmlns:gen="http://www.opengis.net/citygml/generics/2.0"
    xmlns:app="http://www.opengis.net/citygml/appearance/2.0"
    xmlns:xAL="urn:oasis:names:tc:ciq:xsdschema:xAL:2.0" xmlns:xlink="http://www.w3.org/1999/xlink">
  <gml:boundedBy>
    <gml:Envelope srsName="EPSG:25832" srsDimension="3">
      <gml:lowerCorner>642500 5357000 480</gml:lowerCorner>
      <gml:upperCorner>642510 5357008 486</gml:upperCorner>
    </gml:Envelope>
  </gml:boundedBy>
  <cityObjectMember>
   <bldg:Building gml:id="B3">
    <gen:genericAttributeSet name="Energie">
      <gen:doubleAttribute name="Uwert"><gen:value>1.4</gen:value></gen:doubleAttribute>
      <gen:stringAttribute name="Klasse"><gen:value>C</gen:value></gen:stringAttribute>
    </gen:genericAttributeSet>
    <gen:dateAttribute name="Erfasst"><gen:value>2024-01-31</gen:value></gen:dateAttribute>
    <bldg:function>1000</bldg:function>
    <bldg:function>2000</bldg:function>
    <bldg:yearOfConstruction>1965</bldg:yearOfConstruction>
    <bldg:lod3Solid>
      <gml:Solid>
        <gml:exterior>
          <gml:CompositeSurface>
            <gml:surfaceMember xlink:href="#B3_G_poly"/>
            <gml:surfaceMember xlink:href="#B3_R_poly"/>
            <gml:surfaceMember xlink:href="#B3_S_poly"/>
            <gml:surfaceMember xlink:href="#B3_E_poly"/>
            <gml:surfaceMember xlink:href="#B3_N_poly"/>
            <gml:surfaceMember xlink:href="#B3_W_poly"/>
            <gml:surfaceMember xlink:href="#B3_WIN_poly"/>
          </gml:CompositeSurface>
        </gml:exterior>
      </gml:Solid>
    </bldg:lod3Solid>
    <bldg:boundedBy>
      <bldg:GroundSurface gml:id="B3_G">
        <bldg:lod3MultiSurface>
          <gml:MultiSurface>
            <gml:surfaceMember>
              <gml:Polygon gml:id="B3_G_poly"><gml:exterior><gml:LinearRing><gml:posList srsDimension="3">642500.000 5357000.000 480.000 642500.000 5357008.000 480.000 642510.000 5357008.000 480.000 642510.000 5357000.000 480.000 642500.000 5357000.000 480.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon>
            </gml:surfaceMember>
          </gml:MultiSurface>
        </bldg:lod3MultiSurface>
      </bldg:GroundSurface>
    </bldg:boundedBy>
    <bldg:boundedBy>
      <bldg:RoofSurface gml:id="B3_R">
        <bldg:lod3MultiSurface>
          <gml:MultiSurface>
            <gml:surfaceMember>
              <gml:Polygon gml:id="B3_R_poly"><gml:exterior><gml:LinearRing><gml:posList srsDimension="3">642500.000 5357000.000 486.000 642510.000 5357000.000 486.000 642510.000 5357008.000 486.000 642500.000 5357008.000 486.000 642500.000 5357000.000 486.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon>
            </gml:surfaceMember>
          </gml:MultiSurface>
        </bldg:lod3MultiSurface>
      </bldg:RoofSurface>
    </bldg:boundedBy>
    <bldg:boundedBy>
      <bldg:WallSurface gml:id="B3_S">
        <bldg:lod3MultiSurface>
          <gml:MultiSurface>
            <gml:surfaceMember>
              <gml:Polygon gml:id="B3_S_poly"><gml:exterior><gml:LinearRing><gml:pos>642500.000 5357000.000 480.000</gml:pos><gml:pos>642510.000 5357000.000 480.000</gml:pos><gml:pos>642510.000 5357000.000 486.000</gml:pos><gml:pos>642500.000 5357000.000 486.000</gml:pos><gml:pos>642500.000 5357000.000 480.000</gml:pos></gml:LinearRing></gml:exterior><gml:interior><gml:LinearRing><gml:pos>642502.000 5357000.000 481.000</gml:pos><gml:pos>642502.000 5357000.000 482.500</gml:pos><gml:pos>642504.000 5357000.000 482.500</gml:pos><gml:pos>642504.000 5357000.000 481.000</gml:pos><gml:pos>642502.000 5357000.000 481.000</gml:pos></gml:LinearRing></gml:interior></gml:Polygon>
            </gml:surfaceMember>
          </gml:MultiSurface>
        </bldg:lod3MultiSurface>
        <bldg:opening>
          <bldg:Window gml:id="B3_WIN">
            <gml:name>Fenster 1</gml:name>
            <bldg:lod3MultiSurface>
              <gml:MultiSurface>
                <gml:surfaceMember>
                  <gml:Polygon gml:id="B3_WIN_poly"><gml:exterior><gml:LinearRing><gml:posList srsDimension="3">642502.000 5357000.000 481.000 642504.000 5357000.000 481.000 642504.000 5357000.000 482.500 642502.000 5357000.000 482.500 642502.000 5357000.000 481.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon>
                </gml:surfaceMember>
              </gml:MultiSurface>
            </bldg:lod3MultiSurface>
          </bldg:Window>
        </bldg:opening>
      </bldg:WallSurface>
    </bldg:boundedBy>
    <bldg:boundedBy>
      <bldg:WallSurface gml:id="B3_E">
        <bldg:lod3MultiSurface>
          <gml:MultiSurface>
            <gml:surfaceMember>
              <gml:Polygon gml:id="B3_E_poly"><gml:exterior><gml:LinearRing><gml:coordinates>642510.000,5357000.000,480.000 642510.000,5357008.000,480.000 642510.000,5357008.000,486.000 642510.000,5357000.000,486.000 642510.000,5357000.000,480.000</gml:coordinates></gml:LinearRing></gml:exterior></gml:Polygon>
            </gml:surfaceMember>
          </gml:MultiSurface>
        </bldg:lod3MultiSurface>
      </bldg:WallSurface>
    </bldg:boundedBy>
    <bldg:boundedBy>
      <bldg:WallSurface gml:id="B3_N">
        <bldg:lod3MultiSurface>
          <gml:MultiSurface>
            <gml:surfaceMember>
              <gml:Polygon gml:id="B3_N_poly"><gml:exterior><gml:LinearRing><gml:posList srsDimension="3">642510.000 5357008.000 480.000 642500.000 5357008.000 480.000 642500.000 5357008.000 486.000 642510.000 5357008.000 486.000 642510.000 5357008.000 480.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon>
            </gml:surfaceMember>
          </gml:MultiSurface>
        </bldg:lod3MultiSurface>
      </bldg:WallSurface>
    </bldg:boundedBy>
    <bldg:boundedBy>
      <bldg:WallSurface gml:id="B3_W">
        <bldg:lod3MultiSurface>
          <gml:MultiSurface>
            <gml:surfaceMember>
              <gml:Polygon gml:id="B3_W_poly"><gml:exterior><gml:LinearRing><gml:posList srsDimension="3">642500.000 5357008.000 480.000 642500.000 5357000.000 480.000 642500.000 5357000.000 486.000 642500.000 5357008.000 486.000 642500.000 5357008.000 480.000</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon>
            </gml:surfaceMember>
          </gml:MultiSurface>
        </bldg:lod3MultiSurface>
      </bldg:WallSurface>
    </bldg:boundedBy>
    <bldg:interiorRoom>
      <bldg:Room gml:id="B3_R1">
        <gml:name>Wohnen</gml:name>
        <bldg:usage>1000</bldg:usage>
        <bldg:lod4Solid>
          <gml:Solid>
            <gml:exterior>
              <gml:CompositeSurface>
                <gml:surfaceMember><gml:Polygon gml:id="B3_R1_ceiling"><gml:exterior><gml:LinearRing><gml:posList srsDimension="3">642505.500 5357000.500 482.600 642505.500 5357004.500 482.600 642500.500 5357004.500 482.600 642500.500 5357000.500 482.600 642505.500 5357000.500 482.600</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember>
                <gml:surfaceMember xlink:href="#B3_R1_F_poly"/>
              </gml:CompositeSurface>
            </gml:exterior>
          </gml:Solid>
        </bldg:lod4Solid>
        <bldg:boundedBy>
          <bldg:FloorSurface gml:id="B3_R1_F">
            <bldg:lod4MultiSurface>
              <gml:MultiSurface>
                <gml:surfaceMember><gml:Polygon gml:id="B3_R1_F_poly"><gml:exterior><gml:LinearRing><gml:posList srsDimension="3">642500.500 5357000.500 480.100 642500.500 5357004.500 480.100 642505.500 5357004.500 480.100 642505.500 5357000.500 480.100 642500.500 5357000.500 480.100</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember>
              </gml:MultiSurface>
            </bldg:lod4MultiSurface>
          </bldg:FloorSurface>
        </bldg:boundedBy>
      </bldg:Room>
    </bldg:interiorRoom>
    <bldg:address>
      <Address gml:id="B3_ADR">
        <xalAddress>
          <xAL:AddressDetails>
            <xAL:Country>
              <xAL:CountryName>Germany</xAL:CountryName>
              <xAL:Locality Type="Town">
                <xAL:LocalityName>Augsburg</xAL:LocalityName>
                <xAL:Thoroughfare Type="Street">
                  <xAL:ThoroughfareNumber>12a</xAL:ThoroughfareNumber>
                  <xAL:ThoroughfareName>Musterweg</xAL:ThoroughfareName>
                </xAL:Thoroughfare>
                <xAL:PostalCode><xAL:PostalCodeNumber>86152</xAL:PostalCodeNumber></xAL:PostalCode>
              </xAL:Locality>
            </xAL:Country>
          </xAL:AddressDetails>
        </xalAddress>
      </Address>
    </bldg:address>
   </bldg:Building>
  </cityObjectMember>
  <app:appearanceMember>
    <app:Appearance><app:theme>rgb</app:theme></app:Appearance>
  </app:appearanceMember>
</CityModel>

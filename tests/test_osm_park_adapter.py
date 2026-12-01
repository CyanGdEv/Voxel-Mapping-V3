import json
from pathlib import Path
from shapely.geometry import shape
from tools.prepare_osm_park_source import adapt


def test_public_mapping_adapter_retains_lake_island_holes(tmp_path):
    nodes=[]
    for i,(x,y)in enumerate([(0,0),(4,0),(4,4),(0,4),(1,1),(2,1),(2,2),(1,2)],1):
        nodes.append(f'<node id="{i}" lon="{-.514+x*.0001}" lat="{51.404+y*.0001}"/>')
    xml='<osm>'+''.join(nodes)+'''<way id="10"><nd ref="1"/><nd ref="2"/><nd ref="3"/><nd ref="4"/><nd ref="1"/></way><way id="11"><nd ref="5"/><nd ref="6"/><nd ref="7"/><nd ref="8"/><nd ref="5"/></way><relation id="20"><member type="way" ref="10" role="outer"/><member type="way" ref="11" role="inner"/><tag k="type" v="multipolygon"/><tag k="natural" v="water"/></relation></osm>'''
    p=tmp_path/'source.xml';p.write_text(xml);out=tmp_path/'mapping';adapt(tmp_path,p,out)
    features=json.loads((out/'areas.geojson').read_text())['features']
    assert len(features)==1
    assert len(shape(features[0]['geometry']).interiors)==1
    assert features[0]['properties']['source']=='OpenStreetMap'
    assert json.loads((out/'acquisition-report.json').read_text())['OS_data_used']is False

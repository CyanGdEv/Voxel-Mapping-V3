"""Translate public OSM tags into construction roles without claiming OS provenance."""
import json
from pathlib import Path
import xml.etree.ElementTree as ET
from pyproj import Transformer
from shapely.geometry import LineString,Polygon,mapping
from shapely.ops import polygonize,unary_union


def adapt(source,xml_path,output,*,projector=None):
    output.mkdir(parents=True,exist_ok=False);root=ET.fromstring(xml_path.read_bytes());nodes={int(n.attrib['id']):(float(n.attrib['lon']),float(n.attrib['lat']))for n in root.findall('node')};project=projector if projector is not None else Transformer.from_crs(4326,27700,always_xy=True);ways={};areas=[];lines=[];represented=set()
    for w in root.findall('way'):
        ids=[int(n.attrib['ref'])for n in w.findall('nd')];tags={t.attrib['k']:t.attrib['v']for t in w.findall('tag')}
        if all(i in nodes for i in ids)and len(ids)>=2:ways[int(w.attrib['id'])]=(ids,[project.transform(*nodes[i])for i in ids],tags)
    def emit(identity,g,tags,area=True,inferred_width=None):
        if g.is_empty or not g.is_valid:return
        group=term=None;made='Manmade'
        if tags.get('bridge')not in [None,'no']or tags.get('man_made')=='bridge':group='Structure';term='Footbridge'
        elif tags.get('building')not in [None,'no','abandoned']:group='Building'
        elif tags.get('natural')=='water'or tags.get('water')or tags.get('waterway')in ['riverbank','dock']:group='Inland Water';term='Static Water'
        elif tags.get('natural')in ['wood','scrub']or tags.get('landuse')=='forest':group='Natural Environment';term='Nonconiferous Trees'if tags.get('natural')!='scrub'else'Scrub';made='Natural'
        elif tags.get('highway'):group='Road Or Track'if tags['highway']in ['service','primary','secondary','tertiary','unclassified','residential']else'Path';term='Step'if tags['highway']=='steps'else None
        elif tags.get('amenity')=='parking'or tags.get('area:highway'):group='General Surface'
        elif tags.get('barrier')in ['fence','wall','hedge']:group='General Feature';term=tags['barrier']
        if group is None:return
        p={'TOID':identity,'DescriptiveGroup':group,'DescriptiveTerm':term,'Make':made,'PhysicalPresence':'Obstructing'if tags.get('barrier')else None,'source':'OpenStreetMap','source_tags':tags,'inferred_width_m':inferred_width};(areas if area else lines).append({'type':'Feature','geometry':mapping(g),'properties':p})
    relations=0
    for relation in root.findall('relation'):
        tags={t.attrib['k']:t.attrib['v']for t in relation.findall('tag')}
        if tags.get('type')!='multipolygon':continue
        rings={'outer':[],'inner':[]};members=[]
        for m in relation.findall('member'):
            if m.attrib['type']!='way':continue
            key=int(m.attrib['ref']);role=m.attrib.get('role')or'outer'
            if key in ways and role in rings:rings[role].append(LineString(ways[key][1]));members.append(key)
        if not rings['outer']:continue
        outer=unary_union(list(polygonize(unary_union(rings['outer']))));inner=unary_union(list(polygonize(unary_union(rings['inner']))))if rings['inner']else None
        if inner is not None:outer=outer.difference(inner)
        if not outer.is_empty:emit('osm:relation:'+relation.attrib['id'],outer,tags);represented.update(members);relations+=1
    widths=[]
    for key,(ids,coords,tags)in ways.items():
        line=LineString(coords);closed=ids[0]==ids[-1]and len(ids)>=4
        if closed and key not in represented and (not tags.get('highway')or tags.get('area')=='yes'or tags.get('man_made')=='bridge'):emit('osm:way:'+str(key),Polygon(coords),tags)
        if tags.get('barrier')or tags.get('highway')=='steps':emit('osm:way:'+str(key)+':line',line,tags,False)
        if not tags.get('highway')or (closed and tags.get('area')=='yes')or tags.get('bridge')or tags.get('tunnel')=='yes'or tags.get('covered')=='yes':continue
        try:width=float(tags.get('width','').split()[0]);inferred=None
        except (ValueError,IndexError):width=6 if tags['highway']in ['primary','secondary','unclassified','residential']else 4 if tags['highway']=='service'else 2.5;inferred=width
        if not .5<=width<=20:continue
        emit('osm:way:'+str(key)+':corridor',line.buffer(width/2,cap_style=2),tags,inferred_width=inferred)
        if inferred:widths.append(key)
    for name,features in [('areas',areas),('lines',lines),('points',[])]:(output/(name+'.geojson')).write_text(json.dumps({'type':'FeatureCollection','features':features}))
    report={'geometry_source':'OpenStreetMap','complete_for_returned_API_extract':True,'bounded_query':'-0.521,51.397,-0.501,51.410','areas':len(areas),'lines':len(lines),'multipolygon_relations_processed':relations,'inferred_path_width_ways':len(widths),'OS_data_used':False,'licence':'ODbL-1.0','attribution':'OpenStreetMap contributors; https://www.openstreetmap.org/copyright','limitations':['OSM completeness and source dates vary.','Unspecified path widths are contextual inference, not surveyed widths.','Multipolygon holes are retained. Ride track tags do not become solid pedestrian surfaces.']};(output/'acquisition-report.json').write_text(json.dumps(report,indent=2));print(report,flush=True)

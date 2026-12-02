"""Acquire bounded OSM ride lines in the exact park BNG frame."""
import json,xml.etree.ElementTree as ET
from shapely.geometry import LineString,Polygon,mapping,box
from voxel_mapper.public_evidence import sha
from voxel_mapper.construction_guides import ride_kind

def acquire(source,bounds):
    from tools.build_public_park import bounded_get
    from voxel_mapper.acquisition import ensure_ea_grid
    from pyproj.transformer import TransformerGroup
    receipt={"status":"unavailable","source":"OpenStreetMap contributors","bounds_bng":list(bounds)}
    try:
        grid=ensure_ea_grid(source)
        if grid["status"]!="downloaded":raise ValueError("OSTN15 unavailable")
        forward=TransformerGroup(27700,4326,always_xy=True,allow_ballpark=False)
        backward=TransformerGroup(4326,27700,always_xy=True,allow_ballpark=False)
        for group in (forward,backward):
            if not group.best_available or not group.transformers or not 0<=group.transformers[0].accuracy<=1:raise ValueError("Accurate BNG transform required")
        bbox=forward.transformers[0].transform_bounds(*bounds,densify_pts=21)
        raw=bounded_get("https://api.openstreetmap.org/api/0.6/map",{"bbox":",".join(map(str,bbox))},50000000,120)
        root=ET.fromstring(raw)
        if root.tag!="osm" or root.find("error") is not None:raise ValueError("Incomplete OSM response")
        nodes={n.attrib["id"]:(float(n.attrib["lon"]),float(n.attrib["lat"])) for n in root.findall("node")}
        transform=backward.transformers[0].transform;features=[];materials=[];missing=0
        from voxel_mapper.transport_detail import acquire_osm as acquire_transport
        acquire_transport(root,nodes,transform,bounds,source)
        for way in root.findall("way"):
            tags={t.attrib["k"]:t.attrib["v"] for t in way.findall("tag")}
            p={"TOID":"osm:way:"+way.attrib["id"],"source":"OpenStreetMap","source_tags":tags}
            is_ride=ride_kind(p);is_surface='highway' in tags and 'surface' in tags
            if not is_ride and not is_surface:continue
            refs=[n.attrib["ref"] for n in way.findall("nd")]
            if len(refs)<2 or any(n not in nodes for n in refs):missing+=1;continue
            coords=[transform(*nodes[n]) for n in refs]
            line=LineString(coords).intersection(box(*bounds))
            if is_surface:
                area=tags.get('area')=='yes' and len(refs)>=4 and refs[0]==refs[-1]
                geom=(Polygon(coords).intersection(box(*bounds)) if area else line)
                if geom.is_valid and not geom.is_empty and geom.geom_type in ('Polygon','MultiPolygon','LineString','MultiLineString'):
                    materials.append({'type':'Feature','id':'way/'+way.attrib['id'],'geometry':mapping(geom),'properties':{**tags,'explicit_area':area}})
            if not is_ride:continue
            if line.is_empty or line.geom_type not in ("LineString","MultiLineString") or not line.is_valid:continue
            features.append({"type":"Feature","geometry":mapping(line),"properties":p})
        mr=source/"materials";mr.mkdir(exist_ok=True);mp=mr/"osm-surfaces.geojson";mp.write_text(json.dumps({"type":"FeatureCollection","features":materials}));(mr/"osm-surfaces-receipt.json").write_text(json.dumps({"status":"available","sha256":sha(mp),"features":len(materials),"licence":"ODbL-1.0"}))
        path=source/"ride-guide.geojson";path.write_text(json.dumps({"type":"FeatureCollection","features":features}))
        receipt.update(status="available",features=len(features),missing_node_ways=missing,payload_sha256=sha(path),licence="ODbL-1.0",attribution="OpenStreetMap contributors; https://www.openstreetmap.org/copyright")
    except Exception as exc:receipt["reason"]=type(exc).__name__
    (source/"ride-guide-receipt.json").write_text(json.dumps(receipt))
    return receipt

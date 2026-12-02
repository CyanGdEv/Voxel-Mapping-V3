"""Acquire bounded OSM ride lines in the exact park BNG frame."""
import json,xml.etree.ElementTree as ET
from shapely.geometry import LineString,mapping,box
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
        transform=backward.transformers[0].transform;features=[];missing=0
        for way in root.findall("way"):
            tags={t.attrib["k"]:t.attrib["v"] for t in way.findall("tag")}
            p={"TOID":"osm:way:"+way.attrib["id"],"source":"OpenStreetMap","source_tags":tags}
            if not ride_kind(p):continue
            refs=[n.attrib["ref"] for n in way.findall("nd")]
            if len(refs)<2 or any(n not in nodes for n in refs):missing+=1;continue
            line=LineString([transform(*nodes[n]) for n in refs]).intersection(box(*bounds))
            if line.is_empty or line.geom_type not in ("LineString","MultiLineString") or not line.is_valid:continue
            features.append({"type":"Feature","geometry":mapping(line),"properties":p})
        path=source/"ride-guide.geojson";path.write_text(json.dumps({"type":"FeatureCollection","features":features}))
        receipt.update(status="available",features=len(features),missing_node_ways=missing,payload_sha256=sha(path),licence="ODbL-1.0",attribution="OpenStreetMap contributors; https://www.openstreetmap.org/copyright")
    except Exception as exc:receipt["reason"]=type(exc).__name__
    (source/"ride-guide-receipt.json").write_text(json.dumps(receipt))
    return receipt

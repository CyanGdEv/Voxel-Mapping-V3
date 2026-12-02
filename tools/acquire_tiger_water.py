"""Supplement missing Tiger Rock water from complete public mapped polygons only."""
import json,xml.etree.ElementTree as ET
from pathlib import Path
from shapely.geometry import shape,box
from voxel_mapper.public_evidence import sha

def acquire(source):
    from tools.build_public_park import bounded_get
    from tools.prepare_osm_park_source import adapt
    from voxel_mapper.acquisition import ensure_ea_grid
    from pyproj.transformer import TransformerGroup
    from pyproj import Transformer
    # Prior Tiger Rock location (51.3484,-0.320772); only mapped waters in
    # this bounded local crop may supplement OS, not a guessed ride channel.
    bbox=(-.3240,51.3464,-.3175,51.3504)
    receipt={"status":"unavailable","source":"OpenStreetMap contributors","bbox_wgs84":list(bbox)}
    try:
        grid=ensure_ea_grid(source)
        if grid["status"]!="downloaded":raise ValueError("OSTN15 missing")
        group=TransformerGroup(4326,27700,always_xy=True,allow_ballpark=False)
        if not group.best_available or not group.transformers or not 0<=group.transformers[0].accuracy<=1:raise ValueError("Accurate BNG required")
        raw=bounded_get("https://api.openstreetmap.org/api/0.6/map",{"bbox":",".join(map(str,bbox))},12000000,90)
        root=ET.fromstring(raw)
        if root.tag!="osm" or root.find("error") is not None:raise ValueError("Invalid OSM extract")
        nodes={n.attrib["id"] for n in root.findall("node")}
        ways={w.attrib["id"] for w in root.findall("way") if all(n.attrib["ref"] in nodes for n in w.findall("nd"))}
        for r in list(root.findall("relation")):
            if any(m.attrib["type"]!="way" or m.attrib["ref"] not in ways for m in r.findall("member")):root.remove(r)
        xml=source/"tiger-water.xml";ET.ElementTree(root).write(xml,encoding="utf-8")
        adapt(source,xml,source/"tiger-osm")
        features=json.loads((source/"tiger-osm/areas.geojson").read_text())["features"]
        bounds=group.transformers[0].transform_bounds(*bbox,densify_pts=21)
        extent=box(*bounds)
        accepted=[]
        for f in features:
            tags=f["properties"].get("source_tags",{})
            if not (tags.get("natural")=="water" or tags.get("waterway")=="riverbank"):continue
            g=shape(f["geometry"])
            if g.geom_type not in ("Polygon","MultiPolygon") or not g.is_valid or g.is_empty or not extent.covers(g):continue
            accepted.append(f)
        payload={"type":"FeatureCollection","features":accepted}
        path=source/"tiger-water.geojson";path.write_text(json.dumps(payload))
        receipt.update(status="available",features=len(accepted),payload_sha256=sha(path),licence="ODbL-1.0",attribution="OpenStreetMap contributors; https://www.openstreetmap.org/copyright")
    except Exception as exc:receipt["reason"]=type(exc).__name__
    (source/"tiger-water-receipt.json").write_text(json.dumps(receipt))
    return receipt

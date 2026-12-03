"""Derive an opt-in mapped furniture layer for a surveyed park packed payload."""
import argparse
from functools import lru_cache
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
from pyproj import Transformer
from voxel_mapper.environment_details import kind_for, plan_details
from voxel_mapper.public_evidence import sha
from tools.generate_surveyed_park import ID, NAMES, chunk_volume, export

def mapped_nodes(path, crs):
    project = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    for _, node in ET.iterparse(path, events=("end",)):
        if node.tag == "node":
            tags = {t.attrib["k"]: t.attrib["v"] for t in node.findall("tag")}
            if kind_for(tags):
                east,north = project.transform(float(node.attrib["lon"]),float(node.attrib["lat"]))
                yield {"id":"osm:node:"+node.attrib["id"],"east":east,"north":north,"tags":tags}
            node.clear()
        elif node.tag in ("way","relation"):
            node.clear()

def prepare_details(baseline, osm_xml, packed, *, allow_inferred_preview=False):
    if not allow_inferred_preview:
        raise ValueError('Generic furniture is inferred preview geometry; explicit preview opt-in required')
    if packed.exists():
        raise ValueError("Fresh derivative directory required")
    meta = json.loads((baseline/"park.json").read_text())
    if sha(baseline/"park.npz") != meta["payload_sha256"]:
        raise ValueError("Baseline hash mismatch")
    with np.load(baseline/"park.npz",allow_pickle=False) as data:
        arrays = dict(data)
    if any(k.startswith("detail_") for k in arrays):
        raise ValueError("Refusing to stack a second detail layer")
    old_names=meta["native_palette"]
    if NAMES[:len(old_names)] != old_names:
        raise ValueError("Baseline palette IDs differ")
    @lru_cache(maxsize=16)
    def volume(cx,cz):
        return chunk_volume(arrays,cx,cz,meta["ground_base_y"])
    def occupied(x,y,z):
        v,start=volume(x//16,z//16)
        return y<start or (y<start+v.shape[1] and v[x%16,y-start,z%16]!=0)
    payload,report=plan_details(arrays,mapped_nodes(osm_xml,meta["crs"]),
                               meta["grid_transform"],ID,occupied)
    volume.cache_clear()
    packed.mkdir(parents=True,exist_ok=False)
    np.savez_compressed(packed/"park.npz",**arrays,**payload)
    meta["native_palette"]=NAMES
    meta["environment_details"]={**report,"source_sha256":sha(osm_xml),
        "baseline_payload_sha256":meta["payload_sha256"],"preview_only":True,
        "source":"OpenStreetMap contributors (ODbL); https://www.openstreetmap.org/copyright"}
    meta["payload_sha256"]=sha(packed/"park.npz")
    (packed/"park.json").write_text(json.dumps(meta,indent=2))
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("baseline","osm-xml","packed"):
        parser.add_argument("--"+name,type=Path,required=True)
    for name in ("output","work","template-native"):
        parser.add_argument("--"+name,type=Path)
    parser.add_argument('--allow-inferred-preview',action='store_true',help='Explicit opt-in to non-surveyed furniture models')
    args=parser.parse_args()
    if any((args.output,args.work,args.template_native)) and not all((args.output,args.work,args.template_native)):
        parser.error("Provide all three native export arguments or none")
    report=prepare_details(args.baseline,args.osm_xml,args.packed,allow_inferred_preview=args.allow_inferred_preview)
    print(report["counts"],"voxels:",report["placed_voxels"])
    if args.output:
        export(args.packed,args.output,args.work,args.template_native)
if __name__=="__main__":
    main()

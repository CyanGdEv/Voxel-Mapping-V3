"""Generate a reviewed facade material derivative without changing occupancy."""
import argparse,json
from functools import lru_cache
from pathlib import Path
import numpy as np
from tools.generate_surveyed_park import ID,NAMES,chunk_volume,export
from voxel_mapper.facade_material_apply import wall_ownership,plan_material_edits
from voxel_mapper.public_evidence import sha

def prepare(baseline,areas,proposals,review,output):
    if output.exists():raise ValueError("Fresh output required")
    meta=json.loads((baseline/"park.json").read_text())
    identity=sha(baseline/"park.npz")
    if meta["payload_sha256"]!=identity or meta.get("geometry_inference") is not True:
        raise ValueError("Hash-bound inferred shell required")
    area_hash=sha(areas)
    # Accept only the exact original area layer, not any arbitrary source file.
    expected=[v for k,v in meta["source_hashes"].items()
              if Path(k).name in ("areas.geojson","Topography_TopographicArea.geojson")]
    if expected!=[area_hash]:raise ValueError("Original area layer identity differs")
    spec=json.loads(proposals.read_text());approval=json.loads(review.read_text())
    if spec["baseline_payload_sha256"]!=identity or approval["baseline_payload_sha256"]!=identity or approval["proposals_sha256"]!=sha(proposals):
        raise ValueError("Review or proposal identity differs")
    if NAMES[:len(meta["native_palette"])]!=meta["native_palette"]:raise ValueError("Palette mismatch")
    with np.load(baseline/"park.npz",allow_pickle=False) as data:a=dict(data)
    if any(k.startswith("material_") for k in a):raise ValueError("Material layer already exists")
    accepted={str(r["TOID"]) for r in meta["building_features"] if r["status"]=="complete_inferred_envelope"}
    owners,names=wall_ownership(json.loads(areas.read_text())["features"],meta["grid_transform"],a["ground_y"].shape,accepted)
    @lru_cache(maxsize=16)
    def volume(cx,cz):return chunk_volume(a,cx,cz,meta["ground_base_y"])
    def at(x,y,z):
        v,start=volume(x//16,z//16)
        return int(v[x%16,y-start,z%16]) if start<=y<start+v.shape[1] else 0
    payload,report=plan_material_edits(a,spec["candidates"],approval["approved_candidate_ids"],owners,names,ID,at)
    volume.cache_clear()
    output.mkdir(parents=True)
    np.savez_compressed(output/"park.npz",**a,**payload)
    meta["native_palette"]=NAMES
    meta["reviewed_facade_materials"]={**report,"source_payload_sha256":identity,"area_sha256":area_hash,
        "proposals_sha256":sha(proposals),"review_sha256":sha(review),
        "limitations":["Only existing generic inferred wall cells recoloured; no measured geometry, roof or opening changes.",
                       "Source material tags take priority. No material inference beyond reviewed cells."]}
    meta["payload_sha256"]=sha(output/"park.npz")
    (output/"park.json").write_text(json.dumps(meta,indent=2))
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("baseline","areas","proposals","review","packed"):
        p.add_argument("--"+name,type=Path,required=True)
    for name in ("output","work","template-native"):
        p.add_argument("--"+name,type=Path)
    a=p.parse_args()
    if any((a.output,a.work,a.template_native)) and not all((a.output,a.work,a.template_native)):
        p.error("Provide all native export arguments or none")
    r=prepare(a.baseline,a.areas,a.proposals,a.review,a.packed);print(r["counts"])
    if a.output:export(a.packed,a.output,a.work,a.template_native)
if __name__=="__main__":main()

"""Prepare reviewed window/door derivatives of a hash-bound inferred park shell."""
import argparse
import json
from pathlib import Path
from functools import lru_cache
import numpy as np
from tools.generate_surveyed_park import ID,NAMES,chunk_volume,export
from voxel_mapper.facade_openings import candidate_openings,plan_openings
from voxel_mapper.public_evidence import sha

def prepare(baseline,manifest,output,*,review=None):
    if output.exists():raise ValueError("Fresh derivative directory required")
    meta=json.loads((baseline/"park.json").read_text())
    identity=sha(baseline/"park.npz")
    if identity!=meta["payload_sha256"]:raise ValueError("Baseline hash mismatch")
    if meta.get("geometry_inference") is not True:raise ValueError("Inferred shell payload required")
    source=json.loads(manifest.read_text())
    if source["baseline_payload_sha256"]!=identity:raise ValueError("Manifest baseline mismatch")
    if NAMES[:len(meta["native_palette"])]!=meta["native_palette"]:raise ValueError("Baseline palette mismatch")
    with np.load(baseline/"park.npz",allow_pickle=False) as a:arrays=dict(a)
    if any(k.startswith("opening_") for k in arrays):raise ValueError("Refusing to stack opening layers")
    # The registered facade evidence must be supplied, not downloaded implicitly.
    for face in source["faces"]:
        path=manifest.parent/face["source_file"]
        if not path.is_file() or sha(path)!=face["source_sha256"]:raise ValueError("Facade evidence hash mismatch")
    ids={str(r["TOID"]) for r in meta["building_features"] if r["status"]=="complete_inferred_envelope"}
    if any(str(f["feature_id"]) not in ids for f in source["faces"]):raise ValueError("Unsupported feature identity")
    candidates=candidate_openings(source["faces"])
    approved=[]
    if review:
        reviewed=json.loads(review.read_text())
        if reviewed["manifest_sha256"]!=sha(manifest) or reviewed["baseline_payload_sha256"]!=identity:raise ValueError("Review identity mismatch")
        approved=reviewed["approved_candidate_ids"]
    @lru_cache(maxsize=16)
    def chunk(cx,cz):return chunk_volume(arrays,cx,cz,meta["ground_base_y"])
    def block_at(x,y,z):
        v,start=chunk(x//16,z//16)
        return int(v[x%16,y-start,z%16]) if start<=y<start+v.shape[1] else 0
    payload,report=plan_openings(arrays,candidates,approved,ID,block_at)
    chunk.cache_clear()
    output.mkdir(parents=True)
    np.savez_compressed(output/"park.npz",**arrays,**payload)
    meta["facade_openings"]={**report,"baseline_payload_sha256":identity,"manifest_sha256":sha(manifest),
        "review_sha256":sha(review) if review else None,
        "limitations":["Source registration and face attribution are supplied, not independently validated.",
                       "Candidates are extracted from supplied semantic masks, not automatically detected in raw imagery.",
                       "Window glass and open door passages are visual proxies; no door block states, interiors or client validation."]}
    meta["native_palette"]=NAMES
    meta["payload_sha256"]=sha(output/"park.npz")
    (output/"park.json").write_text(json.dumps(meta,indent=2))
    (output/"opening-report.json").write_text(json.dumps(meta["facade_openings"],indent=2))
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("baseline","manifest","packed"):p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--review",type=Path)
    for name in ("output","work","template-native"):p.add_argument("--"+name,type=Path)
    a=p.parse_args()
    if any((a.output,a.work,a.template_native)) and not all((a.output,a.work,a.template_native)):
        p.error("Provide all native export arguments or none")
    r=prepare(a.baseline,a.manifest,a.packed,review=a.review)
    print(r["counts"],r["changed_voxels"])
    if a.output:export(a.packed,a.output,a.work,a.template_native)
if __name__=="__main__":main()

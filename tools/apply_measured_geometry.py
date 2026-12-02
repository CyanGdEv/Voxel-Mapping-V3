"""Build a fresh air-only measured derivative, optionally export with native readback."""
import argparse,json
from functools import lru_cache
from pathlib import Path
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.measured_placement import plan
from tools.generate_surveyed_park import ID,NAMES,chunk_volume,export
from tools.fuse_geometry_evidence import run as replay

def prepare(baseline,scene,source,review,approval,packed,*,context=None):
    if packed.exists():raise ValueError("Fresh derivative required")
    meta=json.loads((baseline/"park.json").read_text());identity=sha(baseline/"park.npz")
    if meta["payload_sha256"]!=identity or meta["crs"]!="EPSG:27700":raise ValueError("Exact baseline required")
    if NAMES[:len(meta["native_palette"])]!=meta["native_palette"]:raise ValueError("Palette mismatch")
    approved=json.loads(approval.read_text())
    if approved["baseline_payload_sha256"]!=identity or approved["baseline_metadata_sha256"]!=sha(baseline/"park.json") or approved["review_sha256"]!=sha(review):
        raise ValueError("Approval is not bound to exact baseline and point review")
    if approved.get("context_sha256")!=(sha(context) if context else None):raise ValueError("Context identity mismatch")
    with np.load(baseline/"park.npz",allow_pickle=False) as data:a=dict(data)
    if list(a["ground_y"].shape)!=meta["shape"] or any(k.startswith("measured_") for k in a):
        raise ValueError("Baseline grid mismatch or already applied measured layer")
    grid={"shape":meta["shape"],"transform":meta["grid_transform"],"vertical_offset_m":meta["vertical_offset_m"],"frame":"production_baseline"}
    # Never trust a supplied ledger: regenerate against original cropped LAS
    # and exact DTM, then evaluate reviewed cells in the production frame.
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"ledger";replay(scene,source,path,grid,context,review)
        ledger=json.loads((path/"ledger.json").read_text())
        ledger_hash=sha(path/"ledger.json")
    if approved["scene_sha256"]!=ledger["scene_sha256"] or approved["source_sha256"]!=ledger["source"]["sha256"]:
        raise ValueError("Approval source mismatch")
    @lru_cache(maxsize=16)
    def volume(cx,cz):return chunk_volume(a,cx,cz,meta["ground_base_y"])
    def at(x,y,z):
        v,start=volume(x//16,z//16)
        if y<start:return -1
        return int(v[x%16,y-start,z%16]) if y<start+v.shape[1] else 0
    payload,report=plan(ledger,approved["cells"],a,ID,at)
    # Exact chunk delta check before writing a derivative. Existing blocks
    # must remain identical, including prior sparse edits and non-target air.
    composed={**a,**payload};h,w=a["ground_y"].shape;checked=0
    for idx,(lo,hi) in enumerate(zip(payload["measured_chunk_offsets"][:-1],payload["measured_chunk_offsets"][1:])):
        if hi==lo:continue
        cx=idx%(w//16);cz=idx//(w//16)
        before,start=volume(cx,cz);after,start2=chunk_volume(composed,cx,cz,meta["ground_base_y"])
        if start!=start2 or after.shape[1]<before.shape[1]:raise ValueError("Composition frame changed")
        expected=np.zeros_like(after);expected[:,:before.shape[1],:]=before
        for (x,y,z),b in zip(payload["measured_xyz"][lo:hi],payload["measured_block"][lo:hi]):
            local=(x%16,y-start,z%16)
            if expected[local]!=0:raise ValueError("Approved cell no longer air")
            expected[local]=b
        if not np.array_equal(expected,after):raise ValueError("Unexpected chunk changes")
        checked+=1
    volume.cache_clear()
    packed.mkdir(parents=True);np.savez_compressed(packed/"park.npz",**composed)
    meta["native_palette"]=NAMES
    meta["reviewed_measured_placement"]={**report,"baseline_payload_sha256":identity,"baseline_metadata_sha256":approved["baseline_metadata_sha256"],
        "approval_sha256":sha(approval),"review_sha256":sha(review),"ledger_sha256":ledger_hash,
        "affected_chunks_delta_verified":checked,"limitations":["Explicitly reviewed full-block representation of measured returns only; no inferred connection or geometry.",
        "Semantic review, selected material and current as-built validity require human verification."]}
    meta["payload_sha256"]=sha(packed/"park.npz")
    (packed/"park.json").write_text(json.dumps(meta,indent=2))
    return meta["reviewed_measured_placement"]

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("baseline","scene","source","review","approval","packed"):p.add_argument("--"+k,type=Path,required=True)
    for k in ("context","output","work","template-native"):p.add_argument("--"+k,type=Path)
    a=p.parse_args()
    if any((a.output,a.work,a.template_native)) and not all((a.output,a.work,a.template_native)):p.error("All native arguments required")
    print(json.dumps(prepare(a.baseline,a.scene,a.source,a.review,a.approval,a.packed,context=a.context),indent=2))
    if a.output:export(a.packed,a.output,a.work,a.template_native)

"""Experimental public-area adapter: no premium data or assumed missing terrain."""
import argparse
import json
from pathlib import Path
import time
from studio.geography import plan, DATUM_CACHE, GRID_NAME

def choose_spawn(ground, paths, buildings, water, wall, canopy, boundary):
    import numpy as np
    h,w=ground.shape
    # Spawn on clear ground, not a building, water or obstructed cell.
    safe=~(buildings|water)&(wall==-32768)&(canopy==-32768)&(boundary==-32768)&(ground<=315)
    z,x=np.where(safe&paths)
    if not len(x):z,x=np.where(safe)
    if not len(x):raise ValueError("No clear spawn in selected area.")
    i=np.argmin((x-(w-1)/2)**2+(z-(h-1)/2)**2)
    sx,sz=int(x[i]),int(z[i])
    return [sx,int(ground[sz,sx])+3,sz]

def resolve_plan(bounds, expected):
    p=plan(bounds)
    if p["status"]!="planned":
        raise ValueError(p["reason"])
    if not isinstance(expected,list) or any(type(v) is not int for v in expected) or expected!=p["bounds_bng"]:
        raise ValueError("Selection plan changed. Validate the extent again.")
    return p

def emit(stage):
    print("STUDIO_EVENT "+json.dumps({"stage":stage}),flush=True)

def run(root,bounds,expected):
    p=resolve_plan(bounds,expected)
    from tools.build_public_park import acquire,prepare,strict_derivative,make_reference,export
    from voxel_mapper.public_evidence import sha
    root.mkdir(parents=True,exist_ok=False)
    (root/"selection.json").write_text(json.dumps(p,indent=2))
    def stage(name):
        emit(name)
        # Atomic replacement: the server sees only the latest complete event.
        tmp=root/"stage.tmp"
        tmp.write_text(json.dumps({"stage":name}),encoding="utf-8")
        tmp.replace(root/"stage.json")
    source=root/"source"
    config={"park":"Custom area","bounds_bng":p["bounds_bng"],"studio_custom_extent":True}
    times={}
    stage("acquiring public terrain and mapping")
    start=time.monotonic()
    cache=DATUM_CACHE if (DATUM_CACHE/"proj-grids"/GRID_NAME).is_file() else None
    acquire("custom-area",source,config_override=config,datum_cache=cache)
    times["acquisition_s"]=time.monotonic()-start
    stage("reconstructing selected area")
    start=time.monotonic()
    prepare(source,root/"staging")
    meta=strict_derivative(root/"staging",source,root/"packed")
    times["prepare_s"]=time.monotonic()-start
    w,h=p["width_m"],p["height_m"]
    x0,y0,x1,y1=p["bounds_bng"]
    if (meta["bounds_bng"]!=p["bounds_bng"] or meta["shape"]!=[h,w] or
        meta["crs"]!="EPSG:27700" or meta["grid_transform"]!=[1,0,x0,0,-1,y1] or
        meta["payload_sha256"]!=sha(root/"packed/park.npz") or
        meta["strict_public_inspection"]["source_receipt_sha256"]!=sha(source/"source-receipt.json")):
        raise ValueError("Packed extent or source checksum mismatch.")
    stage("preparing real voxel preview")
    from studio.world_preview import optional_preview
    optional_preview(root/"packed",root)
    stage("encoding and validating Bedrock chunks")
    start=time.monotonic()
    ref=make_reference(root/"native-reference")
    result=export(root/"packed",root/"custom-area.mcworld",root/"native",ref,
                  progress=stage)
    times["export_and_readback_s"]=time.monotonic()-start
    if result["chunks"]!=p["chunks"] or result["archive_roundtrip_passed"] is not True:
        raise ValueError("Export coverage or readback mismatch.")
    summary={"park":"custom-area","selection":p,"timings":times,
             "output_sha256":result["output_sha256"],"chunks":result["chunks"],
             "full_volume_voxels_checked":result["full_volume_voxels_checked"],
             "archive_roundtrip_passed":True,"limitations":result["limitations"]}
    (root/"summary.json").write_text(json.dumps(summary,indent=2))
    stage("verified")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--bounds",required=True)
    parser.add_argument("--expected-grid",required=True)
    args=parser.parse_args()
    run(args.output,json.loads(args.bounds),json.loads(args.expected_grid))

"""Repeatable offline benchmark of mapped detail planning and chunk composition.

Synthetic workload only. No external sources, native writer or competitor runtime.
"""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import time
import tracemalloc
import numpy as np
from voxel_mapper.environment_details import plan_details
from tools.generate_surveyed_park import ID, chunk_volume

def workload(size):
    if size < 32 or size % 16 or size > 2048:
        raise ValueError("Size must be 32..2048 and divisible by 16")
    shape=(size,size)
    arrays={k:np.full(shape,-32768,np.int16) for k in
        ("roof_y","wall_top","seam_low","boundary_top","canopy_y","trunk_top")}
    arrays.update(ground_y=np.full(shape,70,np.int16),
        ground_material=np.full(shape,ID["grass_block"],np.uint8),
        roof_half=np.zeros(shape,bool),step_slabs=np.zeros(shape,bool),
        lowcover=np.zeros(shape,np.uint8),surface_classes=np.zeros(shape,np.uint8))
    features=[]
    for z in range(4,size-3,8):
        arrays["surface_classes"][z-2,:]=4
        for x in range(4,size-3,8):
            features.append({"id":f"{x}:{z}","east":x+.5,"north":size-z-.5,
                             "tags":{"amenity":"bench"}})
    # Reject every fourth candidate by an existing native grass block.
    for feature in features[::4]:
        x=int(feature["east"]);z=int(size-feature["north"])
        arrays["lowcover"][z,x]=ID["short_grass"]
    return arrays,features

def run(size, repeats):
    arrays,features=workload(size)
    def occupied(x,y,z):
        return y==71 and arrays["lowcover"][z,x]!=0
    def plan(items):
        return plan_details(arrays,items,[1,0,0,0,-1,size],ID,occupied)
    samples=[]
    for _ in range(repeats):
        start=time.perf_counter()
        payload,report=plan(features)
        samples.append(time.perf_counter()-start)
    tracemalloc.start()
    replay,_=plan(reversed(features))
    _,peak=tracemalloc.get_traced_memory()
    tracemalloc.stop()
    for key in payload:
        np.testing.assert_array_equal(payload[key],replay[key])
    expected=len(features)-len(features[::4])
    if report["counts"]!={"native_collision":len(features[::4]),"placed_inferred":expected}:
        raise AssertionError(report["counts"])
    if report["placed_voxels"]!=expected*4:
        raise AssertionError("Incorrect whole-object count")
    digest=hashlib.sha256()
    compose_seconds=0
    added=0
    for cz in range(size//16):
        for cx in range(size//16):
            old,start=chunk_volume(arrays,cx,cz,58)
            t=time.perf_counter()
            new,new_start=chunk_volume({**arrays,**payload},cx,cz,58)
            compose_seconds+=time.perf_counter()-t
            if start!=new_start or new.shape!=old.shape:
                raise AssertionError("Unexpected benchmark height extent")
            if not np.array_equal(new[old!=0],old[old!=0]):
                raise AssertionError("Baseline block overwritten")
            added+=int(np.count_nonzero((old==0)&(new!=0)))
            digest.update(new.astype("<u2",copy=False).tobytes())
    if added!=expected*4:
        raise AssertionError("Native composition dropped or duplicated blocks")
    return {"grid_m":size,"candidates":len(features),"accepted_objects":expected,
            "rejected_objects":len(features)-expected,"added_voxels":added,
            "protected_baseline_changes":0,"deterministic_replay":True,
            "plan_seconds_median":statistics.median(samples),
            "plan_features_per_second":len(features)/statistics.median(samples),
            "python_traced_peak_bytes":peak,"chunk_compose_seconds":compose_seconds,
            "chunks":(size//16)**2,"composed_sha256":digest.hexdigest()}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sizes",nargs="+",type=int,default=[128,512])
    p.add_argument("--repeats",type=int,default=3)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if a.repeats<1: p.error("repeats must be positive")
    report={"schema":"environment-detail-benchmark-v1","scope":"synthetic offline; not a head-to-head Arnis result",
            "results":[run(s,a.repeats) for s in a.sizes]}
    a.output.write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
if __name__=="__main__":
    main()

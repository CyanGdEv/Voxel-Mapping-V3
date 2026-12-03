"""Offline chunk-aligned partition plans. No acquisition or world export.

Regions own disjoint core chunks. Context halos are input only; they must
never be independently exported or merged as complete worlds.
"""
import argparse
import json
import math
from pathlib import Path
from hashlib import sha256

CORE=1024
HALO=64
MAX_REGIONS=4096
CHUNK=16
MAX_NATIVE_AREA=4_000_000

def partition(bounds,core=CORE,halo=HALO):
    if len(bounds)!=4 or any(type(v) is not int or v%CHUNK for v in bounds):
        raise ValueError("Expected chunk-aligned integer BNG bounds.")
    if type(core) is not int or type(halo) is not int or core<CHUNK or halo<0 or core%CHUNK or halo%CHUNK or (core+2*halo)**2>MAX_NATIVE_AREA:
        raise ValueError("Region and halo must fit the native engine budget.")
    w,s,e,n=bounds
    if not (0<=w<e<=700000 and 0<=s<n<=1300000):
        raise ValueError("Bounds outside supported British National Grid envelope.")
    nx=math.ceil((e-w)/core);nz=math.ceil((n-s)/core)
    if nx*nz>MAX_REGIONS:raise ValueError("Selection exceeds planning budget; split the selection.")
    regions=[]
    for row in range(nz):
        for col in range(nx):
            x0=w+col*core;x1=min(x0+core,e)
            y1=n-row*core;y0=max(y1-core,s)
            context=[max(w,x0-halo),max(s,y0-halo),min(e,x1+halo),min(n,y1+halo)]
            regions.append({"id":f"r{row:04d}-c{col:04d}","core_bounds_bng":[x0,y0,x1,y1],
                            "context_bounds_bng":context,"chunk_offset":[(x0-w)//CHUNK,(n-y1)//CHUNK],
                            "core_chunks":(x1-x0)*(y1-y0)//CHUNK**2})
    chunks=(e-w)*(n-s)//CHUNK**2
    assert sum(r["core_chunks"] for r in regions)==chunks
    result={"schema":1,"status":"plan_only","bounds_bng":list(bounds),"grid_transform":[1,0,w,0,-1,n],
            "area_m2":(e-w)*(n-s),"width_m":e-w,"height_m":n-s,"chunks":chunks,
            "region_count":len(regions),"core_side_m":core,"halo_m":halo,
            "max_region_context_m2":max((r["context_bounds_bng"][2]-r["context_bounds_bng"][0])*(r["context_bounds_bng"][3]-r["context_bounds_bng"][1]) for r in regions),
            "verification_volume_bytes_upper_bound":chunks*CHUNK**2*384*2,
            "regions":regions,"global_vertical_policy":"unresolved: common ODN to Minecraft Y required",
            "generation_enabled":False}
    result["plan_sha256"]=sha256(json.dumps(result,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return result

def from_wgs84(bounds,datum_directory):
    if not isinstance(bounds,(list,tuple)) or len(bounds)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) for v in bounds):
        raise ValueError("Select valid WGS84 bounds.")
    w,s,e,n=bounds
    if not (-9<w<e<3 and 49<s<n<61):raise ValueError("Selection outside UK planning envelope.")
    from pyproj import datadir
    from pyproj.transformer import TransformerGroup
    path=Path(datum_directory)/"proj-grids"
    if path.is_dir():datadir.append_data_dir(str(path.resolve()))
    group=TransformerGroup(4326,27700,always_xy=True,allow_ballpark=False)
    if not group.best_available or not group.transformers or not 0<=group.transformers[0].accuracy<=1:
        raise ValueError("Accurate OSTN15 grid unavailable. Complete a supported small-area setup first; no coarse projection was substituted.")
    w,s,e,n=group.transformers[0].transform_bounds(*bounds,densify_pts=41,errcheck=True)
    return partition([math.floor(w/16)*16,math.floor(s/16)*16,math.ceil(e/16)*16,math.ceil(n/16)*16])

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bounds",nargs=4,type=int,help="Chunk-aligned BNG west south east north")
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    args.output.write_text(json.dumps(partition(args.bounds),indent=2),encoding="utf-8")

if __name__=="__main__":main()

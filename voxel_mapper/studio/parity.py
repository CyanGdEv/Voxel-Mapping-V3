"""Private, offline comparison of two packed Phase 55 reconstruction outputs.

Compare identical input/policy runs only. No provider access or world publication.
Array and composed-volume mismatch counts are evidence of equivalence, not
physical accuracy or Minecraft client certification.
"""
import argparse
import json
from pathlib import Path
import time
import numpy as np
from voxel_mapper.public_evidence import sha

IDENTITY=("shape","bounds_bng","grid_transform","crs","vertical_offset_m","ground_base_y","native_palette","spawn_xyz")
def compare(reference,candidate,compose=None):
    started=time.perf_counter()
    reference,candidate=Path(reference),Path(candidate)
    if compose is None:
        from tools.generate_surveyed_park import chunk_volume
        compose=chunk_volume
    metas=[json.loads((p/"park.json").read_text()) for p in (reference,candidate)]
    for p,m in zip((reference,candidate),metas):
        if sha(p/"park.npz")!=m["payload_sha256"]:raise ValueError("Packed input checksum mismatch")
    left,right=metas
    mismatched=[k for k in IDENTITY if k not in left or k not in right or left[k]!=right[k]]
    report={"schema":1,"metadata_mismatches":mismatched,"arrays":{},"chunks_compared":0,"different_chunks":0,"different_voxels":0,"voxels_compared":0,"passed":False}
    if mismatched:return report
    h,w=left["shape"]
    if min(h,w)<16 or h%16 or w%16 or h*w>4_000_000:raise ValueError("Invalid comparison grid")
    with np.load(reference/"park.npz",allow_pickle=False) as a,np.load(candidate/"park.npz",allow_pickle=False) as b:
        for k in sorted(set(a.files)|set(b.files)):
            if k not in a or k not in b:report["arrays"][k]={"status":"missing"};continue
            x,y=a[k],b[k]
            if x.shape!=y.shape or x.dtype!=y.dtype:report["arrays"][k]={"status":"shape_or_dtype"};continue
            # Bounded temporaries for large rasters.
            different=0
            xx,yy=x.reshape(-1),y.reshape(-1)
            for start in range(0,xx.size,262144):
                u,v=xx[start:start+262144],yy[start:start+262144]
                same=u==v
                if u.dtype.kind in "fc":same|=np.isnan(u)&np.isnan(v)
                different+=int(np.count_nonzero(~same))
            report["arrays"][k]={"status":"equal" if not different else "different","different_cells":different}
        if any(x['status'] in ('missing','shape_or_dtype') for x in report['arrays'].values()):
            report['elapsed_s']=round(time.perf_counter()-started,3)
            return report
        # Materialize once per run; NpzFile otherwise reloads every chunk lookup.
        av,bv=dict(a),dict(b)
        for cz in range(h//16):
            for cx in range(w//16):
                v,vs=compose(av,cx,cz,left["ground_base_y"]);q,qs=compose(bv,cx,cz,right["ground_base_y"])
                lo=min(vs,qs);hi=max(vs+v.shape[1],qs+q.shape[1])
                if lo<-64 or hi>320:raise ValueError("Vertical comparison range invalid")
                vv=np.zeros((16,hi-lo,16),np.uint16);qq=np.zeros_like(vv)
                vv[:,vs-lo:vs-lo+v.shape[1],:]=v;qq[:,qs-lo:qs-lo+q.shape[1],:]=q
                n=int(np.count_nonzero(vv!=qq))
                report["chunks_compared"]+=1;report["voxels_compared"]+=vv.size
                report["different_chunks"]+=bool(n);report["different_voxels"]+=n
    report["passed"]=report["different_chunks"]==0 and all(x["status"]=="equal" for x in report["arrays"].values())
    report["elapsed_s"]=round(time.perf_counter()-started,3)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference",type=Path);p.add_argument("candidate",type=Path);p.add_argument("--report",required=True,type=Path)
    args=p.parse_args();result=compare(args.reference,args.candidate)
    args.report.write_text(json.dumps(result,indent=2),encoding="utf-8")
    raise SystemExit(0 if result["passed"] else 1)

if __name__=="__main__":main()

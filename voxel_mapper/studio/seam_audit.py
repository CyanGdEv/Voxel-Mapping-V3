"""Private, offline cross-region diagnostics. Never changes or publishes a world.

Compare the same global chunks in overlapping contexts. Load one raster pack
at a time; first-side volumes are held in a bounded private temporary spool.
A disagreement is evidence to investigate, not authority to select a winner.
"""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import time
import zlib
import numpy as np
from .regional_world import read_plan,region_meta,bounded_parallel,regional_workers,validate_volume,disk_check
from .regional_patterns import composer
from voxel_mapper.incremental_chunks import digest

MAX_SPOOL=2_500_000_000
MAX_EXAMPLES=64

def intersect(a,b):
    w,s,e,n=max(a[0],b[0]),max(a[1],b[1]),min(a[2],b[2]),min(a[3],b[3])
    return (w,s,e,n) if w<e and s<n else None

def pairs(regions):
    # Sweep on easting, retaining only contexts that can still overlap.
    active=[]
    for r in sorted(regions,key=lambda r:(r["context_bounds_bng"][0],r["id"])):
        box=r["context_bounds_bng"]
        active=[q for q in active if q["context_bounds_bng"][2]>box[0]]
        for q in active:
            overlap=intersect(q["context_bounds_bng"],box)
            if overlap:yield q,r,overlap
        active.append(r)

def overlap_coords(plan,region,overlap):
    w,_,_,n=region["context_bounds_bng"]
    gw,_,_,gn=plan["bounds_bng"]
    x0,y0,x1,y1=overlap
    for north in range(y1,y0,-16):
        for east in range(x0,x1,16):
            yield (east-gw)//16,(gn-north)//16,(east-w)//16,(n-north)//16

def normalise(v,start):
    out=np.zeros((16,384,16),dtype="<u2")
    out[:,start+64:start+64+v.shape[1],:]=v
    return out

def compare_chunk(a,b,gx,gz,names,max_examples=MAX_EXAMPLES):
    if a.shape!=(16,384,16) or b.shape!=a.shape:raise ValueError("Seam volume shape differs.")
    mismatch=a!=b
    count=int(mismatch.sum())
    if not count:return {"different_voxels":0,"left_only":0,"right_only":0,"material_differences":0,"surface_height_columns":0,"max_height_delta":0,"examples":[],"materials":Counter()}
    left=int((mismatch&(a!=0)&(b==0)).sum());right=int((mismatch&(a==0)&(b!=0)).sum())
    heights=np.arange(-64,320,dtype=np.int16)[None,:,None]
    delta=np.abs(np.where(a!=0,heights,-65).max(axis=1)-np.where(b!=0,heights,-65).max(axis=1))
    ids=a[mismatch].astype(np.int64)*len(names)+b[mismatch]
    values,counts=np.unique(ids,return_counts=True)
    material_pairs=Counter({(names[int(k)//len(names)],names[int(k)%len(names)]):int(v) for k,v in zip(values,counts)})
    examples=[]
    for x,y,z in np.argwhere(mismatch)[:max_examples]:
        examples.append({"world_xyz":[gx*16+int(x),int(y)-64,gz*16+int(z)],
                         "left":names[int(a[x,y,z])],"right":names[int(b[x,y,z])]})
    return {"different_voxels":count,"left_only":left,"right_only":right,"material_differences":count-left-right,
            "surface_height_columns":int((delta!=0).sum()),"max_height_delta":int(delta.max()),"examples":examples,"materials":material_pairs}

def audit(plan_path,packs,*,workers=None,temp_root=None,checkpoint=lambda:None,progress=lambda e:None):
    from tools.generate_surveyed_park import NAMES
    plan=read_plan(plan_path);packs=Path(packs).resolve();workers=regional_workers(workers)
    started=time.perf_counter();metas={};base=320;policies=set()
    for r in plan["regions"]:
        checkpoint();path,m,receipt=region_meta(r,packs,NAMES);composer(m)
        if m["vertical_offset_m"]!=-32:raise ValueError("Unsupported vertical registration.")
        base=min(base,m["ground_base_y"]);policies.add(m.get("regional_pattern_policy","legacy-local"))
        metas[r["id"]]=(path,m,receipt)
    if len(policies)!=1 or not -64<=base<320:raise ValueError("Incompatible seam audit policies or backing depth.")
    counts={k:0 for k in ("pairs_compared","overlap_chunk_comparisons","different_chunks","different_voxels","left_only","right_only","material_differences","surface_height_columns","max_height_delta")}
    worst=[];examples=[];materials=Counter()
    def volumes(r,overlap):
        path,m,receipt=metas[r["id"]]
        _,_,fresh=region_meta(r,packs,NAMES)
        if fresh!=receipt:raise ValueError("Seam input changed during audit.")
        with np.load(path/"park.npz",allow_pickle=False) as a:arrays=dict(a)
        compose=composer(m)
        def chunk(item):
            gx,gz,cx,cz=item;v,start=compose(arrays,cx,cz,base)
            validate_volume(v,start,NAMES)
            return gx,gz,normalise(v,start)
        with closing(bounded_parallel(chunk,overlap_coords(plan,r,overlap),workers,checkpoint)) as stream:
            yield from stream
    for left,right,overlap in pairs(plan["regions"]):
        checkpoint()
        # Use a fresh private temp file for each pair and release it immediately.
        # Spool only overlapping chunks, not the whole native world.
        with tempfile.TemporaryDirectory(prefix="voxel-seams-",dir=temp_root) as tmp:
            disk_check(tmp);total=0
            with closing(sqlite3.connect(Path(tmp)/"overlap.sqlite")) as db:
                db.execute("CREATE TABLE expected(x INTEGER,z INTEGER,blob BLOB,PRIMARY KEY(x,z))")
                with db,closing(volumes(left,overlap)) as stream:
                    for gx,gz,v in stream:
                        blob=zlib.compress(v.tobytes(),1);total+=len(blob)+128
                        if total>MAX_SPOOL:raise ValueError("Seam comparison spool exceeds private disk budget.")
                        if total%(32*1024**2)<len(blob)+128:disk_check(tmp)
                        db.execute("INSERT INTO expected VALUES (?,?,?)",(gx,gz,blob))
                pair={k:0 for k in ("overlap_chunk_comparisons","different_chunks","different_voxels","left_only","right_only","material_differences","surface_height_columns","max_height_delta")}
                with closing(volumes(right,overlap)) as stream:
                    for gx,gz,v in stream:
                        row=db.execute("SELECT blob FROM expected WHERE x=? AND z=?",(gx,gz)).fetchone()
                        if row is None:raise ValueError("Overlap chunk registration differs.")
                        a=np.frombuffer(zlib.decompress(row[0]),dtype="<u2").reshape(16,384,16)
                        data=compare_chunk(a,v,gx,gz,NAMES,max_examples=max(0,MAX_EXAMPLES-len(examples)))
                        pair["overlap_chunk_comparisons"]+=1;pair["different_chunks"]+=bool(data["different_voxels"])
                        for k in ("different_voxels","left_only","right_only","material_differences","surface_height_columns"):pair[k]+=data[k]
                        pair["max_height_delta"]=max(pair["max_height_delta"],data["max_height_delta"])
                        materials.update(data["materials"])
                        examples.extend({"left_region":left["id"],"right_region":right["id"],**e} for e in data["examples"])
                expected=(overlap[2]-overlap[0])*(overlap[3]-overlap[1])//256
                if pair["overlap_chunk_comparisons"]!=expected or db.execute("SELECT count(*) FROM expected").fetchone()[0]!=expected:
                    raise ValueError("Incomplete overlap comparison.")
                pair.update(left=left["id"],right=right["id"],bounds_bng=list(overlap))
        counts["pairs_compared"]+=1
        for k in pair:
            if k in counts:
                counts[k]=max(counts[k],pair[k]) if k=="max_height_delta" else counts[k]+pair[k]
        if pair["different_voxels"]:
            worst.append(pair);worst.sort(key=lambda p:(-p["different_voxels"],p["left"],p["right"]));del worst[32:]
        progress({"stage":"seam_compared","left":left["id"],"right":right["id"],"different_voxels":pair["different_voxels"]})
    return {"schema":1,"plan_sha256":plan["plan_sha256"],"regional_pattern_policy":next(iter(policies)),
            "global_base_y":base,"workers":workers,"pairwise_counts_may_repeat_global_cells":True,
            "passed":counts["different_voxels"]==0 and (plan["region_count"]==1 or counts["pairs_compared"]>0),
            **counts,"worst_pairs":worst,"examples":examples,
            "block_transitions":[{"left":a,"right":b,"voxels":v} for (a,b),v in materials.most_common(24)],
            "elapsed_s":time.perf_counter()-started,"source_accuracy_verified":False}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("plan",type=Path);p.add_argument("packs",type=Path)
    p.add_argument("--report",type=Path,required=True);p.add_argument("--private-temp",type=Path,required=True);p.add_argument("--workers",type=int)
    a=p.parse_args()
    if not a.private_temp.is_dir() or a.report.exists():p.error("Use an existing private temporary directory and a fresh report path.")
    result=audit(a.plan,a.packs,workers=a.workers,temp_root=a.private_temp)
    with a.report.open("x",encoding="utf-8") as out:json.dump(result,out,indent=2)
    raise SystemExit(0 if result["passed"] else 1)
if __name__=="__main__":main()

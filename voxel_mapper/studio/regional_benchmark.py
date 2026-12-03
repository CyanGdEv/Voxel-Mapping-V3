"""Repeatable offline regional assembly benchmark using synthetic packed data.
Measures assembly and readback, not acquisition or real-world accuracy.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import sys
import threading
import time
import numpy as np
from .large_world import partition
from .regional_patterns import POLICY,global_pattern
from .regional_world import assemble
from .seam_audit import audit
from voxel_mapper.public_evidence import sha

def fixture(root,side=256,core=128,halo=16):
    from tools.generate_surveyed_park import NAMES,ID
    root=Path(root)
    if type(side) is not int or side<32 or side%16 or side>10000 or core>=side or halo<16:
        raise ValueError("Use a bounded aligned multi-region synthetic fixture.")
    bounds=[400000,340000,400000+side,340000+side]
    plan=partition(bounds,core,halo)
    root.mkdir(parents=True,exist_ok=False)
    plan_path=root/"plan.json";plan_path.write_text(json.dumps(plan),encoding="utf-8")
    packs=root/"packs";packs.mkdir()
    for r in plan["regions"]:
        folder=packs/r["id"];folder.mkdir()
        w,s,e,n=r["context_bounds_bng"];shape=(n-s,e-w)
        z,x=np.indices(shape,dtype=np.int32);x+=w-bounds[0];z+=bounds[3]-n
        ground=(48+(x//32+z//64)%9).astype(np.int16)
        random=global_pattern(x,z,(bounds[0],-bounds[3]))
        material=np.where(random<70,ID["grass_block"],ID["coarse_dirt"]).astype(np.uint16)
        road=(z%64<6)|(x%96<5)
        material[road]=np.where(random[road]<65,ID["stone"],ID["andesite"])
        pond=(x>side//4-12)&(x<side//4+12)&(z>side//3)&(z<2*side//3)&~road
        material[pond]=ID["water"];ground[pond]=48
        blank=np.full(shape,-32768,np.int16)
        bed=blank.copy();bed[pond]=45
        wall_line=(x%80==30)&~road&~pond
        boundary=blank.copy();boundary[wall_line]=ground[wall_line]+3
        building=(abs(x-side//2)<10)&(abs(z-side//2)<12)&~pond&~road
        roof=blank.copy();roof[building]=ground[building]+5
        wall=blank.copy();wall[building]=roof[building]
        low=blank.copy();low[building]=roof[building]-1
        a={"ground_y":ground,"ground_material":material,"roof_y":roof,"wall_top":wall,
           "boundary_top":boundary,"canopy_y":blank.copy(),"trunk_top":blank.copy(),
           "seam_low":low,"roof_half":building&(random<25),"step_slabs":np.zeros(shape,bool),
           "lowcover":np.zeros(shape,np.uint16),"surveyed_bed_y":bed}
        np.savez_compressed(folder/"park.npz",**a)
        cw,cs,ce,cn=r["core_bounds_bng"];sx,sz=cw-w+1,n-cn+1
        m={"park":"Synthetic benchmark","bounds_bng":[w,s,e,n],"shape":list(shape),"grid_transform":[1,0,w,0,-1,n],
           "crs":"EPSG:27700","native_palette":NAMES,"vertical_offset_m":-32,"ground_base_y":36,
           "regional_pattern_policy":POLICY,"regional_pattern_origin":[w,-n],
           "spawn_xyz":[sx,int(ground[sz,sx])+3,sz],"payload_sha256":sha(folder/"park.npz")}
        (folder/"park.json").write_text(json.dumps(m),encoding="utf-8")
    return plan_path,packs,plan

def native_digest(path):
    from .bedrock_storage import Database
    h=hashlib.sha256();count=0
    with Database(Path(path)/"db",create=False) as db:
        for key,value in db.items():
            h.update(struct.pack("<II",len(key),len(value)));h.update(key);h.update(value);count+=1
    return h.hexdigest(),count

class MemorySampler:
    """50 ms sampled process RSS; not an exact OS peak or GPU measurement."""
    def __enter__(self):
        self.peak=None;self.stop=threading.Event();self.thread=None
        try:
            import psutil
            self.process=psutil.Process()
        except (ImportError,OSError):return self
        def sample():
            while not self.stop.is_set():
                try:
                    rss=self.process.memory_info().rss
                    self.peak=max(self.peak or 0,rss)
                except (OSError,psutil.Error):pass
                self.stop.wait(.05)
        self.thread=threading.Thread(target=sample,daemon=True);self.thread.start()
        return self
    def __exit__(self,*exc):
        self.stop.set()
        if self.thread:self.thread.join()

def one_case(plan,packs,work,workers,report,write_chunks=16):
    work=Path(work);work.mkdir(exist_ok=False)
    begin=time.perf_counter()
    with MemorySampler() as sampler:
        result=assemble(plan,packs,work/"stage",work/"world.mcworld",workers=None if workers==0 else workers,write_chunks=write_chunks,
                        progress=lambda e:print(json.dumps(e),flush=True))
        digest,count=native_digest(work/"stage/native")
    elapsed=time.perf_counter()-begin
    out={"write_chunks":write_chunks,"requested_workers":"auto" if workers==0 else workers,"effective_workers":result["performance"]["chunk_workers"],
         "chunks":result["chunks"],"blocks":result["blocks"],"regions":result["regions"],
         "full_volume_voxels_checked":result["full_volume_voxels_checked"],
         "archive_roundtrip_passed":result["archive_roundtrip_passed"],
         "native_record_sha256":digest,"native_records":count,"elapsed_s":elapsed,
         "chunks_per_second":result["chunks"]/elapsed,"sampled_peak_process_rss_bytes":sampler.peak,
         "archive_bytes":(work/"world.mcworld").stat().st_size,"assembly":result["performance"]}
    Path(report).write_text(json.dumps(out,indent=2),encoding="utf-8")

def planning_scales():
    rows=[]
    for side in (2000,5008,10000,20000):
        p=partition([400000,340000,400000+side,340000+side])
        rows.append({"side_m":side,"area_m2":p["area_m2"],"regions":p["region_count"],"chunks":p["chunks"],
                     "native_cells_to_check":p["chunks"]*16*384*16,"generated":False})
    return rows

def benchmark(root,report,*,side=256,core=128,halo=16,workers=(1,4),write_sizes=(1,16)):
    root,report=Path(root).resolve(),Path(report).resolve()
    if report.exists() or root.exists() or root==report or root in report.parents:
        raise ValueError("Use a fresh private benchmark directory and separate report path.")
    if len(workers)<2 or len(set(workers))!=len(workers) or any(type(v) is not int or not 0<=v<=16 for v in workers):
        raise ValueError("Specify at least two distinct worker counts, 0 (auto) or 1–16.")
    if len(write_sizes)<2 or len(set(write_sizes))!=len(write_sizes) or any(type(v) is not int or not 1<=v<=64 for v in write_sizes):
        raise ValueError("Specify distinct write sizes, 1–64.")
    begin=time.perf_counter();plan,packs,p=fixture(root,side,core,halo)
    seam=audit(plan,packs,workers=min(max(workers),4),temp_root=root)
    if not seam["passed"]:raise ValueError("Synthetic seam test failed.")
    cases=[]
    # Compare batching at a fixed worker count, then thread scaling with
    # the largest configured batch. Avoid a full combinatorial test matrix.
    settings=[(workers[0],size) for size in write_sizes]+[(n,max(write_sizes)) for n in workers[1:]]
    for n,size in settings:
        label=f"{n}-batch-{size}";path=root/f"case-{label}.json"
        subprocess.run([sys.executable,"-m","voxel_mapper.studio.regional_benchmark","case",str(plan),str(packs),
                        str(root/f"run-{label}"),str(n),str(path),"--write-chunks",str(size)],check=True)
        cases.append(json.loads(path.read_text(encoding="utf-8")))
        case=cases[-1]
        if case["chunks"]!=p["chunks"] or case["full_volume_voxels_checked"]!=p["chunks"]*16*384*16 or not case["archive_roundtrip_passed"]:
            raise ValueError("Benchmark native verification incomplete.")
        if case["native_record_sha256"]!=cases[0]["native_record_sha256"] or case["blocks"]!=cases[0]["blocks"]:
            raise ValueError("Worker-count native output differs.")
        shutil.rmtree(root/f"run-{label}")
    for case in cases:case["speedup_vs_first"]=cases[0]["elapsed_s"]/case["elapsed_s"]
    result={"schema":1,"fixture":"Synthetic packed rasters; not source acquisition or real-place accuracy evidence.",
            "passed":True,"area_m2":p["area_m2"],"chunks":p["chunks"],"regions":p["region_count"],"worker_cases":cases,
            "seam_audit":{k:seam[k] for k in ("pairs_compared","overlap_chunk_comparisons","different_voxels","passed","elapsed_s")},
            "platform":platform.platform(),"python":platform.python_version(),"logical_cpus":os.cpu_count(),
            "native_records_identical":True,"planning_only_scales":planning_scales(),
            "elapsed_s":time.perf_counter()-begin,"paid_api_requests":0,"minecraft_client_tested":False}
    report.parent.mkdir(parents=True,exist_ok=True)
    with report.open("x",encoding="utf-8") as out:json.dump(result,out,indent=2)
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    p=sub.add_parser("run");p.add_argument("work",type=Path);p.add_argument("--report",type=Path,required=True)
    p.add_argument("--side",type=int,default=256);p.add_argument("--core",type=int,default=128)
    p.add_argument("--halo",type=int,default=16);p.add_argument("--workers",type=int,nargs="+",default=[1,4]);p.add_argument("--write-sizes",type=int,nargs="+",default=[1,16])
    c=sub.add_parser("case");c.add_argument("plan");c.add_argument("packs");c.add_argument("work");c.add_argument("workers",type=int);c.add_argument("report")
    c.add_argument("--write-chunks",type=int,default=16)
    a=parser.parse_args()
    if a.cmd=="case":one_case(a.plan,a.packs,a.work,a.workers,a.report,a.write_chunks)
    else:print(json.dumps(benchmark(a.work,a.report,side=a.side,core=a.core,halo=a.halo,workers=a.workers,write_sizes=a.write_sizes),indent=2))
if __name__=="__main__":main()

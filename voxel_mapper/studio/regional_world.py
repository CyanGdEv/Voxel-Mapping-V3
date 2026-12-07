"""Offline, resumable large-world assembly from prepared context-region packs.

No network calls. One active region bounds raster memory; chunk composition
and encoding run in a bounded thread pool.
The original composer remains the authority; an overlap disagreement fails
closed. This is an experimental assembly tool, not a live acquisition engine.
"""
import argparse
import hashlib
import io
import json
import os
import shutil
import sqlite3
import struct
import tempfile
import zipfile
from pathlib import Path
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
from contextlib import closing
import time
from .large_world import partition
from voxel_mapper.public_evidence import sha

def regional_workers(requested=None,cpu_count=None):
    """Auto leaves up to two logical CPUs free, with a conservative cap."""
    cpus=max(1,(os.cpu_count() or 1) if cpu_count is None else cpu_count)
    if requested is None:
        return max(1,min(8,cpus-2))
    if type(requested) is not int or not 1<=requested<=16:
        raise ValueError("Regional workers must be 1–16.")
    return min(requested,cpus)

def bounded_parallel(fn,items,workers,checkpoint=lambda:None):
    """Ordered results with at most 2*workers submissions in flight.
    Only the caller thread invokes checkpoint and owns database handles.
    Running computations finish at most one bounded batch on interruption.
    """
    if workers==1:
        for item in items:
            checkpoint()
            yield fn(item)
        return
    iterator=iter(items)
    with ThreadPoolExecutor(max_workers=workers,thread_name_prefix="voxel-region") as pool:
        while True:
            checkpoint()
            batch=list(islice(iterator,2*workers))
            if not batch:return
            futures=[pool.submit(fn,item) for item in batch]
            try:
                for future in futures:
                    checkpoint()
                    yield future.result()
            finally:
                for future in futures:future.cancel()

def select_workers(timings):
    """Require a meaningful observed gain over serial before adding threads."""
    if 1 not in timings or any(v<=0 for v in timings.values()):
        raise ValueError("Invalid worker calibration timings.")
    best=min(timings,key=lambda k:(timings[k],k))
    return best if timings[best]<timings[1]*.90 else 1

def calibrate_workers(compose,items,cap,checkpoint=lambda:None,clock=time.perf_counter):
    # A fixed, bounded representative sample from the current region.
    # Warm one sample, then compare two passes at each candidate count.
    sample=list(items)
    if len(sample)>64:raise ValueError("Worker calibration sample exceeds limit.")
    if len(sample)<16 or cap<2:return 1,{}
    candidates=sorted({1,*[n for n in (2,4,8) if n<=cap],cap})
    checkpoint();compose(sample[0])
    measurements={n:[] for n in candidates}
    for order in (candidates,list(reversed(candidates))):
        for n in order:
            start=clock()
            with closing(bounded_parallel(compose,sample,n,checkpoint)) as stream:
                for _ in stream:pass
            measurements[n].append(max(1e-9,clock()-start))
    timings={n:sum(values)/len(values) for n,values in measurements.items()}
    return select_workers(timings),{"sample_chunks":len(sample),"mean_seconds":timings,"passes":2}

def canonical(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def read_plan(path):
    value=json.loads(Path(path).read_text())
    expected=partition(value["bounds_bng"],value["core_side_m"],value["halo_m"])
    if value!=expected:raise ValueError("Partition plan identity differs.")
    return expected

def region_meta(region,folder,names):
    path=Path(folder)/region["id"]
    m=json.loads((path/"park.json").read_text())
    w,s,e,n=region["context_bounds_bng"]
    if (m.get("bounds_bng")!=[w,s,e,n] or m.get("shape")!=[n-s,e-w] or
        m.get("grid_transform")!=[1,0,w,0,-1,n] or m.get("crs")!="EPSG:27700" or
        m.get("native_palette")!=names):
        raise ValueError("Region registration or palette differs: "+region["id"])
    if type(m.get("vertical_offset_m")) is not int or type(m.get("ground_base_y")) is not int:
        raise ValueError("Missing integer vertical registration.")
    payload=sha(path/"park.npz")
    if payload!=m.get("payload_sha256"):raise ValueError("Packed region checksum differs.")
    return path,m,{"metadata_sha256":sha(path/"park.json"),"payload_sha256":payload}

def coordinates(plan,region):
    """Global chunk indices, local context indices, core ownership."""
    w,s,e,n=region["context_bounds_bng"]
    cw,cs,ce,cn=region["core_bounds_bng"]
    world_w,_,_,world_n=plan["bounds_bng"]
    for z in range((n-s)//16):
        for x in range((e-w)//16):
            x0=w+x*16;y1=n-z*16
            yield ((x0-world_w)//16,(world_n-y1)//16,x,z,
                   cw<=x0<ce and cs<y1<=cn)

def check_overlap(db,x,z,digest,owned):
    row=db.execute("SELECT digest,owner FROM chunks WHERE x=? AND z=?",(x,z)).fetchone()
    if row and row[0]!=digest:raise ValueError(f"Region overlap differs at global chunk ({x},{z}); no world published.")
    if row and owned and row[1]:raise ValueError("Duplicate core ownership.")
    if row:
        if owned:db.execute("UPDATE chunks SET owner=1 WHERE x=? AND z=?",(x,z))
    else:db.execute("INSERT INTO chunks VALUES (?,?,?,?)",(x,z,digest,int(owned)))

def validate_volume(v,start,names):
    import numpy as np
    if (type(start) not in (int,np.int32,np.int64) or start%16 or start<-64 or
        v.ndim!=3 or v.shape[0]!=16 or v.shape[2]!=16 or not v.shape[1] or
        v.shape[1]%16 or start+v.shape[1]>320 or v.dtype.kind not in "ui" or
        int(v.min())<0 or int(v.max())>=len(names)):
        raise ValueError("Invalid composed chunk volume.")

def records_for(x,z,v,start,states):
    import numpy as np
    from .phase55_native import encode_section,BIOMES
    prefix=struct.pack("<ii",x,z)
    records={prefix+b"\x2c":b"\x2a",prefix+b"\x36":struct.pack("<i",2)}
    for i in range(0,v.shape[1],16):
        section=v[:,i:i+16,:]
        if section.any():
            sy=(start+i)//16
            records[prefix+b"\x2f"+struct.pack("b",sy)]=struct.pack("<BBb",9,1,sy)+encode_section(section,states)
    top=np.max(np.where(v!=0,np.arange(v.shape[1])[None,:,None]+start,-65),axis=1)
    records[prefix+b"\x2b"]=(top.T+65).astype("<i2").tobytes()+BIOMES
    return records

def verify_chunk(db,x,z,v,start,decode):
    import numpy as np
    from .phase55_native import get_optional,BIOMES
    prefix=struct.pack("<ii",x,z);checked=0
    if db.get(prefix+b"\x2c")!=b"\x2a" or db.get(prefix+b"\x36")!=struct.pack("<i",2):
        raise ValueError("Native chunk metadata differs.")
    # Check all 24 possible native sections, including air outside composed range.
    keys=3
    for sy in range(-4,20):
        raw=get_optional(db,prefix+b"\x2f"+struct.pack("b",sy))
        i=sy*16-start
        # For an absent native section, air is implicit. Avoid allocating
        # and comparing two 4096-cell zero arrays for every empty Y section.
        expected=v[:,i:i+16,:] if 0<=i<v.shape[1] else None
        if raw is None:
            if expected is not None and expected.any():raise ValueError("Regional native voxel readback differs.")
        else:
            keys+=1
            actual=decode(raw,sy)
            if actual.shape!=(16,16,16):raise ValueError("Invalid decoded section shape.")
            if (actual.any() if expected is None else not np.array_equal(actual,expected)):
                raise ValueError("Regional native voxel readback differs.")
        checked+=4096
    top=np.max(np.where(v!=0,np.arange(v.shape[1])[None,:,None]+start,-65),axis=1)
    if db.get(prefix+b"\x2b")!=(top.T+65).astype("<i2").tobytes()+BIOMES:
        raise ValueError("Regional native heightmap differs.")
    return checked,keys

def write_level(folder,name,spawn):
    import nbtlib as nbt
    from .bedrock_export import level_bytes
    raw=level_bytes(name,spawn);tag=nbt.File.parse(io.BytesIO(raw[8:]),byteorder="little")
    tag.pop("NetworkVersion",None);tag["Generator"]=nbt.Int(5);tag["Difficulty"]=nbt.Int(0)
    layers=json.loads(str(tag["FlatWorldLayers"]));layers["preset_id"]=None;tag["FlatWorldLayers"]=nbt.String(json.dumps(layers))
    for key in ("lastOpenedWithVersion","MinimumCompatibleClientVersion"):
        tag[key]=nbt.List[nbt.Int]([1,21,120,0,0])
    tag["InventoryVersion"]=nbt.String("1.21.120");stream=io.BytesIO();tag.write(stream,byteorder="little");payload=stream.getvalue()
    (folder/"level.dat").write_bytes(struct.pack("<II",10,len(payload))+payload)
    (folder/"levelname.txt").write_text(name,encoding="utf-8")

def disk_check(path,required=256*1024**2):
    if shutil.disk_usage(path).free<required:raise ValueError("Insufficient staging space; checkpoint retained.")

DEFAULT_WRITE_CHUNKS=16
MAX_WRITE_BYTES=8*1024**2

def write_chunk_limit(value):
    if type(value) is not int or not 1<=value<=64:
        raise ValueError("Write batch must contain 1–64 chunks.")
    return value

class ChunkBatch:
    """Bounded synchronous native writes; verify every committed chunk.
    The caller's regional SQLite transaction commits only after flush succeeds.
    A failed/interrupted batch leaves deterministic native keys to replay.
    """
    def __init__(self,db,decode,checkpoint,stats,*,limit=DEFAULT_WRITE_CHUNKS,max_bytes=MAX_WRITE_BYTES,verify=None,on_verified=None):
        self.db=db;self.decode=decode;self.checkpoint=checkpoint;self.stats=stats
        self.limit=write_chunk_limit(limit);self.max_bytes=max_bytes
        if type(max_bytes) is not int or not 1<=max_bytes<=MAX_WRITE_BYTES:raise ValueError("Invalid write byte budget.")
        self.verify=verify or verify_chunk;self.on_verified=on_verified
        self.pending=[];self.records={};self.bytes=0
    def add(self,x,z,v,start,records):
        # Bound both retained volume arrays and encoded key/value payloads.
        cost=v.nbytes+sum(len(k)+len(value)+64 for k,value in records.items())
        if cost>self.max_bytes:raise ValueError("Single chunk exceeds write batch memory budget.")
        if self.pending and (len(self.pending)>=self.limit or self.bytes+cost>self.max_bytes):self.flush()
        if self.records.keys()&records.keys():raise ValueError("Duplicate native key in write batch.")
        self.records.update(records);self.pending.append((x,z,v,start));self.bytes+=cost
        if len(self.pending)>=self.limit:self.flush()
    def flush(self):
        if not self.pending:return
        self.checkpoint()
        start=time.perf_counter()
        self.db.batch(self.records) # native adapter retains synchronous durability
        self.stats["native_write_s"]+=time.perf_counter()-start
        self.stats["write_batches"]+=1
        self.stats["written_chunks"]+=len(self.pending)
        self.stats["max_batch_chunks"]=max(self.stats["max_batch_chunks"],len(self.pending))
        self.stats["max_batch_payload_bytes"]=max(self.stats["max_batch_payload_bytes"],self.bytes)
        start=time.perf_counter()
        for x,z,v,y in self.pending:
            self.checkpoint();self.verify(self.db,x,z,v,y,self.decode)
            if self.on_verified is not None:self.on_verified(x,z,v,y)
        self.stats["immediate_readback_s"]+=time.perf_counter()-start
        self.pending.clear();self.records.clear();self.bytes=0

def assemble(plan_path,packs,work,output,*,name="Regional world",workers=None,write_chunks=DEFAULT_WRITE_CHUNKS,checkpoint=lambda:None,progress=lambda event:None,on_verified_chunk=None):
    import numpy as np
    from tools.generate_surveyed_park import NAMES,native_block_spec
    from .regional_patterns import composer
    from voxel_mapper.incremental_chunks import digest,codec_identity
    from .bedrock_storage import Database,require_storage
    from .phase55_native import palette,read_section,compare_records,extract,BLOCK_VERSION,BIOMES
    require_storage()
    started=time.perf_counter();automatic=workers is None;cap=regional_workers(workers)
    workers=1 if automatic else cap;calibration={};calibrated=not automatic
    timing={};write_chunks=write_chunk_limit(write_chunks)
    write_stats={k:0 for k in ('native_write_s','immediate_readback_s','write_batches','written_chunks','max_batch_chunks','max_batch_payload_bytes')}
    if not isinstance(name,str) or not 1<=len(name)<=100:raise ValueError("Invalid world name.")
    plan=read_plan(plan_path);packs,work,output=map(lambda p:Path(p).resolve(),(packs,work,output))
    if output.suffix.lower()!=".mcworld" or output.exists() or output.with_suffix(".json").exists():
        raise ValueError("Choose a fresh .mcworld destination.")
    if work==packs or work in packs.parents or packs in work.parents or work in output.parents:
        raise ValueError("Keep packs, staging and final archive separate.")
    work.mkdir(parents=True,exist_ok=True);output.parent.mkdir(parents=True,exist_ok=True)
    disk_check(work)
    # Bind the entire prepared input set, palette and global Y policy to the journal.
    inputs=[];offsets=set();bases=[];policies=set()
    stage_started=time.perf_counter()
    def inspect(r):
        _,m,receipt=region_meta(r,packs,NAMES)
        composer(m) # validate regional origin and policy before staging
        return r["id"],m["vertical_offset_m"],m["ground_base_y"],m.get("regional_pattern_policy","legacy-local"),receipt
    # Only metadata and checksum scans are parallel across regions.
    # Never load two complete region packs concurrently.
    with closing(bounded_parallel(inspect,plan["regions"],min(cap,2),checkpoint)) as results:
        for rid,offset,depth,policy,receipt in results:
            inputs.append({"id":rid,**receipt});offsets.add(offset);bases.append(depth);policies.add(policy)
    if len(policies)!=1:raise ValueError("Mixed regional pattern policies; rebuild old region packs.")
    timing["input_preflight_s"]=time.perf_counter()-stage_started
    if len(offsets)!=1 or next(iter(offsets))!=-32:raise ValueError("Regions must share Phase 55's -32 m vertical offset.")
    base=min(bases)
    if not -64<=base<320:raise ValueError("Global backing depth outside Minecraft vertical range.")
    identity=canonical({"plan":plan["plan_sha256"],"inputs":inputs,"global_base":base,"name":name,
                        "codec":codec_identity(NAMES,native_block_spec,BLOCK_VERSION,BIOMES)})
    states=palette()
    @lru_cache(maxsize=128)
    def decode(raw,sy):return read_section(raw,sy,states)
    folder=work/"native";journal=work/"checkpoint.sqlite3"
    lock=work/"assembly.lock"
    # Exclusive lock; crash leaves a lock intentionally requiring manual review.
    try:fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    except FileExistsError:raise ValueError("Assembly staging is locked; verify no active process before removing a stale lock.") from None
    os.close(fd)
    try:
        with closing(sqlite3.connect(journal)) as j:
            j.execute("PRAGMA synchronous=FULL")
            j.executescript("CREATE TABLE IF NOT EXISTS meta(id TEXT PRIMARY KEY,value TEXT); CREATE TABLE IF NOT EXISTS done(id TEXT PRIMARY KEY); CREATE TABLE IF NOT EXISTS chunks(x INTEGER,z INTEGER,digest TEXT,owner INTEGER,PRIMARY KEY(x,z));")
            row=j.execute("SELECT value FROM meta WHERE id='identity'").fetchone()
            if row and row[0]!=identity:raise ValueError("Checkpoint inputs or world settings changed.")
            if not row:
                if folder.exists():raise ValueError("Unbound native staging directory.")
                j.execute("INSERT INTO meta VALUES ('identity',?)",(identity,));j.commit()
            folder.mkdir(exist_ok=True)
            if not (folder/"db").exists() and j.execute("SELECT COUNT(*) FROM done").fetchone()[0]:
                raise ValueError("Checkpoint native database missing.")
            stage_started=time.perf_counter()
            with Database(folder/"db",create=not (folder/"db").exists()) as db:
                for index,r in enumerate(plan["regions"]):
                    checkpoint();disk_check(work)
                    completed=j.execute("SELECT 1 FROM done WHERE id=?",(r["id"],)).fetchone()
                    if completed and on_verified_chunk is None:
                        progress({"stage":"resumed","region":r["id"],"index":index+1,"total":plan["region_count"]});continue
                    path,m,receipt=region_meta(r,packs,NAMES)
                    if receipt!={k:v for k,v in inputs[index].items() if k!="id"}:raise ValueError("Region changed during assembly.")
                    with np.load(path/"park.npz",allow_pickle=False) as data:arrays=dict(data)
                    chunk_volume=composer(m)
                    if completed:
                        # Recover display/counts from already committed native chunks,
                        # never rewrite them or trust an interrupted preview stream.
                        for gx,gz,cx,cz,owned in coordinates(plan,r):
                            if not owned:continue
                            checkpoint()
                            v,start=chunk_volume(arrays,cx,cz,base);validate_volume(v,start,NAMES)
                            if j.execute("SELECT digest FROM chunks WHERE x=? AND z=? AND owner=1",(gx,gz)).fetchone()!=(digest(v,start),):
                                raise ValueError("Recovered core chunk hash differs.")
                            verify_chunk(db,gx,gz,v,start,decode)
                            on_verified_chunk(gx,gz,v,start)
                        del arrays
                        progress({"stage":"resumed","region":r["id"],"index":index+1,"total":plan["region_count"]});continue
                    # A region is journaled only after every core write has verified.
                    # If interrupted, the same input replays deterministic keys.
                    def compose(item):
                        gx,gz,cx,cz,owned=item
                        v,start=chunk_volume(arrays,cx,cz,base);validate_volume(v,start,NAMES)
                        return gx,gz,owned,v,start,digest(v,start),records_for(gx,gz,v,start,states) if owned else None
                    if not calibrated:
                        # Spread the sample over the first unfinished context, including core and halo.
                        context=list(coordinates(plan,r));size=min(64,len(context))
                        sample=[context[i*len(context)//size] for i in range(size)]
                        started_calibration=time.perf_counter()
                        workers,calibration=calibrate_workers(compose,sample,cap,checkpoint)
                        calibration['elapsed_s']=time.perf_counter()-started_calibration
                        calibration['region']=r['id'];calibrated=True
                    batch=ChunkBatch(db,decode,checkpoint,write_stats,limit=write_chunks,on_verified=on_verified_chunk)
                    with j,closing(bounded_parallel(compose,coordinates(plan,r),workers,checkpoint)) as results:
                        for gx,gz,owned,v,start,content_hash,records in results:
                            checkpoint()
                            check_overlap(j,gx,gz,content_hash,owned)
                            if owned:batch.add(gx,gz,v,start,records)
                        batch.flush()
                        j.execute("INSERT INTO done VALUES (?)",(r["id"],))
                    del arrays
                    progress({"stage":"region_verified","region":r["id"],"index":index+1,"total":plan["region_count"]})
                if j.execute("SELECT COUNT(*) FROM chunks WHERE owner=1").fetchone()[0]!=plan["chunks"] or j.execute("SELECT COUNT(*) FROM chunks WHERE owner=0").fetchone()[0]:
                    raise ValueError("Global chunk ownership incomplete.")
                timing["compose_encode_write_verify_s"]=time.perf_counter()-stage_started
                # Find a safe spawn on an actual composed surface, rather than
                # blindly using an independent region's local spawn.
                spawn=None
                for r in plan["regions"]:
                    path,m,_=region_meta(r,packs,NAMES)
                    sx,sy,sz=m["spawn_xyz"];w,s,e,n=r["context_bounds_bng"];cw,cs,ce,cn=r["core_bounds_bng"]
                    if not (cw<=w+sx<ce and cs<n-sz<=cn and -64<sy<319):continue
                    with np.load(path/"park.npz",allow_pickle=False) as data:arrays=dict(data)
                    v,start=composer(m)(arrays,sx//16,sz//16,base);del arrays
                    i=sy-start;col=v[sx%16,:,sz%16]
                    below=col[:max(0,i)]
                    if len(below) and below.any() and not col[max(0,i-1):i+2].any():
                        top=int(np.flatnonzero(below)[-1])
                        if NAMES[int(below[top]) ]!="water" and i-top<=4:
                            spawn=[w-plan["bounds_bng"][0]+sx,sy,plan["bounds_bng"][3]-n+sz];break
                if spawn is None:raise ValueError("No verified regional spawn; native staging retained.")
            write_level(folder,name,spawn)
            # Full final archive roundtrip + independent re-composition.
            size=sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())
            disk_check(work,size+256*1024**2);disk_check(output.parent,size+256*1024**2)
            if os.stat(work).st_dev==os.stat(output.parent).st_dev:disk_check(work,2*size+256*1024**2)
            stage_started=time.perf_counter()
            staged=output.with_suffix(".mcworld.partial")
            if staged.exists():raise ValueError("Remove stale partial archive after inspecting staging.")
            try:
                with zipfile.ZipFile(staged,"x",zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as archive:
                    for path in sorted(folder.rglob("*")):
                        checkpoint()
                        if path.is_file():archive.write(path,path.relative_to(folder).as_posix())
                with tempfile.TemporaryDirectory(dir=work) as tmp:
                    extract(staged,tmp)
                    for filename in ("level.dat","levelname.txt"):
                        if (folder/filename).read_bytes()!=(Path(tmp)/filename).read_bytes():raise ValueError("Archive metadata differs.")
                    with Database(folder/"db") as original,Database(Path(tmp)/"db") as reopened:
                        record_count=compare_records(original.items(),reopened.items(),checkpoint)
                        checked=blocks=keys=0
                        for index,r in enumerate(plan["regions"]):
                            path,m,receipt=region_meta(r,packs,NAMES)
                            if receipt!={k:v for k,v in inputs[index].items() if k!="id"}:raise ValueError("Region changed before final readback.")
                            with np.load(path/"park.npz",allow_pickle=False) as data:arrays=dict(data)
                            chunk_volume=composer(m)
                            def recompose(item):
                                gx,gz,cx,cz,_=item
                                v,start=chunk_volume(arrays,cx,cz,base);validate_volume(v,start,NAMES)
                                return gx,gz,v,start,digest(v,start),int(np.count_nonzero(v))
                            core=(item for item in coordinates(plan,r) if item[-1])
                            with closing(bounded_parallel(recompose,core,workers,checkpoint)) as results:
                                for gx,gz,v,start,content_hash,count in results:
                                    checkpoint()
                                    if j.execute("SELECT digest FROM chunks WHERE x=? AND z=?",(gx,gz)).fetchone()!=(content_hash,):raise ValueError("Checkpoint chunk hash differs.")
                                    n,k=verify_chunk(reopened,gx,gz,v,start,decode);checked+=n;keys+=k;blocks+=count
                            del arrays
                        if keys!=record_count:raise ValueError("Unexpected native database records.")
                timing["archive_and_final_readback_s"]=time.perf_counter()-stage_started
                report={"schema":1,"experimental_offline_assembly":True,"plan_sha256":plan["plan_sha256"],"identity":identity,
                        "chunks":plan["chunks"],"regions":plan["region_count"],"blocks":blocks,"global_base_y":base,
                        "vertical_offset_m":-32,"regional_pattern_policy":next(iter(policies)),"spawn_xyz":spawn,"full_volume_voxels_checked":checked,
                        "archive_roundtrip_passed":True,"overlap_hash_agreement":True,"output_sha256":sha(staged),
                        "minecraft_client_tested":False,"physical_accuracy_verified":False,
                        "performance":{"chunk_workers":workers,"worker_mode":"calibrated" if automatic else "manual","worker_cap":cap,"calibration":calibration,"metadata_workers":min(cap,2),"maximum_inflight_chunk_results":2*workers,"active_region_packs":1,"single_database_writer":True,"write_batch_limit_chunks":write_chunks,"write_batch_limit_payload_bytes":MAX_WRITE_BYTES,"write_statistics":write_stats,"timings":timing,"elapsed_s":time.perf_counter()-started}}
                staged.replace(output)
                output.with_suffix(".json").write_text(json.dumps(report,indent=2),encoding="utf-8")
                return report
            finally:staged.unlink(missing_ok=True)
    finally:lock.unlink(missing_ok=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan",type=Path);p.add_argument("packs",type=Path);p.add_argument("work",type=Path);p.add_argument("output",type=Path);p.add_argument("--name",default="Regional world")
    p.add_argument("--workers",type=int,default=None,help="Chunk worker threads (1–16); default auto")
    p.add_argument("--write-chunks",type=int,default=DEFAULT_WRITE_CHUNKS,help="Maximum chunks per synchronous write (1–64)")
    a=p.parse_args();print(json.dumps(assemble(a.plan,a.packs,a.work,a.output,name=a.name,workers=a.workers,write_chunks=a.write_chunks,progress=lambda e:print(json.dumps(e),flush=True)),indent=2))
if __name__=="__main__":main()

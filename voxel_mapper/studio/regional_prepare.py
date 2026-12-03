"""L3 offline source-to-region reconstruction using the preserved Phase 55 backend.

Prepared source bundles must be authorised private local data with matching
context bounds. This adapter deliberately has no live acquisition option.
Each process runs the upstream acquisition-reuse, reconstruction and audit
stages, stopping before independent world export. No upstream edits.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import multiprocessing as mp
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from unittest.mock import patch
from .large_world import partition
from .regional_world import read_plan,region_meta,canonical,assemble
from voxel_mapper.public_evidence import sha

SCHEMA="regional-preparation-v1"
RESERVE_BYTES=2*1024**3
WORKER_BYTES=3*1024**3
MAX_WORKERS=2

def available_memory():
    """Return available physical bytes, or None on unknown platforms."""
    if os.name=="nt":
        import ctypes as c
        class Memory(c.Structure):
            _fields_=[("length",c.c_uint32),("load",c.c_uint32)]+[(name,c.c_uint64) for name in ("total_phys","avail_phys","total_page","avail_page","total_virtual","avail_virtual","avail_extended")]
        m=Memory();m.length=c.sizeof(m)
        if c.windll.kernel32.GlobalMemoryStatusEx(c.byref(m)):return int(m.avail_phys)
    else:
        try:
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemAvailable:"):return int(line.split()[1])*1024
        except (OSError,ValueError):pass
    return None

def worker_limit(requested=None,*,memory=None,cpus=None):
    if requested is not None and (type(requested) is not int or not 1<=requested<=MAX_WORKERS):
        raise ValueError("Regional reconstruction workers must be 1 or 2.")
    cpus=max(1,cpus if cpus is not None else (os.cpu_count() or 1))
    if memory is None:memory=available_memory()
    if memory is None:
        if requested==2:raise ValueError("Available memory unknown; use one reconstruction process.")
        return 1
    safe=min(MAX_WORKERS,max(0,(memory-RESERVE_BYTES)//WORKER_BYTES),max(1,cpus//2))
    if safe<1:raise ValueError("Not enough available physical memory for regional reconstruction (estimated 5 GiB including reserve).")
    return min(requested or safe,safe)

def source_inventory(folder):
    folder=Path(folder)
    if folder.is_symlink() or not folder.is_dir():raise ValueError("Missing private region source bundle.")
    files={}
    for p in sorted(folder.rglob("*")):
        if p.is_symlink():raise ValueError("Source bundle symlinks are forbidden.")
        if p.is_file():
            if len(files)>=20000:raise ValueError("Source bundle file-count budget exceeded.")
            files[p.relative_to(folder).as_posix()]={"sha256":sha(p),"bytes":p.stat().st_size}
        elif not p.is_dir():raise ValueError("Unsupported source bundle entry.")
    required={"ea-dtm.tif","ea-dsm.tif","os/acquisition-report.json",
              "os/Topography_TopographicArea.geojson","os/Topography_TopographicLine.geojson","os/Topography_TopographicPoint.geojson"}
    if not required.issubset(files):raise ValueError("Region source bundle lacks required EA or MasterMap inputs.")
    return files

def policy_identity():
    from .phase55 import SOURCE_COMMIT,FLAGS
    return {"schema":SCHEMA,"backend_commit":SOURCE_COMMIT,"flags":FLAGS,
            "mode":"offline_reuse_only","profile_policy":"phase55-context-profile-v1","regional_pattern_policy":"bng-pattern-v1"}

class Prepared(Exception):
    pass

@contextmanager
def offline_guard():
    # Deny known network and child-process routes in the reused Python backend.
    # This is not an OS security sandbox. Do not use untrusted source bundles.
    import requests
    import urllib.request
    import socket
    def denied(*a,**k):raise ValueError("Offline region preparation attempted external I/O.")
    with patch.object(requests.adapters.HTTPAdapter,"send",denied),patch.object(urllib.request,"urlopen",denied),patch.object(socket.socket,"connect",denied),patch.object(socket.socket,"connect_ex",denied),patch.object(subprocess,"Popen",denied):
        yield

def run_phase55(region,source,output,*,live=False,cache=None,checkpoint=lambda:None):
    from tools import build_os_park as engine
    from .phase55 import context_profile,FLAGS
    bounds=region["context_bounds_bng"]
    profile=context_profile(bounds,engine.PARKS)
    name=engine.PARKS[profile]["park"] if profile in engine.PARKS else "Regional world"
    config={"park":name,"bounds_bng":bounds}
    captured={}
    def audit(packed,source):
        result=original_audit(packed,source);captured["paving_audit"]=result
        return result
    def stop(path):
        # Upstream run has completed prepare(), path_audit(), and inspection gates.
        captured["passed_upstream_inspection"]=True
        raise Prepared()
    original_audit=engine.path_audit
    from contextlib import nullcontext
    from .python_worker import frozen_scripts
    from .regional_variant import prepare as regional_prepare
    kwargs={}
    if live:
        if cache is None:raise ValueError('Private live cache root required.')
        cache=Path(cache);cache.mkdir(parents=True,exist_ok=True)
        kwargs={'public_elevation_cache':cache/'ea'/canonical(bounds),'public_lidar_cache':cache/'lidar','progress':lambda stage:checkpoint()}
    with (nullcontext() if live else offline_guard()),frozen_scripts(),patch.dict(engine.PARKS,{profile:config}),patch.object(engine,"prepare",regional_prepare),patch.object(engine,"path_audit",audit),patch.object(engine,"make_reference",stop):
        try:
            engine.run(profile,source,output,fetch_os=live,reuse_sources=not live,**kwargs,**FLAGS)
        except Prepared:pass
        else:raise ValueError("Preparation hook was not reached.")
    if not captured.get("passed_upstream_inspection") or not (output/"packed"/"park.npz").is_file():
        raise ValueError("Regional reconstruction or audit incomplete.")
    return captured

def prepare_one(region,sources,packs):
    """Spawn-safe task. Cache exact packed outputs, not unverified partial files."""
    from tools.generate_surveyed_park import NAMES
    start=time.perf_counter()
    sources,packs=Path(sources),Path(packs)
    rid=region["id"];original=sources/rid;target=packs/rid
    inventory=source_inventory(original)
    identity=canonical({"policy":policy_identity(),"region":region,"files":inventory})
    if target.exists():
        receipt=json.loads((target/"preparation-receipt.json").read_text())
        _,_,packed=region_meta(region,packs,NAMES)
        if receipt.get("identity")!=identity or receipt.get("packed")!=packed or receipt.get("audit",{}).get("passed_upstream_inspection") is not True:
            raise ValueError("Existing prepared region differs; use a fresh staging directory: "+rid)
        return {"region":rid,"status":"cache_hit","identity":identity,"elapsed_s":time.perf_counter()-start}
    # Copy into private, isolated per-task staging. Never modify original evidence.
    with tempfile.TemporaryDirectory(prefix=rid+"-",dir=packs) as tmp:
        stage=Path(tmp);source=stage/"source";shutil.copytree(original,source)
        if source_inventory(source)!=inventory or source_inventory(original)!=inventory:
            raise ValueError("Source bundle changed during staging.")
        if (source/"config.json").exists():
            config=json.loads((source/"config.json").read_text())
            if config.get("bounds_bng")!=region["context_bounds_bng"]:
                raise ValueError("Source configuration extent differs.")
            # The adapter selects the same deterministic profile policy for all
            # workers. Original source config is retained in the receipt.
            (source/"config.json").unlink()
        out=stage/"build";audit=run_phase55(region,source,out)
        packed=out/"packed"
        # region_meta expects a parent containing the region's exact ID.
        checked=stage/rid;packed.rename(checked)
        _,_,fingerprint=region_meta(region,stage,NAMES)
        receipt={"schema":SCHEMA,"identity":identity,"policy":policy_identity(),"region":region,
                 "source_files":inventory,"packed":fingerprint,"audit":audit,
                 "licence":"Authorised private use only; no provider entitlement verified."}
        (checked/"preparation-receipt.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
        if target.exists():raise ValueError("Another task published this region.")
        checked.rename(target)
    return {"region":rid,"status":"prepared","identity":identity,"elapsed_s":time.perf_counter()-start}

def prepare_all(plan_path,sources,packs,*,workers=None,progress=lambda event:None):
    plan=read_plan(plan_path);sources,packs=map(lambda p:Path(p).resolve(),(sources,packs))
    if sources==packs or sources in packs.parents or packs in sources.parents:raise ValueError("Separate source and prepared-pack directories required.")
    if not sources.is_dir():raise ValueError("Private regional sources directory unavailable.")
    packs.mkdir(parents=True,exist_ok=True)
    chosen=worker_limit(workers)
    lock=packs/"preparation.lock"
    try:fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    except FileExistsError:raise ValueError("Preparation directory locked; inspect stale lock before reuse.") from None
    os.close(fd)
    try:
        results=[]
        # Spawn isolates upstream process-wide patching and native GIS state.
        # At most one task per worker is submitted; no all-world raster queue.
        with ProcessPoolExecutor(max_workers=chosen,mp_context=mp.get_context("spawn")) as pool:
            for start in range(0,plan["region_count"],chosen):
                batch=plan["regions"][start:start+chosen]
                futures=[pool.submit(prepare_one,r,sources,packs) for r in batch]
                try:
                    for future in futures:
                        result=future.result();results.append(result)
                        progress({**result,"completed":len(results),"total":plan["region_count"],"workers":chosen})
                finally:
                    for future in futures:future.cancel()
        return {"plan_sha256":plan["plan_sha256"],"workers":chosen,"prepared":len(results),"cache_hits":sum(r["status"]=="cache_hit" for r in results),"regions":results,"network_acquisition":False}
    finally:lock.unlink(missing_ok=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan",type=Path);p.add_argument("sources",type=Path);p.add_argument("packs",type=Path)
    p.add_argument("--workers",type=int);p.add_argument("--authorised-private-use",action="store_true")
    p.add_argument("--world",type=Path);p.add_argument("--staging",type=Path);p.add_argument("--chunk-workers",type=int)
    a=p.parse_args()
    if not a.authorised_private_use:p.error("Confirm authorised private use of the source bundles and derived world.")
    if bool(a.world)!=bool(a.staging):p.error("Provide both --world and --staging to assemble.")
    if a.world and (a.world.exists() or a.world.suffix.lower()!=".mcworld"):p.error("Choose a fresh .mcworld destination.")
    emit=lambda e:print(json.dumps(e),flush=True)
    result=prepare_all(a.plan,a.sources,a.packs,workers=a.workers,progress=emit)
    if a.world:result["assembly"]=assemble(a.plan,a.packs,a.staging,a.world,workers=a.chunk_workers,progress=emit)
    print(json.dumps(result,indent=2))
if __name__=="__main__":
    mp.freeze_support();main()

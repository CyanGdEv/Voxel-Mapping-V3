"""Large synthetic assembly stress test: two exact-output comparison cases.

Reuses the tested fixture and independent per-case subprocess. Keeps no
duplicate worlds after each successful case. No source acquisition.
"""
import argparse
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time
from .regional_benchmark import fixture,planning_scales
from .seam_audit import audit
from .jobs import atomic_json

MIN_FREE_BYTES=2*1024**3

def size_bytes(path):
    return sum(p.stat().st_size for p in Path(path).rglob("*") if p.is_file())

def verify_case(case,plan,baseline=None):
    if (case.get("chunks")!=plan["chunks"] or case.get("regions")!=plan["region_count"] or
        case.get("full_volume_voxels_checked")!=plan["chunks"]*16*384*16 or
        case.get("archive_roundtrip_passed") is not True or
        type(case.get("blocks")) is not int or case["blocks"]<=0 or
        type(case.get("native_records")) is not int or case["native_records"]<=0):
        raise ValueError("Stress case native verification incomplete.")
    digest=case.get("native_record_sha256","")
    if not isinstance(digest,str) or len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest):
        raise ValueError("Invalid native record digest.")
    if baseline is not None and any(case[k]!=baseline[k] for k in ("native_record_sha256","blocks","native_records")):
        raise ValueError("Stress case native output differs.")
    return case

def stress(root,report,*,side=10000,core=1024,halo=64):
    root,report=Path(root).resolve(),Path(report).resolve()
    if root.exists() or report.exists() or root==report or root in report.parents:
        raise ValueError("Use fresh private staging and separate report path.")
    root.parent.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(root.parent).free<MIN_FREE_BYTES:
        raise ValueError("Insufficient initial stress-test disk space.")
    started=time.perf_counter()
    plan_path,packs,plan=fixture(root,side,core,halo)
    report.parent.mkdir(parents=True,exist_ok=True)
    fixture_bytes=size_bytes(packs)
    seam=audit(plan_path,packs,workers=1,temp_root=root)
    if not seam["passed"] or seam["different_voxels"]!=0:raise ValueError("Synthetic seam audit failed.")
    result={"schema":1,"fixture":"Synthetic packed rasters; not real GIS reconstruction.",
            "passed":False,"area_m2":plan["area_m2"],"chunks":plan["chunks"],"regions":plan["region_count"],
            "fixture_bytes":fixture_bytes,"worker_cases":[],
            "seam_audit":{k:seam[k] for k in ("pairs_compared","overlap_chunk_comparisons","different_voxels","passed","elapsed_s")},
            "platform":platform.platform(),"native_records_identical":False,
            "paid_api_requests":0,"minecraft_client_tested":False,
            "planning_only_scales":planning_scales()}
    # Preserve a partial receipt even when the second case fails or times out.
    atomic_json(report,result)
    for workers in (1,0):
        if shutil.disk_usage(root).free<MIN_FREE_BYTES:
            raise ValueError("Insufficient space for next stress-test case.")
        work=root/f"case-{workers}";case_path=root/f"metrics-{workers}.json"
        free_before=shutil.disk_usage(root).free
        subprocess.run([sys.executable,"-m","voxel_mapper.studio.regional_benchmark","case",
                        str(plan_path),str(packs),str(work),str(workers),str(case_path),
                        "--write-chunks","32"],check=True)
        case=json.loads(case_path.read_text(encoding="utf-8"))
        verify_case(case,plan,result["worker_cases"][0] if result["worker_cases"] else None)
        case["native_database_bytes"]=size_bytes(work/"stage/native/db")
        case["retained_case_bytes"]=size_bytes(work)
        case["volume_free_bytes_before_case"]=free_before
        case["volume_free_bytes_after_case"]=shutil.disk_usage(root).free
        # Retained storage is measured after archive verification, not peak
        # temporary disk usage or a requirement for a real geographic world.
        result["worker_cases"].append(case)
        result["elapsed_s"]=time.perf_counter()-started
        atomic_json(report,result)
        shutil.rmtree(work)
    result.update(passed=True,native_records_identical=True,elapsed_s=time.perf_counter()-started)
    atomic_json(report,result)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path);p.add_argument("--report",type=Path,required=True)
    p.add_argument("--side",type=int,default=10000);p.add_argument("--core",type=int,default=1024);p.add_argument("--halo",type=int,default=64)
    a=p.parse_args();print(json.dumps(stress(a.work,a.report,side=a.side,core=a.core,halo=a.halo),indent=2))
if __name__=="__main__":main()

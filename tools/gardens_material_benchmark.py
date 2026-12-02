"""Public-only Gardens ground intensity acquisition benchmark (no premium requests)."""
import argparse,json,time
from pathlib import Path
from voxel_mapper.lidar_material import acquire
BOUNDS=[407170,343130,407750,343405]
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--output",type=Path,required=True);p.add_argument("--cache",type=Path)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    start=time.monotonic();r=acquire(a.output,BOUNDS,a.cache)
    report={"scope":"Alton Towers Gardens public intensity acquisition only","bounds_bng":BOUNDS,"elapsed_s":round(time.monotonic()-start,2),"premium_os_requests":0,"area_cells":(BOUNDS[2]-BOUNDS[0])*(BOUNDS[3]-BOUNDS[1]),"intensity":r,"classification":"not_run_without_registered_RGB_and_reviewed_materials"}
    report["ground_observation_coverage"]=r.get("observed_cells",0)/report["area_cells"]
    (a.output/"benchmark.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2),flush=True)
    if r["status"]!="available":raise SystemExit("Public ground intensity acquisition unavailable")
if __name__=="__main__":main()

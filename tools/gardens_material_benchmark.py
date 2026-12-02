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
    report["roughness_observation_coverage"]=r.get("roughness_cells",0)/report["area_cells"]
    if r["status"]=="available":
        from voxel_mapper.lidar_surface_features import read_features
        import numpy as np
        density,roughness,_=read_features(a.output/"materials",BOUNDS,(BOUNDS[3]-BOUNDS[1],BOUNDS[2]-BOUNDS[0]))
        report["surface_feature_summary"]={k:{"cells":int(np.isfinite(v).sum()),"percentiles_10_50_90":np.nanpercentile(v,[10,50,90]).tolist() if np.isfinite(v).any() else []} for k,v in (("density_returns_per_m2",density),("roughness_m_rms",roughness))}
    (a.output/"benchmark.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2),flush=True)
    if r["status"]!="available":raise SystemExit("Public ground intensity acquisition unavailable")
if __name__=="__main__":main()

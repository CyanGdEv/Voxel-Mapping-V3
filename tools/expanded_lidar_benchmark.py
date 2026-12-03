"""Public Gardens survey expansion benchmark."""
import argparse,json,time
from pathlib import Path
from tools.gardens_material_benchmark import BOUNDS
from voxel_mapper.lidar_survey_expansion import acquire
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    start=time.monotonic();r=acquire(a.output,BOUNDS)
    report={"bounds":BOUNDS,"premium_os_requests":0,"elapsed_s":round(time.monotonic()-start,2),"survey":r,"material_assignments":0}
    (a.output/"summary.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=="__main__":main()

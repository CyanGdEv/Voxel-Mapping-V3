"""Acquire full park dated EA point cloud and produce compact vegetation profiles."""
import argparse,json,tempfile
from pathlib import Path
import numpy as np
import requests
from pyproj.transformer import TransformerGroup
from shapely.geometry import box,mapping
from voxel_mapper.acquisition import ensure_ea_grid
from voxel_mapper.survey import BASE
from voxel_mapper.ride_survey_acquisition import acquire
from voxel_mapper.park_vegetation import scan
from voxel_mapper.public_evidence import sha
from tools.build_public_park import PARKS
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--park",choices=PARKS,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();bounds=PARKS[a.park]["bounds_bng"];a.output.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        if ensure_ea_grid(root)["status"]!="downloaded":raise ValueError("OSTN15 unavailable")
        group=TransformerGroup(27700,4326,always_xy=True,allow_ballpark=False)
        if not group.best_available or not group.transformers or not 0<=group.transformers[0].accuracy<=1:raise ValueError("Accurate datum transform unavailable")
        bbox=group.transformers[0].transform_bounds(*bounds,densify_pts=21)
        response=requests.post(BASE+"/search",json=mapping(box(*bbox)),headers={"Content-Type":"application/geo+json"},timeout=(10,45));response.raise_for_status()
        if len(response.content)>2000000:raise ValueError("Catalogue exceeds budget")
        receipt=acquire(response.json(),bounds,root/"survey")
        arrays,report=scan(root/"survey/ea-point-cloud.las",root/"survey/ea-national-dtm.tif",receipt)
    payload=a.output/"vegetation-profiles.npz";np.savez_compressed(payload,**arrays);report.update(park=a.park,payload_sha256=sha(payload))
    (a.output/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=="__main__":main()

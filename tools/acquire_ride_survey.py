"""Acquire dated ride survey evidence without an unnecessary DSM dependency."""
import argparse,json
from pathlib import Path
import requests
from shapely.geometry import box,mapping
from pyproj.transformer import TransformerGroup
from voxel_mapper.acquisition import ensure_ea_grid
from voxel_mapper.survey import BASE
from voxel_mapper.ride_survey_acquisition import acquire
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bounds",type=int,nargs=4,required=True)
    p.add_argument("--output",type=Path,required=True);p.add_argument("--catalogue",type=Path)
    a=p.parse_args();x0,y0,x1,y1=a.bounds
    if not x0<x1 or not y0<y1 or (x1-x0)*(y1-y0)>100000:p.error("Bounded metre crop required")
    a.output.mkdir(parents=True,exist_ok=True)
    if a.catalogue:catalogue=json.loads(a.catalogue.read_text())
    else:
        if ensure_ea_grid(a.output)["status"]!="downloaded":raise ValueError("OSTN15 unavailable")
        group=TransformerGroup(27700,4326,always_xy=True,allow_ballpark=False)
        if not group.best_available or not group.transformers or not 0<=group.transformers[0].accuracy<=1:raise ValueError("Accurate datum transform unavailable")
        bbox=group.transformers[0].transform_bounds(*a.bounds,densify_pts=21)
        response=requests.post(BASE+"/search",json=mapping(box(*bbox)),headers={"Content-Type":"application/geo+json"},timeout=(10,45))
        response.raise_for_status()
        if len(response.content)>2000000:raise ValueError("Catalogue exceeds budget")
        catalogue=response.json()
    r=acquire(catalogue,a.bounds,a.output);print(json.dumps(r,indent=2))
if __name__=="__main__":main()

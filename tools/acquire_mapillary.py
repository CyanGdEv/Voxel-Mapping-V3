"""Acquire attributed Mapillary metadata and optional thumbnails for facade review."""
import argparse,json,os
from pathlib import Path
import requests
from voxel_mapper.mapillary_acquisition import acquire
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bbox",nargs=4,type=float,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--limit",type=int,default=500)
    p.add_argument("--max-images",type=int,default=0,help="Opt-in thumbnail acquisition")
    a=p.parse_args()
    token=os.environ.get("MAPILLARY_ACCESS_TOKEN")
    if not token:p.error("Set MAPILLARY_ACCESS_TOKEN in the environment")
    with requests.Session() as session:
        report=acquire(session,token,a.bbox,a.output,limit=a.limit,max_images=a.max_images)
    print(json.dumps({k:v for k,v in report.items() if k!="images"},indent=2))
if __name__=="__main__":main()

"""Create review-only segmentation input from existing EA survey acquisition."""
import argparse,json
from pathlib import Path
from voxel_mapper.ride_scene_intake import prepare
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    p.add_argument("--park",required=True);p.add_argument("--bounds",type=int,nargs=4,required=True)
    a=p.parse_args();print(json.dumps(prepare(a.source,a.output,a.park,a.bounds),indent=2))

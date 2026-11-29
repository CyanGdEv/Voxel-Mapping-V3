"""Attach open numerical auxiliary evidence without changing reviewed labels."""
import argparse
import json
from pathlib import Path
from voxel_mapper.public_evidence import pack_auxiliary

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('dataset','catalog','output'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--sidecar',action='store_true',help='Only auxiliary arrays/manifest; original archive remains required')
    a=p.parse_args();print(json.dumps(pack_auxiliary(a.dataset,a.catalog,a.output,sidecar=a.sidecar),indent=2))

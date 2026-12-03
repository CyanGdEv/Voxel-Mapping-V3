"""Replay known public LiDAR crop for vegetation evidence; no world modification."""
import argparse,json
from pathlib import Path
import numpy as np
from voxel_mapper.canopy_evidence import raw_return_cells
from voxel_mapper.public_evidence import sha
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();receipt=json.loads((a.source/"lidar-evidence.json").read_text())
    cells,counts,report=raw_return_cells(a.source,receipt["bounds_bng"])
    a.output.mkdir(parents=True,exist_ok=False);path=a.output/"vegetation-candidates.npz"
    np.savez_compressed(path,xyz=cells,return_counts=counts)
    report["payload_sha256"]=sha(path)
    (a.output/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=="__main__":main()

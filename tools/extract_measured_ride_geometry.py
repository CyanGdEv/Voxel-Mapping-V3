"""Audit reviewed ride returns against original LAS/LAZ; no unsupported geometry."""
import argparse,json
from pathlib import Path
from voxel_mapper.measured_ride_geometry import extract_reviewed
from voxel_mapper.public_evidence import sha
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("cloud","source","review","output"):p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError("Fresh audit output required")
    source=json.loads(a.source.read_text());review=json.loads(a.review.read_text())
    result=extract_reviewed(a.cloud,source,review,review["grid"],protected=review.get("protected",[]))
    result["review_sha256"]=sha(a.review);result["source_metadata_sha256"]=sha(a.source)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,indent=2));print(result["eligible_by_role"],result["rejection_counts"])
if __name__=="__main__":main()

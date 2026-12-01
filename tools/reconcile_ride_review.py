"""Report legacy ride label conflicts and optionally replay original source records."""
import argparse,json
from pathlib import Path
from voxel_mapper.ride_review_reconcile import legacy_summary,reconcile
from voxel_mapper.public_evidence import sha
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--report",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    p.add_argument("--cloud",type=Path);p.add_argument("--sidecar",type=Path);p.add_argument("--sidecar-sha256")
    a=p.parse_args()
    if any((a.cloud,a.sidecar,a.sidecar_sha256)) and not all((a.cloud,a.sidecar,a.sidecar_sha256)):
        p.error("Provide all replay inputs or none")
    if a.output.exists():raise ValueError("Fresh output required")
    original=json.loads(a.report.read_text());r=legacy_summary(original);r["report_sha256"]=sha(a.report)
    if a.cloud:r["original_replay"]=reconcile(a.cloud,a.sidecar,original,expected_sidecar_sha256=a.sidecar_sha256)
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(r,indent=2))
    print(json.dumps({k:v for k,v in r.items() if k!="original_replay"},indent=2))
if __name__=="__main__":main()

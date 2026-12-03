"""Audit reconstruction proposals before any native placement."""
import argparse,json
from pathlib import Path
from voxel_mapper.geometry_evidence_gate import verified_sources,audit_geometry
from voxel_mapper.public_evidence import sha
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError("Fresh audit output required")
    spec=json.loads(a.manifest.read_text())
    sources=verified_sources(spec["sources"],a.manifest.parent)
    report=audit_geometry(spec["proposals"],spec["observations"],sources,protected=spec.get("protected",[]))
    report["manifest_sha256"]=sha(a.manifest)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2));print(report["counts"])
if __name__=="__main__":main()

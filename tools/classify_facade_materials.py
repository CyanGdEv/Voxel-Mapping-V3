"""Classify registered facade imagery outputs into review-only wall material proposals."""
import argparse,json
from pathlib import Path
import numpy as np
from voxel_mapper.facade_materials import train_materials,material_candidates
from voxel_mapper.public_evidence import sha

def build(imagery,training,output):
    if output.exists():raise ValueError("Fresh output required")
    samples=json.loads(training.read_text())
    manifest=json.loads((imagery/"faces.json").read_text())
    report=json.loads((imagery/"report.json").read_text())
    reports={f["face"]:f for f in report["faces"]}
    predict,metrics=train_materials(samples)
    candidates=[];summary=[]
    for face in manifest["faces"]:
        if str(face["feature_id"]) in set(map(str,samples["building_ids"])):
            raise ValueError("Target building overlaps training or evaluation")
        if set(v["capture_group"] for v in reports[face["id"]]["views"])&set(samples["capture_groups"]):
            raise ValueError("Target capture overlaps training or evaluation")
        path=imagery/face["source_file"]
        if sha(path)!=face["source_sha256"]:raise ValueError("Facade payload hash mismatch")
        with np.load(path,allow_pickle=False) as a:
            # Only confident semantic background may receive wall material labels.
            known=a["known"]&(a["group_count"]>=2)&(a["labels"]==0)&(a["confidence"]>=.8)
            labels,scores=predict(a["features"],known)
        rows=material_candidates(face,labels,scores,sha(path))
        candidates.extend(rows)
        summary.append({"face_id":face["id"],"eligible_cells":int(known.sum()),"candidates":len(rows)})
    result={"baseline_payload_sha256":manifest["baseline_payload_sha256"],
        "imagery_manifest_sha256":sha(imagery/"faces.json"),"training_sha256":sha(training),
        "evaluation":metrics,"faces":summary,"candidates":candidates,
        "placement_performed":False,"limitations":["Appearance-only material model; may confuse similar materials.",
        "No real training set included. No roof inference from wall imagery.",
        "Candidates require source review and exact wall ownership validation before native edits."]}
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,indent=2));return result
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("imagery","training","output"):p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args();r=build(a.imagery,a.training,a.output)
    print(json.dumps({"evaluation":r["evaluation"],"candidates":len(r["candidates"])},indent=2))

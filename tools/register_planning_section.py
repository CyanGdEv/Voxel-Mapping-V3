"""Register reviewed cross-sections and audit against measured scene returns."""
import argparse,json
from pathlib import Path
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.planning_sections import register_section,compare_points

def run(inventory,plan,review,output,scene=None):
    if output.exists():raise ValueError("Fresh output required")
    spec=json.loads(review.read_text());data=json.loads(inventory.read_text())
    if spec["inventory_sha256"]!=sha(inventory) or spec["source_sha256"]!=data["source_sha256"] or spec["plan_sha256"]!=sha(plan):
        raise ValueError("Document or reviewed plan identity mismatch")
    if not all(spec.get(k) for k in ("application_reference","drawing_number","revision","drawing_date","control_source_sha256","cut_review_reference")):
        raise ValueError("Revision, control and reviewed cut identity required")
    p=json.loads(plan.read_text())
    page=data["pages"][spec["page"]]
    result=register_section(page,spec,p)
    result.update(source_sha256=data["source_sha256"],inventory_sha256=sha(inventory),plan_sha256=sha(plan),review_sha256=sha(review),
        drawing_number=spec["drawing_number"],revision=spec["revision"],drawing_date=spec["drawing_date"],
        application_reference=spec["application_reference"],as_built_verified=False)
    if scene is not None:
        meta=json.loads((scene/"scene.json").read_text());path=scene/meta["file"]
        if meta["sha256"]!=sha(path) or meta["crs"]!="EPSG:27700" or meta["vertical_datum"]!="ODN" or not meta["source_sha256"]:
            raise ValueError("Measured scene identity or reference mismatch")
        with np.load(path,allow_pickle=False) as a:
            result["measured_comparison"]=compare_points(result,a["xyz_bng_odn"],a["original_source_index"])
        result["measured_comparison"].update(scene_sha256=meta["sha256"],source_sha256=meta["source_sha256"])
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,indent=2))
    return {"registered_lines":len(result["lines"]),"withheld_lines":len(result["withheld"]),
            "measured_candidate_returns":result.get("measured_comparison",{}).get("candidate_returns"),"native_blocks_changed":0}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("inventory","plan","review","output"):p.add_argument("--"+key,type=Path,required=True)
    p.add_argument("--scene",type=Path);a=p.parse_args();print(json.dumps(run(a.inventory,a.plan,a.review,a.output,a.scene),indent=2))

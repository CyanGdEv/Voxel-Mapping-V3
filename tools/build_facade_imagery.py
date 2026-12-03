"""Build review-only facade masks from hash-bound calibrated local photographs."""
import argparse,json
from pathlib import Path
import numpy as np
from PIL import Image
from voxel_mapper.public_evidence import sha
from voxel_mapper.facade_imagery import rectify,fuse,train_predict

def build(manifest,training,output):
    if output.exists():raise ValueError("Fresh output required")
    spec=json.loads(manifest.read_text());samples=json.loads(training.read_text())
    output.mkdir(parents=True)
    faces=[];reports=[]
    for face in spec["faces"]:
        views=[];checks=[]
        for view in face["views"]:
            photo=manifest.parent/view["file"]
            if sha(photo)!=view["sha256"]:raise ValueError("Photo hash mismatch")
            with Image.open(photo) as im:
                if im.width*im.height>24_000_000:raise ValueError("Photo too large")
                rgb=np.array(im.convert("RGB"))
            valid=None
            if view.get("visibility_file"):
                mask=manifest.parent/view["visibility_file"]
                if sha(mask)!=view["visibility_sha256"]:raise ValueError("Visibility hash mismatch")
                with Image.open(mask) as im:valid=(np.asarray(im.convert("L"))==255).astype(np.uint8)
            f,v,metrics=rectify(rgb,view["fit_controls"],view["check_controls"],face["shape"],valid)
            views.append((view["capture_group"],f,v));checks.append({**metrics,"source_sha256":view["sha256"],"capture_group":view["capture_group"]})
        fused,known,count=fuse(views)
        labels,confidence,metrics=train_predict(samples,(fused,known))
        # Do not use images or groups already consumed by the classifier.
        if set(v[0] for v in views)&set(samples["groups"]):
            raise ValueError("Target photo capture group overlaps training/evaluation")
        idx=len(faces);path=output/f"facade-{idx:04d}.npz"
        np.savez_compressed(path,features=fused,known=known,group_count=count,labels=labels,confidence=confidence)
        faces.append({"id":face["id"],"feature_id":face["feature_id"],"origin_xyz":face["origin_xyz"],
                      "tangent_xz":face["tangent_xz"],"registration_rmse_m":max(c["check_rmse_m"] for c in checks),
                      "mask_bottom_up":labels.tolist(),"source_file":path.name,"source_sha256":sha(path)})
        reports.append({"face":face["id"],"views":checks,"fused_visible_cells":int(known.sum()),"evaluation":metrics})
    result={"baseline_payload_sha256":spec["baseline_payload_sha256"],"faces":faces}
    (output/"faces.json").write_text(json.dumps(result,indent=2))
    (output/"report.json").write_text(json.dumps({"input_sha256":sha(manifest),"training_sha256":sha(training),
        "faces":reports,"limitations":["Manual camera registration and capture grouping required.",
        "Appearance classifier is experimental; predictions require human approval.",
        "No wall material labels or automatic Mapillary acquisition in this stage."]},indent=2))
    return reports

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("manifest","training","output"):p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args();print(json.dumps(build(a.manifest,a.training,a.output),indent=2))

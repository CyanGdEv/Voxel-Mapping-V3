"""Train review-only point segmentation from hash-bound measured scene payloads."""
import argparse,json
from pathlib import Path
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.ride_segmentation import ROLES,descriptors,reviewed_labels,train

def load_scene(spec,root,training):
    path=root/spec["file"]
    if sha(path)!=spec["sha256"]:raise ValueError("Scene payload hash mismatch")
    if spec.get("crs")!="EPSG:27700" or spec.get("vertical_datum")!="ODN" or not spec.get("source_sha256") or not spec.get("park"):
        raise ValueError("Source identity and metric frame required")
    with np.load(path,allow_pickle=False) as a:
        xyz=a["xyz_bng_odn"].copy();ids=a["original_source_index"].copy();hag=a["height_above_ground_m"].copy() if "height_above_ground_m" in a else None
    if ids.shape!=(len(xyz),) or ids.dtype.kind not in "iu" or len(np.unique(ids))!=len(ids) or np.any(ids<0):
        raise ValueError("Unique original source ordinals required")
    f,ok,names=descriptors(xyz,hag)
    result={"park":spec["park"],"source_sha256":spec["source_sha256"],"features":f,"supported":ok,
            "xyz":xyz,"ordinals":ids,"feature_names":names}
    if training:
        review_path=root/spec["review_file"]
        if sha(review_path)!=spec["review_sha256"]:raise ValueError("Review hash mismatch")
        review=json.loads(review_path.read_text())
        if review["scene_sha256"]!=spec["sha256"] or review["source_sha256"]!=spec["source_sha256"]:raise ValueError("Review source mismatch")
        result["labels"]=reviewed_labels(ids,xyz,review["returns"])
    return result

def run(manifest,output):
    if output.exists():raise ValueError("Fresh output required")
    spec=json.loads(manifest.read_text());root=manifest.parent
    scenes=[load_scene(s,root,True) for s in spec["training_scenes"]]
    target=load_scene(spec["target"],root,False)
    if target["park"] in {s["park"] for s in scenes} or target["source_sha256"] in {s["source_sha256"] for s in scenes}:
        raise ValueError("Target must be independent from training/evaluation parks and sources")
    # Duplicate source records cannot increase sample weight in separate scenes.
    seen={}
    for s in scenes:
        source=s["source_sha256"];ids=set(map(int,s["ordinals"]))
        if seen.setdefault(source,set())&ids:raise ValueError("Duplicate point ordinals across scenes")
        seen[source].update(ids)
    predict,metrics=train(scenes,spec["held_out_parks"])
    labels,score,margin=predict(target["features"],target["supported"])
    output.mkdir(parents=True)
    payload=output/"predictions.npz"
    np.savez_compressed(payload,xyz_bng_odn=target["xyz"],original_source_index=target["ordinals"],
        predicted_role=labels,confidence=score,confidence_margin=margin,roles=np.array(ROLES))
    with np.load(payload,allow_pickle=False) as a:
        np.testing.assert_array_equal(a["xyz_bng_odn"],target["xyz"])
        np.testing.assert_array_equal(a["original_source_index"],target["ordinals"])
    report={"manifest_sha256":sha(manifest),"predictions_sha256":sha(payload),"source_sha256":target["source_sha256"],
        "evaluation":metrics,"target_points":len(labels),"predicted_by_role":{**{r:int(np.sum(labels==i)) for i,r in enumerate(ROLES)},"unknown":int(np.sum(labels==255))},
        "feature_names":target["feature_names"],"inferred_points":0,"accepted_labels":0,"native_blocks_changed":0,
        "limitations":["Scene point lineage and review semantics must be independently verified upstream.",
            "No provider LAS class used as predictor; no track interpolation or template geometry.",
            "Classifier votes are uncalibrated; predictions are review candidates only."]}
    (output/"report.json").write_text(json.dumps(report,indent=2));return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--manifest",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();print(json.dumps(run(a.manifest,a.output),indent=2))

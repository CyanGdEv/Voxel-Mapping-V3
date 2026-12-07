"""Replay hash-bound calibrated photographs and reviewed multi-view correspondences."""
import argparse,json
from pathlib import Path
from voxel_mapper.public_evidence import sha
from voxel_mapper.multiview_points import triangulate

def run(manifest,output):
    from PIL import Image
    if output.exists():raise ValueError("Fresh output required")
    root=manifest.parent.resolve();spec=json.loads(manifest.read_text());cams=[]
    for s in spec["cameras"]:
        image=(root/s["image_file"]).resolve();check=(root/s["checkpoints_file"]).resolve()
        if not image.is_relative_to(root) or not check.is_relative_to(root) or sha(image)!=s["image_sha256"] or sha(check)!=s["checkpoints_sha256"]:
            raise ValueError("Image or checkpoint identity mismatch")
        if image.stat().st_size>30000000:raise ValueError("Image byte budget exceeded")
        with Image.open(image) as im:
            if list(im.size)!=s["image_size"]:raise ValueError("Calibrated image dimensions differ")
            im.verify()
        c=json.loads(check.read_text())
        if c["image_sha256"]!=s["image_sha256"] or c.get("independent_checkpoints") is not True or not c.get("survey_reference"):
            raise ValueError("Independent checkpoint metadata required")
        cams.append({**s,"checkpoints":c["checkpoints"]})
    tracks=(root/spec["tracks_file"]).resolve()
    if not tracks.is_relative_to(root) or sha(tracks)!=spec["tracks_sha256"]:raise ValueError("Correspondence identity mismatch")
    data=json.loads(tracks.read_text())
    if data["reviewed_correspondences"] is not True or set(data["image_sha256s"])!={s["image_sha256"] for s in cams}:
        raise ValueError("Reviewed image-bound correspondences required")
    result=triangulate(cams,data["tracks"])
    result.update(manifest_sha256=sha(manifest),tracks_sha256=sha(tracks),image_sha256s=sorted(data["image_sha256s"]))
    output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(result,indent=2))
    return {"counts":result["counts"],"withheld_reasons":result["withheld_reasons"],"native_blocks_changed":0}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--manifest",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();print(json.dumps(run(a.manifest,a.output),indent=2))

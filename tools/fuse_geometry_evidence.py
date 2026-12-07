"""Build a review-only evidence ledger and replay original LAS records."""
import argparse,json
from pathlib import Path
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.geometry_fusion import fuse
from voxel_mapper.ride_scene_intake import select_scene

def run(scene,source,output,grid=None,context=None,review=None):
    if output.exists():raise ValueError("Fresh ledger directory required")
    meta=json.loads((scene/"scene.json").read_text());report=json.loads((scene/"report.json").read_text());receipt=json.loads((source/"lidar-evidence.json").read_text())
    path=scene/meta["file"]
    if meta["sha256"]!=sha(path) or report["scene_sha256"]!=meta["sha256"] or report["receipt_sha256"]!=sha(source/"lidar-evidence.json") or not receipt.get("dtm_sha256"):
        raise ValueError("Scene or acquisition receipt identity mismatch")
    replay,_=select_scene(source/"ea-point-cloud.las",source/"ea-national-dtm.tif",receipt,report["bounds_bng"])
    with np.load(path,allow_pickle=False) as a:
        for k,v in replay.items():np.testing.assert_array_equal(a[k],v)
    if meta["source_sha256"]!=receipt["classified_cloud"]["sha256"]:raise ValueError("Source identity mismatch")
    if grid is None:
        # Explicit inspection frame only, never registered production placement.
        x0,y0,x1,y1=report["bounds_bng"]
        grid={"shape":[y1-y0,x1-x0],"transform":[1,0,x0,0,-1,y1],
              "vertical_offset_m":int(np.floor(replay["xyz_bng_odn"][:,2].min()))-8,"frame":"local_inspection_only"}
    contexts=[];reviews=[]
    for path_,kind in ((context,"context"),(review,"review")):
        if path_ is None:continue
        item=json.loads(path_.read_text())
        if item["scene_sha256"]!=meta["sha256"] or item["source_sha256"]!=meta["source_sha256"]:raise ValueError("Review or context identity mismatch")
        if kind=="context":contexts=item["observations"]
        else:reviews=item["returns"]
    start=receipt["survey"]["survey_start"];date=f"{start[:4]}-{start[4:6]}-{start[6:]}"
    identity={"sha256":meta["source_sha256"],"crs":"EPSG:27700","vertical_datum":"ODN","date":date,"lineage":receipt["lineage_family"]}
    ledger=fuse(replay["xyz_bng_odn"],replay["original_source_index"],grid,identity,contexts,reviews)
    ledger.update(scene_sha256=meta["sha256"],receipt_sha256=report["receipt_sha256"],original_las_replayed=True,
                  context_sha256=sha(context) if context else None,review_sha256=sha(review) if review else None)
    output.mkdir(parents=True);(output/"ledger.json").write_text(json.dumps(ledger,indent=2))
    summary={k:v for k,v in ledger.items() if k not in ("records","strict_gate")};summary["strict_gate_counts"]=ledger["strict_gate"]["counts"]
    (output/"summary.json").write_text(json.dumps(summary,indent=2));return summary
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("scene","source","output"):p.add_argument("--"+k,type=Path,required=True)
    for k in ("grid","context","review"):p.add_argument("--"+k,type=Path)
    a=p.parse_args();print(json.dumps(run(a.scene,a.source,a.output,json.loads(a.grid.read_text()) if a.grid else None,a.context,a.review),indent=2))

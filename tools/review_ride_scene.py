"""Create a portable exact-point review table and import explicit reviewed roles."""
import argparse,csv,json
from pathlib import Path
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.ride_segmentation import ROLES

def load(scene):
    spec=json.loads((scene/"scene.json").read_text());path=scene/spec["file"]
    if sha(path)!=spec["sha256"]:raise ValueError("Scene hash mismatch")
    with np.load(path,allow_pickle=False) as a:
        xyz=a["xyz_bng_odn"].copy();ids=a["original_source_index"].copy();cls=a["provider_class"].copy()
    if xyz.shape!=(len(ids),3) or cls.shape!=ids.shape or not np.isfinite(xyz).all() or len(np.unique(ids))!=len(ids):
        raise ValueError("Invalid point payload")
    return spec,xyz,ids,cls

def export_review(scene,output):
    spec,xyz,ids,cls=load(scene)
    output.mkdir(parents=True,exist_ok=False)
    with (output/"points.csv").open("w",newline="") as f:
        writer=csv.writer(f);writer.writerow(["source_index","easting","northing","ODN_height","provider_class","reviewed_role"])
        for i,p,c in zip(ids,xyz,cls):writer.writerow([int(i),*map(float,p),int(c),""])
    # PLY carries row ordinal and original coordinates; no synthetic colour semantics.
    with (output/"observations.ply").open("w") as f:
        f.write("ply\nformat ascii 1.0\ncomment BNG ODN observed coordinates only\nelement vertex "+str(len(ids))+"\nproperty double x\nproperty double y\nproperty double z\nproperty int source_index\nend_header\n")
        for i,p in zip(ids,xyz):f.write(" ".join([*map(str,map(float,p)),str(int(i))])+"\n")
    (output/"review-source.json").write_text(json.dumps({"scene_sha256":spec["sha256"],"source_sha256":spec["source_sha256"],"roles":list(ROLES),"initial_table_sha256":sha(output/"points.csv")},indent=2))

def import_review(scene,table,source,output):
    spec,xyz,ids,cls=load(scene);meta=json.loads(source.read_text())
    if meta["scene_sha256"]!=spec["sha256"] or meta["source_sha256"]!=spec["source_sha256"]:raise ValueError("Review source mismatch")
    lookup={int(i):j for j,i in enumerate(ids)};seen=set();rows=[]
    with table.open(newline="") as f:
        for row in csv.DictReader(f):
            i=int(row["source_index"])
            if i not in lookup or i in seen:raise ValueError("Invalid or duplicate point")
            seen.add(i);j=lookup[i];p=[float(row[k]) for k in ("easting","northing","ODN_height")]
            if not np.array_equal(p,xyz[j]) or int(row["provider_class"])!=int(cls[j]):raise ValueError("Original point changed")
            role=row["reviewed_role"].strip()
            if role in ("","unknown"):continue
            if role not in ROLES:raise ValueError("Unknown role")
            rows.append({"source_index":i,"xyz_bng_odn":p,"role":role,"reviewed":True})
    if output.exists():raise ValueError("Fresh review required")
    output.write_text(json.dumps({"scene_sha256":spec["sha256"],"source_sha256":spec["source_sha256"],"returns":rows},indent=2))
    return len(rows)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="mode",required=True)
    for mode in ("export","import"):
        s=sub.add_parser(mode)
        for n in (("scene","output") if mode=="export" else ("scene","table","source","output")):s.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    if a.mode=="export":export_review(a.scene,a.output)
    else:print("Reviewed original records:",import_review(a.scene,a.table,a.source,a.output))

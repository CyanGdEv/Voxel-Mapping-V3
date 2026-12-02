"""Import a reviewed native BNG/ODN triangular OBJ into a surface evidence ledger."""
import argparse,json
from pathlib import Path
from voxel_mapper.public_evidence import sha
from voxel_mapper.mesh_surface import read_obj,audit_surface

def run(mesh,manifest,output,ledger=None):
    if output.exists():raise ValueError("Fresh output required")
    spec=json.loads(manifest.read_text());source=spec["source"]
    if sha(mesh)!=source["sha256"]:raise ValueError("Mesh source identity mismatch")
    checks=(manifest.parent/spec["checkpoints_file"]).resolve()
    if not checks.is_relative_to(manifest.parent.resolve()) or sha(checks)!=spec["checkpoints_sha256"]:
        raise ValueError("Checkpoint file identity mismatch")
    check_data=json.loads(checks.read_text())
    if check_data["mesh_sha256"]!=source["sha256"] or check_data["crs"]!="EPSG:27700" or check_data["vertical_datum"]!="ODN" or not check_data.get("survey_reference") or check_data["lineage"]==source["lineage"]:
        raise ValueError("Separate checkpoint lineage and metric frame required")
    vertices,faces=read_obj(mesh);measured=[]
    if ledger:
        if sha(ledger)!=spec["measured_ledger_sha256"]:raise ValueError("Measured ledger identity mismatch")
        data=json.loads(ledger.read_text())
        if data.get("original_las_replayed") is not True or data["grid"]!=spec["grid"]:raise ValueError("Exact replayed measured grid required")
        measured=[r["xyz"] for r in data["records"]]
    result=audit_surface(vertices,faces,spec["grid"],source,check_data["checks"],spec.get("reviewed_faces",[]),
                         measured_cells=measured,protected=spec.get("protected",[]))
    result.update(manifest_sha256=sha(manifest),checkpoints_sha256=sha(checks),measured_ledger_sha256=sha(ledger) if ledger else None)
    output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(result,indent=2))
    return {"statistics":result["statistics"],"counts":result["counts"],"native_blocks_changed":0}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("mesh","manifest","output"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--ledger",type=Path);a=p.parse_args();print(json.dumps(run(a.mesh,a.manifest,a.output,a.ledger),indent=2))

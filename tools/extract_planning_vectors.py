"""Inventory vector planning PDFs, optionally register reviewed plan lines."""
import argparse,json
from pathlib import Path
from voxel_mapper.planning_vectors import inventory,register_plan,register_lines
from voxel_mapper.public_evidence import sha

def run(pdf,output,review=None):
    if output.exists():raise ValueError("Fresh output required")
    result=inventory(pdf)
    output.mkdir(parents=True);(output/"inventory.json").write_text(json.dumps(result,indent=2))
    if review:
        spec=json.loads(review.read_text())
        if spec["source_sha256"]!=result["source_sha256"] or spec["inventory_sha256"]!=sha(output/"inventory.json"):
            raise ValueError("Review source identity differs")
        if spec["view_type"]!="site_plan":raise ValueError("Only plan views can use XY registration")
        if not all(spec.get(k) for k in ("application_reference","drawing_number","revision","drawing_date","control_source_sha256")):
            raise ValueError("Drawing revision/date and control source required")
        page=result["pages"][spec["page"]]
        x0,y0,x1,y1=spec["region_pt"];a,b,c,d=page["unrotated_bounds_pt"]
        if not a<=x0<x1<=c or not b<=y0<y1<=d:raise ValueError("Region outside page")
        registration=register_plan(spec["fit_controls"],spec["check_controls"],spec["region_pt"],spec["scale_denominator"])
        features=register_lines(page,registration,spec["reviewed_vector_ids"])
        (output/"registered-lines.geojson").write_text(json.dumps({"type":"FeatureCollection","name":"document_lines_BNG","crs":{"type":"name","properties":{"name":"EPSG:27700"}},"features":features},indent=2))
        (output/"registration.json").write_text(json.dumps({**registration,"review_sha256":sha(review),
            "application_reference":spec["application_reference"],"drawing_number":spec["drawing_number"],"revision":spec["revision"],"drawing_date":spec["drawing_date"],
            "registered_lines":len(features),"as_built_verified":False,"native_blocks_changed":0},indent=2))
    return {"pages":result["page_count"],"vectors":result["vector_count"],"native_blocks_changed":0}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pdf",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--review",type=Path)
    a=p.parse_args();print(json.dumps(run(a.pdf,a.output,a.review),indent=2))

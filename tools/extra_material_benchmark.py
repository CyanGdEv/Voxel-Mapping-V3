"""Public-only extra material source discovery; no OS credentials or world data."""
import argparse,json
from pathlib import Path
from tools.build_public_park import PARKS
from voxel_mapper.material_pipeline import collect
from voxel_mapper.extra_material_sources import acquire_overture,acquire_geograph
def main():
    p=argparse.ArgumentParser();p.add_argument("--park",choices=PARKS,required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    bounds=PARKS[a.park]["bounds_bng"];docs=collect(a.output,a.park);o=acquire_overture(a.output,bounds);g=acquire_geograph(a.output,bounds)
    report={"premium_os_requests":0,"documents_retrieved":sum(r["status"]=="retrieved" for r in docs["documents"]),"route_observations":sum(len(r.get("route_observations",[])) for r in docs["documents"]),"overture":o,"geograph_status":g["status"],"geograph_photos":len(g["photos"]),"material_cells_changed":0}
    (a.output/"summary.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=="__main__":main()

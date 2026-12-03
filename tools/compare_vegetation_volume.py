"""Replay a dated EA LiDAR crop and compare vertical vegetation reconstruction."""
import argparse,json
from pathlib import Path
import numpy as np
import rasterio
from voxel_mapper.public_evidence import sha
from voxel_mapper.ride_scene_intake import select_scene
from voxel_mapper.vegetation_volume import run
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();receipt=json.loads((a.source/"lidar-evidence.json").read_text());bounds=receipt["bounds_bng"]
    dtm=a.source/"ea-national-dtm.tif"
    data,source=select_scene(a.source/"ea-point-cloud.las",dtm,receipt,bounds)
    with rasterio.open(dtm) as f:terrain=f.read(1,masked=True).astype(float).filled(np.nan)
    if not np.isfinite(terrain).all():raise ValueError("Complete ground required for diagnostic rays")
    arrays,report=run(terrain,data["xyz_bng_odn"],data["provider_class"],data["height_above_ground_m"],bounds)
    a.output.mkdir(parents=True,exist_ok=False)
    target=a.output/"volume-comparison.npz";np.savez_compressed(target,**arrays)
    report.update(source_sha256=source["source_sha256"],dtm_sha256=source["dtm_sha256"],survey=source["survey"],bounds_bng=bounds,payload_sha256=sha(target))
    (a.output/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=="__main__":main()

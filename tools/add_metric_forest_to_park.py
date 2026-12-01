"""Apply the supplied tree algorithm to an existing packed metric park."""
import json
from pathlib import Path
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.metric_forest import integrate
from tools.generate_surveyed_park import ID,NAMES,is_bridge_feature


def prepare(source,packed,output,*,max_trees=None,seed=7310):
    import rasterio
    from rasterio.features import rasterize
    output.mkdir(parents=True,exist_ok=False);meta=json.loads((packed/'park.json').read_text());assert sha(packed/'park.npz')==meta['payload_sha256'];arrays=dict(np.load(packed/'park.npz'))
    # Palette indices from the existing payload are preserved; new tree entries
    # are appended, never remapped to a different old material.
    if NAMES[:len(meta['native_palette'])]!=meta['native_palette']:raise ValueError('Packed palette is not a compatible prefix')
    with rasterio.open(source/'ea-dtm.tif')as f:terrain=f.read(1);tf=f.transform
    with rasterio.open(source/'ea-dsm.tif')as f:
        if f.transform!=tf or f.shape!=terrain.shape:raise ValueError('Tree raster registration mismatch')
        surface=f.read(1)
    protected=np.zeros(terrain.shape,bool);areas=json.loads((source/'os/Topography_TopographicArea.geojson').read_text())['features'];bridge_geoms=[(f['geometry'],1)for f in areas if is_bridge_feature(f['properties'])]
    if bridge_geoms:protected=rasterize(bridge_geoms,out_shape=terrain.shape,transform=tf,all_touched=True).astype(bool)
    report=integrate(arrays,terrain,surface,vertical_offset=meta['vertical_offset_m'],block_ids=ID,max_trees=max_trees,seed=seed,protected_mask=protected);report['algorithm_source_sha256']=sha(Path('voxel_mapper/forest_algorithm.py'));report['source_raster_sha256s']={str(p):sha(p)for p in [source/'ea-dtm.tif',source/'ea-dsm.tif']}
    np.savez_compressed(output/'park.npz',**arrays);meta.update(native_palette=NAMES,payload_sha256=sha(output/'park.npz'),forest_generation=report);meta['park']=meta['park']+' - Metric Forest';(output/'park.json').write_text(json.dumps(meta,indent=2));(output/'forest-report.json').write_text(json.dumps(report,indent=2));print({k:report[k]for k in ['detected_canopy_targets','attempted_targets','generated_trees','forest_blocks']},flush=True)

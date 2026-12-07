"""Train and replay a bounded experimental local track reconstruction.

Outputs a model, held-out diagnostics, predictions and provenance. Produces
no accepted labels or production repairs. Run in the structural GIS runtime.
"""
import argparse
import hashlib
import json
from pathlib import Path
import pickle
import zipfile

import numpy as np

from voxel_mapper.track_reconstruction import (shape_features,train_local,infer_local,
    bridge_short_gaps,component_count)


def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def run(training, context, dtm, annotations, output, *, origin=(512,192), crop=(592,400,128,128)):
    import rasterio
    if output.exists():raise ValueError('Fresh experiment directory required')
    output.mkdir(parents=True)
    with zipfile.ZipFile(training) as z:
        labels=dict(np.load(z.open('supervision.npz'),allow_pickle=False))
        manifest=json.loads(z.read('manifest.json'))
    if sha(annotations)!=manifest['annotations_sha256'] or not any(
        row['sha256']==sha(context) and tuple(row['origin_xz'])==tuple(origin) for row in manifest['area_sources']):
        raise ValueError('Reviewed archive source identities differ')
    source=dict(np.load(context,allow_pickle=False))
    v=source['voxels'].copy();v[:,[0,2]]+=origin
    xyz=source['measured_centroids'].copy();xyz[:,[0,2]]+=origin
    x,z,w,h=crop
    # Include an eight-metre halo in neighbourhood features, but not inference.
    take=(v[:,0]>=x-8)&(v[:,0]<x+w+8)&(v[:,2]>=z-8)&(v[:,2]<z+h+8)
    v=v[take];xyz=xyz[take]
    with rasterio.open(dtm) as raster:
        frame=manifest['source_frame']
        if raster.crs.to_string()!=frame['horizontal_crs'] or not np.allclose(tuple(raster.transform)[:6],frame['grid_transform']):
            raise ValueError('Source-frame DTM registration differs')
        terrain=raster.read(1)
    hag=xyz[:,1]+frame['vertical_offset_m']-terrain[v[:,2],v[:,0]]
    features,names=shape_features(xyz,hag,source['source_return_counts'][take])
    lookup={tuple(p):i for i,p in enumerate(v)}
    ids=np.array([lookup[tuple(p)] for p in labels['source_grid_voxels']])
    if not np.allclose(xyz[ids],labels['measured_xyz_source_grid'],atol=1e-5):
        raise ValueError('Training centroids do not match measured context')
    if len(set(ids))!=len(ids):raise ValueError('Duplicate training positions')
    model,diagnostics=train_local(xyz[ids],labels['labels'],features[ids])
    model['feature_names']=names+['curve_horizontal_residual_m','curve_vertical_residual_m','curve_distance_m','curve_extension_m']
    with (output/'model.pkl').open('xb') as f:pickle.dump(model,f)
    selected,mean,minimum,curve=infer_local(model,xyz,features,xyz[ids][labels['labels']==2])
    in_crop=(v[:,0]>=x)&(v[:,0]<x+w)&(v[:,2]>=z)&(v[:,2]<z+h)
    reviewed=np.zeros(len(v),bool);reviewed[ids]=True
    selected &= in_crop & ~reviewed & ~source['protected_ruin'][take]
    predicted=v[selected]
    measured_track=v[ids][labels['labels']==2]
    endpoints=np.concatenate([measured_track,predicted])
    rows=[json.loads(row) for row in annotations.read_text().splitlines()]
    manual=np.array([r['source_grid_voxel'] for r in rows],np.int32)
    protected=[r['source_grid_voxel'] for r in rows if r['semantic_label']!='ride_track']
    # Preserve *every* annotation, including additions into air, and all observed
    # returns. Extra geometry is never allowed to overwrite those positions.
    occupied=np.concatenate([v,manual])
    bridges,links=bridge_short_gaps(endpoints,occupied,protected,max_gap_m=2.5,max_new_voxels=128)
    np.savez_compressed(output/'predictions.npz',candidate_voxels=predicted,
        candidate_score=mean[selected],candidate_minimum_score=minimum[selected],
        candidate_curve_context=curve[selected],confirmed_track=measured_track,
        inferred_gap_voxels=bridges,training_voxels=v[ids],training_labels=labels['labels'])
    (output/'links.json').write_text(json.dumps(links,indent=2)+'\n')
    report={'schema':'experimental-local-track-v1','training_archive_sha256':sha(training),
        'context_sha256':sha(context),'dtm_sha256':sha(dtm),'annotations_sha256':sha(annotations),
        'model_sha256':sha(output/'model.pkl'),'predictions_sha256':sha(output/'predictions.npz'),
        'source_frame':{'horizontal_crs':frame['horizontal_crs'],'affine':frame['grid_transform'],'vertical_offset_m':frame['vertical_offset_m']},
        'crop_xzwh':list(crop),'training_counts':{str(c):int((labels['labels']==c).sum()) for c in [1,2,5]},
        'unmeasured_annotations_used_as_training':0,'reviewed_foliage_negatives':0,
        'candidate_track_voxels':len(predicted),'inferred_gap_voxels':len(bridges),'bracket_links':len(links),
        'longest_bracket_m':max((r['length_m'] for r in links),default=0),
        'confirmed_components':component_count(measured_track),
        'confirmed_plus_predicted_components':component_count(endpoints),
        'after_gap_fill_components':component_count(np.concatenate([endpoints,bridges])),
        'model_inference':True,'geometry_inference':bool(len(bridges)),'production_repair':False,
        'diagnostics':diagnostics,'limitations':[
            'Predictions are unreviewed; scores are not calibrated foliage rejection.',
            'Only one user-selected object, three buffered folds and three seeds; not cross-park validation.',
            'Short straight brackets between observed voxels are inferred geometry, not surveyed track.',
            'LiDAR shape features and terrain share source lineage, not independent evidence.',
            'No building or ruins repair attempted by this track-specific learner.']}
    (output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='diagnostics'},indent=2),flush=True)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ['training','context','dtm','annotations','output']:p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--origin-xz',type=int,nargs=2,default=(512,192),help='Source-context grid origin; Alton pilot default')
    p.add_argument('--crop-xzwh',type=int,nargs=4,default=(592,400,128,128),help='Bounded source-grid crop; Alton pilot default')
    a=p.parse_args();run(a.training,a.context,a.dtm,a.annotations,a.output,origin=a.origin_xz,crop=a.crop_xzwh)

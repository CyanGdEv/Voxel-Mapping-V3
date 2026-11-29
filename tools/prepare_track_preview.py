"""Pack separate confirmed, predicted and filtered reconstruction displays.

Only copies are changed. The full-scene prediction view preserves every source
position. The filtered reconstruction view hides unclassified context explicitly
for inspection; that is not accepted vegetation removal.
"""
import argparse
import json
from pathlib import Path
import shutil

import numpy as np

from voxel_mapper.raw_preview import colour,validate_point_payload
from tools.train_local_track import sha


def prepare(raw, trial, annotations, output):
    report=json.loads((trial/'report.json').read_text())
    if sha(trial/'model.pkl')!=report['model_sha256'] or sha(trial/'predictions.npz')!=report['predictions_sha256'] or sha(annotations)!=report['annotations_sha256']:
        raise ValueError('Experiment artifact identity mismatch')
    raw_meta=json.loads((raw/'sources.json').read_text())
    if sha(raw/'sources.npz')!=raw_meta['payload_sha256'] or raw_meta['model_inference'] is not False:
        raise ValueError('Original measured source display required')
    if output.exists():raise ValueError('Fresh preview payload directory required')
    output.mkdir(parents=True)
    a=dict(np.load(raw/'sources.npz',allow_pickle=False));p=dict(np.load(trial/'predictions.npz',allow_pickle=False))
    x,z,w,h=report['crop_xzwh'];stride=raw_meta['shape'][1]//16
    cid=a['point_chunk'].astype(np.int64)
    v=np.column_stack([cid%stride*16+a['point_x'],a['point_y'],cid//stride*16+a['point_z']])
    take=(v[:,0]>=x)&(v[:,0]<x+w)&(v[:,2]>=z)&(v[:,2]<z+h)
    source={tuple(vv):int(c) for vv,c in zip(v[take],a['point_colour'][take])}
    rows=[json.loads(s) for s in annotations.read_text().splitlines()]
    palette={'ride_support':colour('pink'),'ride_track':colour('red'),'queue_line':colour('cyan')}
    confirmed={tuple(r['source_grid_voxel']):palette[r['semantic_label']] for r in rows}
    for pos in confirmed:
        if not x<=pos[0]<x+w or not z<=pos[2]<z+h:raise ValueError('Annotation outside bounded preview')
    candidates={tuple(v):colour('yellow') for v in p['candidate_voxels']}
    bridges={tuple(v):colour('white') for v in p['inferred_gap_voxels']}
    if set(candidates)&set(confirmed) or not set(candidates)<=set(source) or set(bridges)&(set(source)|set(confirmed)):
        raise ValueError('Predictions/fills overlap protected or unobserved positions')
    packing={}
    for mode,offset in [('confirmed',0),('predictions',256),('reconstruction',512)]:
        folder=output/mode;folder.mkdir()
        points={} if mode=='reconstruction' else source.copy()
        points.update(confirmed)
        if mode!='confirmed':points.update(candidates);points.update(bridges)
        vv=np.array(list(points),np.int32);vv[:,[0,2]]-=[x,z]
        cc=np.array(list(points.values()),np.uint8)
        chunks=(vv[:,2]//16)*(w//16)+vv[:,0]//16;order=np.argsort(chunks,kind='stable')
        arrays=dict(rgb=a['rgb'][z:z+h,x:x+w],dtm_y=a['dtm_y'][z:z+h,x:x+w],
            point_chunk=chunks[order].astype(np.int32),point_x=(vv[order,0]%16).astype(np.uint8),
            point_z=(vv[order,2]%16).astype(np.uint8),point_y=vv[order,1].astype(np.int16),point_colour=cc[order])
        validate_point_payload(arrays,w,h)
        np.savez_compressed(folder/'sources.npz',**arrays)
        meta={'shape':[h,w],'payload_sha256':sha(folder/'sources.npz'),'model_inference':mode!='confirmed',
            'semantic_review':True,'geometry_inference':True,'production_repair':False,
            'preview_kind':'unaccepted_model_reconstruction' if mode!='confirmed' else 'user_annotations',
            'geometry_policy':'Red confirmed track, pink confirmed supports, cyan confirmed queue; yellow unreviewed model track; white inferred short gaps. Filtered view omits unclassified points for inspection only; full-scene and original source remain intact.',
            'model_artifacts':{},'annotations_sha256':sha(annotations),'trial_report_sha256':sha(trial/'report.json')}
        if mode!='confirmed':
            for role,file in [('model','model.pkl'),('predictions','predictions.npz')]:
                shutil.copyfile(trial/file,folder/file)
                meta['model_artifacts'][role]={'file':file,'sha256':sha(folder/file)}
        (folder/'sources.json').write_text(json.dumps(meta,indent=2)+'\n')
        layout={'name':'Alton Towers - Experimental Track Reconstruction',
            'spawn_xyz':[2336,160,-40],
            'views':[{'title':mode.upper(),'role':'rgb','height_role':'dtm_y','points':True,'x_offset':offset,'z_offset':0}]}
        (folder/'layout.json').write_text(json.dumps(layout,indent=2)+'\n')
        packing[mode]={'source_measured_positions':len(source),'display_points':len(points),
            'confirmed_annotations':len(confirmed),'model_points':len(candidates) if mode!='confirmed' else 0,
            'inferred_gap_points':len(bridges) if mode!='confirmed' else 0,
            'unclassified_points_hidden_for_inspection':mode=='reconstruction'}
    (output/'packing-report.json').write_text(json.dumps(packing,indent=2)+'\n')
    print(json.dumps(packing,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ['raw','trial','annotations','output']:p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();prepare(a.raw,a.trial,a.annotations,a.output)

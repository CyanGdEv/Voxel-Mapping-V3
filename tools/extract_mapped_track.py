"""Extract a reviewed-seed mapped circuit and unaccepted measured track candidates.

Keeps full original LiDAR returns, reviewed semantics, human-added geometry and
model candidates separate. Produces no invented elevations or complete mesh.
"""
import argparse
import csv
import json
from pathlib import Path
import pickle

import numpy as np

from voxel_mapper.structure_labels import pack_marker_supervision,file_sha
from voxel_mapper.track_reconstruction import (mapped_track_circuit,project_track_points,
    shape_features,train_circuit_shapes)
from voxel_mapper.raw_preview import colour,validate_point_payload


def run(intake,context,origin,raw,osm,dtm,cloud,output):
    import rasterio
    from affine import Affine
    if output.exists():raise ValueError('Fresh extraction directory required')
    meta=json.loads((raw/'sources.json').read_text());review=json.loads((intake/'report.json').read_text())
    if (file_sha(raw/'sources.npz')!=meta['payload_sha256'] or review['raw_payload_sha256']!=meta['payload_sha256']
            or file_sha(dtm)!=meta['source_hashes']['dtm'] or file_sha(cloud)!=meta['source_hashes']['cloud']):
        raise ValueError('Original source identity mismatch')
    snapshot=json.loads(osm.read_text())
    if snapshot.get('remark'):raise ValueError('Incomplete mapped snapshot')
    rows=[json.loads(s)for s in(intake/'annotations.jsonl').read_text().splitlines()if s.strip()]
    world_ox,world_oz=review['source_view_offset_xz']
    track=[r for r in rows if r['semantic_label']=='ride_track'and r['source_grid_voxel']is not None and r['changed_from_baseline']]
    seeds=np.array([r['source_grid_voxel']for r in track if r['training_eligible']],np.int32)
    route=mapped_track_circuit(snapshot['elements'],seeds[:,[0,2]]+.5,meta['grid_transform'],meta['crs'])
    output.mkdir(parents=True)
    supervision=pack_marker_supervision(intake/'annotations.jsonl',[{'path':context,'origin_xz':origin}],
        output/'reviewed-supervision.zip',source_shape=meta['shape'],source_frame=review['source_frame'])
    import zipfile
    with zipfile.ZipFile(output/'reviewed-supervision.zip')as z:labels=dict(np.load(z.open('supervision.npz'),allow_pickle=False))
    source=dict(np.load(context,allow_pickle=False));v=source['voxels'].copy();v[:,[0,2]]+=origin
    xyz=source['measured_centroids'].copy();xyz[:,[0,2]]+=origin
    bounds=np.concatenate([route['path_xz'],np.array([r['source_grid_voxel']for r in rows if r['source_grid_voxel']is not None])[:,[0,2]]])
    lower=bounds.min(0)-12;upper=bounds.max(0)+12
    take=np.all((v[:,[0,2]]>=lower)&(v[:,[0,2]]<=upper),axis=1);v=v[take];xyz=xyz[take]
    with rasterio.open(dtm)as f:
        if f.crs.to_string()!=meta['crs']or list(f.transform)[:6]!=meta['grid_transform']:raise ValueError('Exact DTM registration required')
        terrain=f.read(1)
    hag=xyz[:,1]+meta['vertical_offset_m']-terrain[v[:,2],v[:,0]]
    physical,names=shape_features(xyz,hag,source['source_return_counts'][take])
    distance,chainage,segment=project_track_points(xyz[:,[0,2]],route['path_xz'])
    # Mapping supplies horizontal context only; it never supplies a target/height.
    features=np.column_stack([physical,distance]);names+=['mapped_route_horizontal_distance_m']
    lookup={tuple(p):i for i,p in enumerate(v)}
    ids=np.array([lookup[tuple(p)]for p in labels['source_grid_voxels']])
    if not np.allclose(xyz[ids],labels['measured_xyz_source_grid'],atol=1e-5):raise ValueError('Reviewed source centroids differ')
    baseline,baseline_diagnostics=train_circuit_shapes(xyz[ids],labels['labels'],physical[ids])
    model,diagnostics=train_circuit_shapes(xyz[ids],labels['labels'],features[ids]);model['feature_names']=names
    with(output/'model.pkl').open('xb')as f:pickle.dump(model,f)
    scores=np.array([m.predict_proba(features)[:,1]for m in model['models']]);minimum=scores.min(0)
    reviewed_keys={tuple(r['source_grid_voxel'])for r in rows if r['source_grid_voxel']is not None}
    reviewed=np.array([tuple(p)in reviewed_keys for p in v])
    selected=(minimum>=model['threshold'])&(distance<=2.5)&(hag>=.75)&(hag<=40)&~reviewed&~source['protected_ruin'][take]
    covered=np.asarray(route['covered_segments'],bool)[segment]
    covered_withheld=int(np.count_nonzero(selected&covered));selected&=~covered
    candidates=v[selected];measured=v[ids][labels['labels']==2]
    if not set(map(tuple,seeds))<=set(map(tuple,measured)):raise ValueError('Some reviewed measured track lacks descriptors')
    human=np.array([r['source_grid_voxel']for r in track if not r['training_eligible']],np.int32).reshape(-1,3)
    # Crop whole selected circuit plus annotations, using existing metre/block grid.
    extent=np.concatenate([route['path_xz'],np.array([r['source_grid_voxel']for r in track])[:,[0,2]]])
    x,z=(np.floor((extent.min(0)-8)/16)*16).astype(int);end=(np.ceil((extent.max(0)+8)/16)*16).astype(int);w,h=map(int,end-[x,z])
    if x<0 or z<0 or x+w>meta['shape'][1]or z+h>meta['shape'][0]:raise ValueError('Mapped circuit exceeds available source crop')
    all_points={tuple(p):colour('red')for p in measured};all_points.update({tuple(p):colour('brown')for p in human});all_points.update({tuple(p):colour('yellow')for p in candidates})
    points=np.array(list(all_points),np.int32);local=points.copy();local[:,[0,2]]-=[x,z]
    cc=np.array(list(all_points.values()),np.uint8);chunk=(local[:,2]//16)*(w//16)+local[:,0]//16;order=np.argsort(chunk,kind='stable')
    preview=output/'preview';preview.mkdir()
    floor_y=int(points[:,1].min())-6
    floor=np.full((h,w),colour('light_gray'),np.uint8)
    for a,b in zip(route['path_xz'][:-1],route['path_xz'][1:]):
        count=max(2,int(np.ceil(np.linalg.norm(b-a)*4)))
        cells=np.floor(a+np.linspace(0,1,count)[:,None]*(b-a)).astype(int)-[x,z]
        floor[cells[:,1],cells[:,0]]=colour('blue')
    arrays={'track':floor,'inspection_floor_y':np.full((h,w),floor_y,np.int16),
        'point_chunk':chunk[order].astype(np.int32),'point_x':(local[order,0]%16).astype(np.uint8),
        'point_z':(local[order,2]%16).astype(np.uint8),'point_y':local[order,1].astype(np.int16),'point_colour':cc[order]}
    validate_point_payload(arrays,w,h);np.savez_compressed(preview/'sources.npz',**arrays)
    prediction={'candidate_voxels':candidates,'candidate_minimum_score':minimum[selected],
        'candidate_mean_score':scores.mean(0)[selected],'candidate_centroids':xyz[selected],
        'candidate_route_distance_m':distance[selected],'candidate_chainage_m':chainage[selected],
        'reviewed_measured_track':measured,'human_added_track':human,'route_xz':route['path_xz']}
    np.savez_compressed(output/'predictions.npz',**prediction)
    import shutil
    for name in ['model.pkl','predictions.npz']:shutil.copyfile(output/name,preview/name)
    policy='Red=reviewed measured track; brown=unmeasured user geometry; yellow=unaccepted measured track candidate. Blue line on flat grey inspection floor is a 2-D map projection, not track elevation/terrain. All context hidden only in this extraction view; original world/data remain unchanged. No track height interpolation or gap filling.'
    pm={'shape':[h,w],'model_inference':True,'geometry_inference':bool(len(human)),'semantic_review':True,
        'preview_kind':'unaccepted_model_reconstruction','production_repair':False,'payload_sha256':file_sha(preview/'sources.npz'),
        'model_artifacts':{role:{'file':name,'sha256':file_sha(preview/name)}for role,name in [('model','model.pkl'),('predictions','predictions.npz')]},'geometry_policy':policy}
    (preview/'sources.json').write_text(json.dumps(pm,indent=2)+'\n')
    centre=np.median(measured,axis=0);spawn=[int(centre[0]+world_ox),int(max(points[:,1])+10),int(centre[2]+world_oz)]
    layout={'name':'Wicker Man - Track Extraction Review','spawn_xyz':spawn,'direction_markers':False,
        'views':[{'title':'ISOLATED TRACK EVIDENCE','role':'track','height_role':'inspection_floor_y','points':True,'x_offset':world_ox+int(x),'z_offset':world_oz+int(z)}]}
    (preview/'layout.json').write_text(json.dumps(layout,indent=2)+'\n')
    # Preserve a 2-D route with no fabricated Z/elevation component.
    tf=Affine(*meta['grid_transform']);bng=[list(tf*tuple(p))for p in route['path_xz']]
    geo={'type':'FeatureCollection','crs':{'type':'name','properties':{'name':meta['crs']}},
        'attribution':'© OpenStreetMap contributors, ODbL 1.0; https://www.openstreetmap.org/copyright',
        'features':[{'type':'Feature','geometry':{'type':'LineString','coordinates':bng},'properties':{
            'source_way_ids':[r['source_way_id']for r in route['ways']],'horizontal_length_m':route['horizontal_length_m'],
            'elevations_known':False,'geometry_role':'mapped_horizontal_search_context_only','accepted_training_label':False}}]}
    (output/'mapped-circuit-bng.geojson').write_text(json.dumps(geo)+'\n')
    # One-metre bins report retrieval coverage, not independently verified recall.
    coverage={}
    for name,positions in [('reviewed',xyz[ids][labels['labels']==2]),('candidates',xyz[selected])]:
        d,s,_=project_track_points(positions[:,[0,2]],route['path_xz']);coverage[name]=np.unique(np.floor(s[d<=2.5]).astype(int))
    count=int(np.ceil(route['horizontal_length_m']));union=np.union1d(coverage['reviewed'],coverage['candidates'])
    review_queue=[]
    for bin_id in range(count):
        if bin_id in union:continue
        pool=np.flatnonzero((np.floor(chainage)==bin_id)&(distance<=4)&(hag>=.75)&(hag<=40)&~reviewed)
        if not len(pool):continue
        i=int(pool[np.argmax(minimum[pool])])
        review_queue.append({'source_grid_voxel':v[i].tolist(),'measured_centroid_source_grid':xyz[i].tolist(),
            'route_bin_m':bin_id,'uncalibrated_model_minimum':float(minimum[i]),
            'mapped_route_distance_m':float(distance[i]),'mapped_covered_or_tunnel':bool(covered[i]),'training_target':255,
            'status':'ignore_unreviewed','reason':'Unresolved route bin; review retrieval only, no propagated track label'})
    (output/'review-queue.jsonl').write_text(''.join(json.dumps(row)+'\n'for row in review_queue))
    with(output/'route-coverage.csv').open('w',newline='')as f:
        writer=csv.writer(f);writer.writerow(['chainage_bin_m','reviewed_measured_support','unaccepted_candidate_support','height_profile_accepted'])
        for bin_id in range(count):writer.writerow([bin_id,int(bin_id in coverage['reviewed']),int(bin_id in coverage['candidates']),False])
    with(output/'track-voxels.csv').open('w',newline='')as f:
        writer=csv.writer(f);writer.writerow(['source_x','world_y','source_z','world_x','world_z','status','minimum_model_score'])
        for status,values,values_score in [('reviewed_measured_track',measured,[None]*len(measured)),('human_added_unmeasured_track',human,[None]*len(human)),('unaccepted_model_candidate',candidates,minimum[selected])]:
            for pos,score in zip(values,values_score):writer.writerow([int(pos[0]),int(pos[1]),int(pos[2]),int(pos[0]+world_ox),int(pos[2]+world_oz),status,''if score is None else float(score)])
    report={'schema':'mapped-circuit-track-extraction-v1','source_hashes':{name:file_sha(p)for name,p in [('annotations',intake/'annotations.jsonl'),('intake_report',intake/'report.json'),('context',context),('raw',raw/'sources.npz'),('osm',osm),('dtm',dtm),('cloud',cloud)]},
        'marked_world_sha256':review['marked_archive_sha256'],'source_frame':review['source_frame'],'context_origin_xz':list(origin),
        'osm_database_snapshot_date':snapshot.get('osm3s',{}).get('timestamp_osm_base'),'route':{k:v for k,v in route.items()if k!='path_xz'},
        'crop_xzwh':[int(x),int(z),w,h],'artificial_inspection_floor_y':floor_y,'blue_floor_line_is_2d_map_only':True,'training_class_counts':supervision['class_counts'],'unmatched_training_targets':supervision['unmatched_reviewed_targets'],
        'reviewed_measured_track_voxels':len(measured),'human_added_track_voxels':len(human),'candidate_track_voxels':len(candidates),
        'covered_way_candidate_voxels_withheld':covered_withheld,'inferred_gap_voxels':0,'scene_voxels_examined':len(v),'route_bin_count':count,'bins_with_reviewed_measured_support':len(coverage['reviewed']),
        'bins_with_candidate_or_reviewed_support':len(union),'bins_without_selected_measured_support':count-len(union),
        'unlabelled_review_queue_voxels':len(review_queue),'complete_3d_track_extracted':False,'full_mapped_2d_circuit_extracted':True,'model_promoted':False,'accepted_production_changes':0,
        'shape_only_diagnostics':baseline_diagnostics,'shape_route_diagnostics':diagnostics,
        'model_sha256':file_sha(output/'model.pkl'),'predictions_sha256':file_sha(output/'predictions.npz'),'spawn_xyz':spawn,
        'limitations':['Mapped horizontal circuit is not a surveyed 3-D track or measured width.',
            'Reviewed labels cover one section; unmarked foliage/building returns are not negative training examples.',
            'Scores and route-bin retrieval coverage are not calibrated precision/recall or physical completeness.',
            'Candidates can include foliage, supports or roof errors; all remain unaccepted.',
            'Covered/tunnel mapped segments cannot acquire new automatic track candidates from overhead returns.','No missing track elevations, tunnels, meshes or gap blocks are invented.','LiDAR remains the original 2022 survey lineage.']}
    # Save exact original measured returns behind selected voxels, not voxel centres.
    report['raw_return_extraction']=extract_returns(cloud,measured,candidates,minimum[selected],meta,output/'track-evidence.laz')
    # Keep every source voxel in the 4m search corridor available for review,
    # including low-scoring track, foliage, supports, ground and buildings.
    measured_keys=set(map(tuple,measured));nontrack_keys=set(map(tuple,labels['source_grid_voxels'][labels['labels']!=2]))
    corridor=(distance<=4)&np.array([tuple(p)not in measured_keys for p in v])
    states=np.array([4 if tuple(p)in nontrack_keys else 2 if choose else 3 for p,choose in zip(v[corridor],selected[corridor])],np.uint8)
    report['corridor_return_extraction']=extract_returns(cloud,measured,v[corridor],minimum[corridor],meta,output/'unclassified-route-corridor.laz',candidate_states=states)
    (output/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items()if 'diagnostics'not in k},indent=2));return report


def extract_returns(cloud,reviewed,candidates,scores,meta,output,*,candidate_states=None):
    """Preserve original LAS records; annotations live in a paired NPZ sidecar.

    The real EA source contains multiple ExtraBytes VLRs and opaque bytes.
    Adding dimensions rewrites that metadata incompatibly in laspy; keeping
    source records/VLRs intact also avoids changing provider classification.
    """
    import hashlib
    import laspy
    if output.exists()or output.with_suffix('.annotations.npz').exists()or output.resolve()==cloud.resolve():raise ValueError('Fresh distinct return extract and sidecar required')
    width=meta['shape'][1];grid=meta['grid_transform'];offset=meta['vertical_offset_m']
    if grid[0]!=1 or grid[4]!=-1 or grid[1]or grid[3]:raise ValueError('Native north-up metre grid required')
    def key(v):return(v[:,2].astype(np.int64)*width+v[:,0])*384+v[:,1]+64
    points=np.concatenate([reviewed,candidates]);keys=key(points);order=np.argsort(keys);keys=keys[order]
    if len(np.unique(keys))!=len(keys):raise ValueError('Duplicate selected source voxels')
    candidate_states=np.full(len(candidates),2,np.uint8)if candidate_states is None else np.asarray(candidate_states,np.uint8)
    if candidate_states.shape!=(len(candidates),)or not set(np.unique(candidate_states))<={2,3,4}:raise ValueError('Explicit candidate/corridor/nontrack states required')
    state=np.concatenate([np.ones(len(reviewed),np.uint8),candidate_states])[order]
    score=np.concatenate([np.full(len(reviewed),np.nan),scores])[order]
    count=0;scanned=0;states={i:0 for i in [1,2,3,4]};ordinals=[];review_states=[];model_scores=[];matched=set();expected=hashlib.sha256()
    with laspy.open(cloud)as reader:
        with laspy.open(output,mode='w',header=reader.header.copy())as writer:
            for p in reader.chunk_iterator(500000):
                vx=np.floor(np.round((np.asarray(p.x)-grid[2])/grid[0],8)).astype(np.int64)
                vz=np.floor(np.round((np.asarray(p.y)-grid[5])/grid[4],8)).astype(np.int64)
                vy=np.floor(np.round(np.asarray(p.z)-offset,8)).astype(np.int64)
                query=(vz*width+vx)*384+vy+64;pos=np.searchsorted(keys,query);good=pos<len(keys)
                good[good]&=keys[pos[good]]==query[good]
                good&=(vx>=0)&(vx<width)&(vz>=0)&(vz<meta['shape'][0])&(vy>=-64)&(vy<320)
                good&=~np.asarray(p.withheld,bool)&~np.asarray(p.synthetic,bool)&~np.isin(p.classification,[7,18])
                good&=(np.asarray(p.return_number)>=1)&(np.asarray(p.return_number)<=np.asarray(p.number_of_returns))
                if good.any():
                    selected=p[good];writer.write_points(selected);expected.update(selected.array.tobytes());count+=len(selected)
                    matched.update(map(int,query[good]));ordinals.append(scanned+np.flatnonzero(good));review_states.append(state[pos[good]]);model_scores.append(score[pos[good]])
                    for code in states:states[code]+=int(np.count_nonzero(state[pos[good]]==code))
                scanned+=len(p)
        if scanned!=reader.header.point_count:raise ValueError('Truncated source point cloud')
    actual=hashlib.sha256()
    with laspy.open(output)as check:
        if check.header.point_count!=count or check.header.parse_crs().to_string()!=meta['crs']:raise ValueError('Extracted point cloud identity/CRS differs')
        for p in check.chunk_iterator(500000):actual.update(p.array.tobytes())
    if actual.digest()!=expected.digest()or len(matched)!=len(keys):raise ValueError('Original selected return bytes or voxel membership differs')
    sidecar=output.with_suffix('.annotations.npz')
    np.savez_compressed(sidecar,original_source_index=np.concatenate(ordinals)if ordinals else np.empty(0,np.uint64),
        track_review_state=np.concatenate(review_states)if review_states else np.empty(0,np.uint8),
        track_model_score=np.concatenate(model_scores)if model_scores else np.empty(0,np.float32))
    return {'path':output.name,'sha256':file_sha(output),'bytes':output.stat().st_size,'source_points_scanned':scanned,'extracted_returns':count,
        'reviewed_track_returns':states[1],'candidate_track_returns':states[2],'unclassified_corridor_returns':states[3],'reviewed_nontrack_returns':states[4],
        'selected_voxels_with_original_returns':len(matched),'original_return_record_bytes_sha256':actual.hexdigest(),
        'original_fields_preserved':True,'source_classification_overwritten':False,'metadata_dimensions_added':False,
        'annotation_sidecar':{'path':sidecar.name,'sha256':file_sha(sidecar),'row_order':'Same order as extracted LAZ records',
            'track_review_state':'1 reviewed measured track; 2 unaccepted model candidate; 3 unclassified route corridor; 4 reviewed nontrack',
            'track_model_score':'uncalibrated ensemble minimum; NaN on reviewed track labels','original_source_index':'zero-based point ordinal in immutable source LAS'}}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ['intake','context','raw','osm','dtm','cloud','output']:p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--context-origin-xz',nargs=2,type=int,required=True)
    a=p.parse_args();run(a.intake,a.context,a.context_origin_xz,a.raw,a.osm,a.dtm,a.cloud,a.output)

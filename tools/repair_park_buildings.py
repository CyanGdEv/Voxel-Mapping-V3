"""Audit all cached park building returns and propose bounded surface repairs.

No trained building classifier, planning drawing alignment or unseen facade
extrusion is claimed. Produces separate diagnostic source/repair world payloads.
"""
import argparse
import collections
import json
from pathlib import Path

import numpy as np

from voxel_mapper.lidar_shells import fit_surface_planes,triangulated_surface_gaps
from voxel_mapper.raw_preview import colour,validate_point_payload
from voxel_mapper.public_evidence import sha


def run(raw,cloud,dtm,dsm,osm,output):
    import laspy,rasterio
    from affine import Affine
    from pyproj import Transformer
    from rasterio.features import rasterize
    from shapely.geometry import shape,mapping,box
    from shapely.ops import transform
    from scipy.ndimage import label
    if output.exists():raise ValueError('Fresh park building audit directory required')
    meta=json.loads((raw/'sources.json').read_text());tf=Affine(*meta['grid_transform']);h,w=meta['shape'];offset=meta['vertical_offset_m']
    if meta['model_inference'] is not False or sha(raw/'sources.npz')!=meta['payload_sha256']:raise ValueError('Measured source identity differs')
    for name,path in [('cloud',cloud),('dtm',dtm),('dsm',dsm)]:
        if sha(path)!=meta['source_hashes'][name]:raise ValueError('Source lineage/identity differs: '+name)
    output.mkdir(parents=True)
    rasters=[]
    for path in [dtm,dsm]:
        with rasterio.open(path) as s:
            if s.crs.to_epsg()!=27700 or s.transform!=tf or s.shape!=(h,w):raise ValueError('Exact source grid required')
            rasters.append(s.read(1,masked=True).astype(float).filled(np.nan))
    terrain,surface=rasters
    a=dict(np.load(raw/'sources.npz',allow_pickle=False));cid=a['point_chunk'].astype(np.int64)
    voxels=np.column_stack([cid%(w//16)*16+a['point_x'],a['point_y'],cid//(w//16)*16+a['point_z']]).astype(np.int32)
    white=voxels[a['point_colour']==colour('white')]
    key=lambda v:(v[:,2].astype(np.int64)*w+v[:,0])*384+v[:,1]+64
    whitekeys=np.sort(key(white));points=[];scanned=excluded=0
    with laspy.open(cloud) as reader:
        for p in reader.chunk_iterator(500000):
            scanned+=len(p);cl=np.asarray(p.classification)
            good=~np.asarray(p.withheld,bool)&~np.asarray(p.synthetic,bool)&(cl==6)
            good&=(np.asarray(p.return_number)>=1)&(np.asarray(p.return_number)<=np.asarray(p.number_of_returns))
            e,n,y=np.asarray(p.x)[good],np.asarray(p.y)[good],np.asarray(p.z)[good]-offset
            x,z=(~tf)*(e,n);xyz=np.column_stack([x,y,z]);v=np.floor(np.round(xyz,8)).astype(int)
            bounded=(v[:,0]>=0)&(v[:,0]<w)&(v[:,2]>=0)&(v[:,2]<h)&(v[:,1]>=-64)&(v[:,1]<320)
            xyz=xyz[bounded];v=v[bounded];take=np.isin(key(v),whitekeys,assume_unique=False)
            excluded+=int((~take).sum());points.append(xyz[take])
        if scanned!=reader.header.point_count:raise ValueError('Truncated source cloud')
    xyz=np.concatenate(points);v=np.floor(np.round(xyz,8)).astype(int);order=np.argsort(key(v),kind='stable');keys,first,count=np.unique(key(v)[order],return_index=True,return_counts=True)
    centres=np.add.reduceat(xyz[order],first,axis=0)/count[:,None]
    v=v[order[first]]
    project=Transformer.from_crs(4326,27700,always_xy=True);extent=box(*rasterio.transform.array_bounds(h,w,tf));features=[];polygons=[];ruins=[];holes=[]
    for f in json.loads(osm.read_text())['features']:
        t=f['properties'];g=shape(f['geometry'])
        if t.get('building') in (None,'no') or g.geom_type not in ('Polygon','MultiPolygon') or not g.is_valid:continue
        g=transform(project.transform,g)
        if not g.intersects(extent):continue
        ident=len(features)+1;ruin=t.get('historic')=='ruins' or t.get('ruins')=='yes' or t.get('building')=='ruins'
        features.append({'id':ident,'source_feature':f['id'],'tags':t,'ruin':ruin,'footprint_area_m2':g.area});polygons.append((g,ident))
        if ruin:ruins.append((mapping(g),1))
        for poly in ([g] if g.geom_type=='Polygon' else g.geoms):
            for ring in poly.interiors:
                from shapely.geometry import Polygon
                holes.append((mapping(Polygon(ring)),1))
    ids=rasterize([(mapping(g),i) for g,i in polygons],out_shape=(h,w),transform=tf,fill=0,dtype='int32')
    overlap=rasterize([(mapping(g),1) for g,i in polygons],out_shape=(h,w),transform=tf,fill=0,dtype='uint16',merge_alg=rasterio.enums.MergeAlg.add)
    ids[overlap>1]=-1
    protect=rasterize(ruins+holes,out_shape=(h,w),transform=tf,fill=0,dtype='uint8').astype(bool) if ruins+holes else np.zeros((h,w),bool)
    groups=ids[v[:,2],v[:,0]]
    # Unmapped source-classified structures receive observation-only connected
    # components, never a fabricated footprint or feature identity.
    unknown=np.zeros((h,w),bool);take=(groups==0)&~protect[v[:,2],v[:,0]];unknown[v[take,2],v[take,0]]=True
    components,n=label(unknown,structure=np.ones((3,3),int));groups[take]=components[v[take,2],v[take,0]]+len(features)+1
    protected=set(zip(*np.where(protect)[::-1]));occupied={tuple(p) for p in voxels}
    proposals=[];reports=[]
    for ident in sorted(set(range(1,len(features)+1))|set(int(i) for i in np.unique(groups) if i>0)):
        if ident<=0:continue
        index=np.flatnonzero(groups==ident)
        info=features[ident-1] if ident<=len(features) else {'id':int(ident),'source_feature':None,'tags':{},'ruin':False,'footprint_area_m2':None}
        selected=centres[index];vv=v[index];elevated=(selected[:,1]+offset-terrain[vv[:,2],vv[:,0]]>=2)
        selected=selected[elevated]
        stats=dict(info,measured_voxels=len(index),elevated_anchors=len(selected),planes=0,roof_candidates=0,wall_candidates=0)
        if info['ruin'] or len(selected)<16:
            stats['status']='protected_ruin' if info['ruin'] else 'insufficient_measured_surface';reports.append(stats);continue
        fits=fit_surface_planes(selected,seed=41+int(ident));stats['planes']=len(fits)
        for plane in fits:
            anchor=selected[plane['indices']];roof=abs(plane['normal'][1])>=.4
            # Same-survey DSM is a consistency veto, never independent evidence.
            def allowed(point,is_roof):
                xx,yy,zz=np.floor(point).astype(int)
                if not (0<=xx<w and 0<=zz<h) or protect[zz,xx] or ids[zz,xx]<0:return False
                if ident<=len(features) and ids[zz,xx]!=ident:return False
                if ident>len(features) and (ids[zz,xx]!=0 or components[zz,xx] not in (0,ident-len(features)-1)):return False
                dt=terrain[zz,xx];ds=surface[zz,xx]
                if not np.isfinite(dt) or not np.isfinite(ds) or point[1]+offset-dt<2.5:return False
                if is_roof:return abs(point[1]+offset-ds)<=.75
                # Only tiny facade sampling gaps; larger missing walls and possible
                # doors/windows need independent facade evidence, not downfill.
                return ident<=len(features) and point[1]+offset<=ds+.5
            candidates=triangulated_surface_gaps(anchor,plane,occupied=occupied,allowed=allowed,protected=protected,
                max_edge_m=8. if roof else 2.5,max_reach_m=3. if roof else 1.25,close_quantization_cracks=roof)
            for row in candidates:row['feature_id']=int(ident);row['source_feature']=info['source_feature']
            proposals.extend(candidates);stats['roof_candidates']+=sum(p['surface']=='roof' for p in candidates);stats['wall_candidates']+=sum(p['surface']=='wall' for p in candidates)
        stats['status']='candidate_surfaces' if stats['roof_candidates']+stats['wall_candidates'] else 'no_supported_empty_surface';reports.append(stats)
        if len(reports)%25==0:print('Audited structures '+str(len(reports)),flush=True)
    counts=collections.Counter(tuple(p['voxel']) for p in proposals)
    proposals=[p for p in proposals if counts[tuple(p['voxel'])]==1]
    np.savez_compressed(output/'measured-building-anchors.npz',voxels=v,centroids=centres,group_ids=groups)
    (output/'proposals.json').write_text(json.dumps(proposals,indent=2)+'\n')
    (output/'features.json').write_text(json.dumps(reports,indent=2)+'\n')
    report={'schema':'park-building-surface-audit-v1','source_shape_hw':[h,w],'source_frame':{'crs':meta['crs'],'grid_transform':list(tf)[:6],'vertical_offset_m':offset},
        'source_hashes':{name:sha(path) for name,path in [('raw',raw/'sources.npz'),('cloud',cloud),('dtm',dtm),('dsm',dsm),('osm',osm)]},
        'mapped_building_footprints':len(features),'source_points_scanned':scanned,'pure_class6_anchor_voxels':len(v),
        'mixed_class6_points_excluded':excluded,'protected_ruin_and_courtyard_columns':int(protect.sum()),'structures_audited':len(reports),
        'candidate_structures':len({p['feature_id']for p in proposals}),'roof_fill_voxels':sum(p['surface']=='roof'for p in proposals),'wall_fill_voxels':sum(p['surface']=='wall'for p in proposals),
        'conflicting_candidates_withheld':sum(c for c in counts.values()if c>1),'candidate_voxels':len(proposals),'proposals_sha256':sha(output/'proposals.json'),'measured_anchors_sha256':sha(output/'measured-building-anchors.npz'),
        'model_inference':False,'geometry_inference':True,'production_repair':False,
        'limitations':['Inferred surface sampling repairs, not measured or accepted building geometry.','Cannot reconstruct whole missing facades or roof sections beyond measured support.','Provider building classifications may contain foliage errors; no trained building classifier or independent accuracy claim.','DSM/DTM/point cloud share 2022 survey lineage. OSM dates differ; mapped context is not ground truth.','Openings in mapped courtyards/ruins protected; unrecorded openings can remain ambiguous in inferred surfaces.']}
    (output/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2));return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ['raw','cloud','dtm','dsm','osm','output']:p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();run(a.raw,a.cloud,a.dtm,a.dsm,a.osm,a.output)

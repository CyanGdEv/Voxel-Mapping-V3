"""Audit measured 3-D shape against mapped context; pack review-only voxels.

Input areas use the recovered source grid, not camera-relative image pixels.
Screenshots locate areas; they do not supply exact 3-D semantic labels.
"""
import argparse
import collections
import json
from pathlib import Path

import laspy
import numpy as np
import rasterio
from affine import Affine
from pyproj import Transformer
from rasterio.features import rasterize
from shapely.geometry import shape,mapping,box
from shapely.ops import transform

from voxel_mapper.lidar_shells import local_shape_metrics,propose_structural_links,structural_review_flags
from voxel_mapper.point_cloud import is_bng
from voxel_mapper.public_evidence import sha
from voxel_mapper.raw_preview import colour


def context_grids(features,area,grid,*,corridor_m=4):
    """Mapped footprints/search corridors are context, never volume labels."""
    x0,z0,w,h=area;tf=grid*Affine.translation(x0,z0)
    extent=box(*rasterio.transform.array_bounds(h,w,tf));result={};ruins=[]
    for kind in ('building','ride'):
        shapes=[(g.buffer(corridor_m) if kind=='ride' else g,i) for i,g,k,ruin in features if k==kind]
        shapes=[(g,i) for g,i in shapes if g.intersects(extent)]
        counts=rasterize([(mapping(g),1) for g,i in shapes],out_shape=(h,w),transform=tf,fill=0,dtype='uint16',merge_alg=rasterio.enums.MergeAlg.add) if shapes else np.zeros((h,w),np.uint16)
        ids=rasterize([(mapping(g),i) for g,i in shapes],out_shape=(h,w),transform=tf,fill=-1,dtype='int32') if shapes else np.full((h,w),-1,np.int32)
        ids[counts>1]=-2;result[kind]=ids
    ruins=[(mapping(g),1) for i,g,k,ruin in features if ruin and g.intersects(extent)]
    result['ruin']=rasterize(ruins,out_shape=(h,w),transform=tf,fill=0,dtype='uint8').astype(bool) if ruins else np.zeros((h,w),bool)
    return result


def audit(config,output):
    if output.exists():raise ValueError('Fresh audit output required')
    reg_path=Path(config['registration']);reg=json.loads(reg_path.read_text());grid=Affine(*reg['world_grid_edge_to_bng_affine'])
    if reg['horizontal_crs']!='EPSG:27700' or grid.a!=1 or grid.e!=-1 or grid.b or grid.d:raise ValueError('Native metre BNG source grid required')
    offset=reg['vertical_ground_surface']['rounded_surface_offset_m']
    areas=config['areas']
    if not 1<=len(areas)<=8:raise ValueError('Bounded area count required')
    packed=Path(config['raw_packed']);raw_meta=json.loads((packed/'sources.json').read_text())
    if sha(packed/'sources.npz')!=raw_meta['payload_sha256'] or raw_meta['source_hashes']['cloud']!=sha(Path(config['cloud'])):
        raise ValueError('Raw payload and cloud identity must match')
    if (raw_meta['source_hashes']['registration']!=sha(reg_path) or
        raw_meta['source_hashes']['dtm']!=sha(Path(config['dtm'])) or
        raw_meta['grid_transform']!=list(grid)[:6] or raw_meta['vertical_offset_m']!=offset):
        raise ValueError('Raw payload, terrain and recovered grid identities must match')
    for area in areas:
        x,z,w,h=area['bounds_xzwh']
        if any(type(v) is not int or v%16 for v in (x,z,w,h)) or min(x,z)<0 or min(w,h)<=0 or w*h>1_000_000:
            raise ValueError('Bounded chunk-aligned source areas required')
        if x+w>raw_meta['shape'][1] or z+h>raw_meta['shape'][0]:raise ValueError('Area outside source crop')
    with rasterio.open(config['dtm']) as s:
        if s.transform!=grid or s.crs.to_epsg()!=27700:raise ValueError('Terrain source grid differs')
        dtm=s.read(1,masked=True).astype(np.float32).filled(np.nan)
    osm_path=Path(config['osm']);osm=json.loads(osm_path.read_text());project=Transformer.from_crs(4326,27700,always_xy=True)
    features=[];catalog=[]
    for f in osm['features']:
        tags=f['properties'];g=shape(f['geometry']);kind=None
        if tags.get('building') not in (None,'no') and g.geom_type in ('Polygon','MultiPolygon'):kind='building'
        elif tags.get('roller_coaster')=='track' or tags.get('railway')=='monorail':
            if tags.get('tunnel')=='yes':continue  # No inferred buried ride geometry.
            if g.geom_type in ('LineString','MultiLineString'):kind='ride'
        if kind is None or not g.is_valid:continue
        g=transform(project.transform,g);i=len(catalog);ruin=tags.get('historic')=='ruins' or tags.get('ruins')=='yes' or tags.get('building')=='ruins'
        catalog.append({'id':i,'source_feature_id':f['id'],'kind':kind,'tags':tags,'ruin_openings_protected':ruin})
        features.append((i,g,kind,ruin))
    output.mkdir(parents=True);parts=[[] for _ in areas];classes=[[] for _ in areas];scanned=excluded=0
    inverse=~grid
    with laspy.open(config['cloud']) as reader:
        if not is_bng(reader.header.parse_crs()) or reader.header.point_count>15_000_000:raise ValueError('Bounded BNG cloud required')
        for p in reader.chunk_iterator(500000):
            scanned+=len(p)
            keep=~np.asarray(p.withheld,bool)&~np.asarray(p.synthetic,bool)&~np.isin(p.classification,[7,18])
            keep&=(np.asarray(p.return_number)>=1)&(np.asarray(p.return_number)<=np.asarray(p.number_of_returns))
            excluded+=int((~keep).sum());e,n,z=np.asarray(p.x),np.asarray(p.y),np.asarray(p.z)
            x=inverse.a*e+inverse.b*n+inverse.c;zz=inverse.d*e+inverse.e*n+inverse.f;y=z-offset
            keep&=np.isfinite(x)&np.isfinite(zz)&np.isfinite(y)&(y>=-64)&(y<320)
            for i,area in enumerate(areas):
                x0,z0,w,h=area['bounds_xzwh'];take=keep&(x>=x0)&(x<x0+w)&(zz>=z0)&(zz<z0+h)
                parts[i].append(np.column_stack([x[take]-x0,y[take],zz[take]-z0]));classes[i].append(np.asarray(p.classification)[take])
        if scanned!=reader.header.point_count:raise ValueError('Truncated cloud')
    reports=[];raw=np.load(packed/'sources.npz',allow_pickle=False)
    for area,part,cs in zip(areas,parts,classes):
        name=area['id']
        if not name or not all(c.isalnum() or c in '_-' for c in name):raise ValueError('Safe area identifier required')
        x0,z0,w,h=area['bounds_xzwh'];xyz=np.concatenate(part);cl=np.concatenate(cs)
        if not 1<=len(xyz)<=4_000_000:raise ValueError('Area point budget exceeded')
        bins=np.floor(np.round(xyz,8)).astype(np.int32)
        keys=((bins[:,2]*w+bins[:,0])*384+(bins[:,1]+64)).astype(np.int64);order=np.argsort(keys,kind='stable')
        unique,first,count=np.unique(keys[order],return_index=True,return_counts=True)
        reps=np.add.reduceat(xyz[order],first,axis=0)/count[:,None]
        low=np.minimum.reduceat(cl[order],first);high=np.maximum.reduceat(cl[order],first)
        building_count=np.add.reduceat((cl[order]==6).astype(np.int32),first)
        vegetation_count=np.add.reduceat(np.isin(cl[order],[3,4,5]).astype(np.int32),first)
        cells=unique//384;v=np.column_stack([cells%w,unique%384-64,cells//w]).astype(np.int32)
        contexts=context_grids(features,area['bounds_xzwh'],grid)
        b=contexts['building'][v[:,2],v[:,0]];ride=contexts['ride'][v[:,2],v[:,0]];ruin=contexts['ruin'][v[:,2],v[:,0]]
        terrain=dtm[z0+v[:,2],x0+v[:,0]];elevated=np.isfinite(terrain)&(reps[:,1]+offset-terrain>=2)
        local=local_shape_metrics(reps[elevated]);metrics={k:np.full(len(v),np.nan,np.float32) for k in local}
        for k,a in local.items():metrics[k][elevated]=a
        planar=(metrics['planarity']>=.45)&(metrics['roughness']<=.25)
        linear=(metrics['linearity']>=.8)&(metrics['roughness']<=.25)
        flags=structural_review_flags(building_count,vegetation_count,count,metrics,b,ride)
        review=flags['vegetation_structure_conflict']&elevated
        irregular=flags['irregular_structure_class']&elevated
        protected=set(zip(*np.where(contexts['ruin'])[::-1]));empty=np.zeros(len(v),bool)
        proposals=propose_structural_links(v,reps,b,metrics,planar_anchors=(building_count/count>=.8)&planar&~ruin,linear_anchors=empty,protected_columns=protected)
        proposals+=propose_structural_links(v,reps,ride,metrics,planar_anchors=empty,linear_anchors=linear&~ruin,protected_columns=protected)
        counts=collections.Counter(tuple(p['voxel']) for p in proposals);proposals=[p for p in proposals if counts[tuple(p['voxel'])]==1]
        proposals=[p for p in proposals if np.isfinite(dtm[z0+p['voxel'][2],x0+p['voxel'][0]]) and
                   p['voxel'][1]+.5+offset-dtm[z0+p['voxel'][2],x0+p['voxel'][0]]>=2]
        colours=np.full(len(v),colour('yellow'),np.uint8)
        for code,c in {1:'light_gray',2:'gray',3:'lime',4:'green',5:'green',6:'white',9:'blue',17:'orange'}.items():colours[low==code]=colour(c)
        colours[low!=high]=colour('magenta');colours[review]=colour('yellow')
        added=np.array([p['voxel'] for p in proposals],np.int32).reshape(-1,3)
        palette=np.array([colour('cyan' if p['method'].startswith('planar') else 'orange') for p in proposals],np.uint8)
        allv=np.concatenate([v,added]);pc=np.concatenate([colours,palette]);cid=(allv[:,2]//16)*(w//16)+allv[:,0]//16;sort=np.argsort(cid,kind='stable')
        folder=output/name;folder.mkdir();np.savez_compressed(folder/'sources.npz',rgb=raw['rgb'][z0:z0+h,x0:x0+w],dtm_y=raw['dtm_y'][z0:z0+h,x0:x0+w],point_chunk=cid[sort].astype(np.int32),point_x=(allv[sort,0]%16).astype(np.uint8),point_z=(allv[sort,2]%16).astype(np.uint8),point_y=allv[sort,1].astype(np.int16),point_colour=pc[sort])
        feature_stats=[]
        for ident in np.unique(np.concatenate([b[b>=0],ride[ride>=0]])):
            take=((b==ident)|(ride==ident))&elevated
            feature_stats.append({'feature':catalog[int(ident)],'elevated_observed_voxels':int(take.sum()),'vegetation_majority_voxels':int(np.count_nonzero(take&(vegetation_count/count>=.5))),'structure_shape_review_voxels':int(np.count_nonzero(take&review))})
        for p in proposals:
            xx,yy,zz=p['voxel'];p['source_grid_voxel']=[x0+xx,yy,z0+zz];p['source_feature']=catalog[p['feature_id']]
        report={'area':area,'observed_points':len(xyz),'observed_voxels':len(v),'elevated_voxels':int(elevated.sum()),'vegetation_structure_review_voxels':int(review.sum()),'irregular_structure_class_review_voxels':int(irregular.sum()),'protected_ruin_columns':len(protected),'gap_review_candidates':len(proposals),'gap_methods':dict(collections.Counter(p['method'] for p in proposals)),'features':feature_stats,'proposals':proposals,'model_inference':False,'geometry_inference':True,'production_blocks_changed':0}
        (folder/'audit.json').write_text(json.dumps(report,indent=2));np.savez_compressed(folder/'shape-context.npz',voxels=v,measured_centroids=reps,source_return_counts=count,source_building_counts=building_count,source_vegetation_counts=vegetation_count,building_feature_ids=b,ride_feature_ids=ride,protected_ruin=ruin,structure_review=review,irregular_structure_review=irregular,**metrics)
        metadata={'shape':[h,w],'model_inference':False,'geometry_inference':True,'payload_sha256':sha(folder/'sources.npz'),'evidence_policy':'Yellow: unresolved vegetation/structure shape conflict. Cyan/orange: inferred short gap candidates. All original occupied voxels retained. No semantic ground truth or accepted repairs.'};(folder/'sources.json').write_text(json.dumps(metadata,indent=2))
        (folder/'layout.json').write_text(json.dumps({'name':'Alton Towers - Structure Context REVIEW','spawn_xyz':[2336,160,-40],'views':[{'title':name+' - STRUCTURE REVIEW','role':'rgb','height_role':'dtm_y','points':True,'x_offset':area['preview_offset_xz'][0],'z_offset':area['preview_offset_xz'][1]}]},indent=2))
        reports.append({k:val for k,val in report.items() if k not in ('features','proposals')});print(json.dumps(reports[-1]),flush=True)
    raw.close()
    summary={'schema':'structural-context-audit-v1','source_hashes':{k:sha(Path(config[k])) for k in ('cloud','dtm','osm','registration')},'source_survey_lineage':'Same EA survey as raw atlas; descriptors/context do not add independent votes','raw_points_scanned':scanned,'excluded_flags_noise_metadata':excluded,'areas':reports,'osm_transform_accuracy_m':project.accuracy,'ride_search_corridor_m':4,'corridor_policy':'Context search radius, not measured track width or a structure volume','screenshots_policy':'Camera coordinates locate review areas only. Marker voxels are not recovered as labels.','model_trained':False,'production_blocks_changed':0}
    (output/'report.json').write_text(json.dumps(summary,indent=2));(output/'config.json').write_text(json.dumps(config,indent=2));return summary


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--config',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();audit(json.loads(a.config.read_text()),a.output)

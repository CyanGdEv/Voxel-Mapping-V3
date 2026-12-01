"""Fit measured wall/angled-face patches separately from roof-dominated returns.

Mapped edges define search context only; actual planes come from measured 3-D
returns. No facade extrusion, invented openings or propagation from new fills.
"""
import argparse
import collections
import json
from pathlib import Path

import numpy as np

from voxel_mapper.lidar_shells import fit_surface_planes,triangulated_surface_gaps,potential_surface_openings
from voxel_mapper.public_evidence import sha
from voxel_mapper.raw_preview import colour


def vertical_support(points,tangent,origin):
    u=(points[:,[0,2]]-origin)@tangent;bins=np.floor(u).astype(int)
    return [int(b)for b in np.unique(bins)if np.ptp(points[bins==b,1])>=1.5]


def facade_voxel_clearance(rows,terrain,offset,*,minimum_height_m=2.5):
    """Keep whole added blocks above the door zone, not only plane samples."""
    result=[];h,w=terrain.shape
    for row in rows:
        x,y,z=row['voxel']
        if not 0<=x<w or not 0<=z<h:raise ValueError('Facade voxel outside terrain grid')
        ground=float(terrain[z,x])
        if np.isfinite(ground)and y+offset-ground>=minimum_height_m:result.append(row)
    return result


def heritage_review_features(features, *, distance_m=8):
    """Flag untagged neighbours of ruins for review, without declaring them ruins."""
    if not 0<=distance_m<=20:raise ValueError('Bounded heritage review distance required')
    ruins=[g for info,g in features if info['ruin']]
    return {info['id']for info,g in features if info['tags'].get('historic')not in(None,'no')or any(g.distance(ruin)<=distance_m for ruin in ruins)}


def cache_facade_returns(raw,meta,geometries,terrain,cap,output):
    """One-hop measured context; source classes remain observations, not labels."""
    import laspy
    from affine import Affine
    from rasterio.features import rasterize
    from shapely.geometry import mapping
    tf=Affine(*meta['grid_transform']);h,w=meta['shape'];offset=meta['vertical_offset_m']
    # Boundary buffers only limit acquisition; actual faces use fitted points.
    bands=rasterize([(mapping(g.boundary.buffer(1.5)),1)for g in geometries],out_shape=(h,w),transform=tf,all_touched=True,dtype='uint8').astype(bool)
    cloud=Path(meta['cloud_path'])
    if sha(cloud)!=meta['source_hashes']['cloud']:raise ValueError('Facade cloud identity differs')
    observations=[];classes=[];scanned=0
    with laspy.open(cloud)as reader:
        for points in reader.chunk_iterator(500000):
            scanned+=len(points)
            keep=~np.asarray(points.withheld,bool)&~np.asarray(points.synthetic,bool)&~np.isin(points.classification,[7,18])
            keep&=(np.asarray(points.return_number)>=1)&(np.asarray(points.return_number)<=np.asarray(points.number_of_returns))
            x,z=(~tf)*(np.asarray(points.x),np.asarray(points.y));y=np.asarray(points.z)-offset
            valid=(x>=0)&(x<w)&(z>=0)&(z<h)&(y>=-64)&(y<320)&keep
            indices=np.flatnonzero(valid);xx=x[indices].astype(int);zz=z[indices].astype(int)
            take=bands[zz,xx]&(y[indices]+offset>terrain[zz,xx]+1)&(y[indices]+offset<cap[zz,xx]-1)
            indices=indices[take]
            observations.append(np.column_stack([x[indices],y[indices],z[indices]]));classes.append(np.asarray(points.classification)[indices])
        if scanned!=reader.header.point_count:raise ValueError('Truncated facade cloud')
    xyz=np.concatenate(observations);classification=np.concatenate(classes);v=np.floor(np.round(xyz,8)).astype(int)
    key=(v[:,2].astype(np.int64)*w+v[:,0])*384+v[:,1]+64;order=np.argsort(key,kind='stable');_,first,count=np.unique(key[order],return_index=True,return_counts=True)
    centres=np.add.reduceat(xyz[order],first,axis=0)/count[:,None]
    source_class6=np.add.reduceat((classification[order]==6).astype(int),first)
    np.savez_compressed(output/'measured-facade-context.npz',centroids=centres,voxels=v[order[first]],return_count=count,class6_count=source_class6)
    return centres,{'raw_points_scanned':scanned,'facade_context_returns':len(xyz),'facade_context_voxels':len(centres),'context_sha256':sha(output/'measured-facade-context.npz')}


def run(raw,roof_audit,roof_native,dtm,dsm,osm,cloud,output):
    import rasterio
    from affine import Affine
    from pyproj import Transformer
    from rasterio.features import rasterize
    from scipy.spatial import cKDTree
    from scipy.ndimage import maximum_filter
    from shapely.geometry import shape,mapping,box,Polygon
    from shapely.ops import transform
    if output.exists():raise ValueError('Fresh facade audit output required')
    meta=json.loads((raw/'sources.json').read_text());prior=json.loads((roof_audit/'report.json').read_text());native=json.loads(roof_native.read_text())
    if sha(raw/'sources.npz')!=meta['payload_sha256'] or meta['model_inference'] is not False:raise ValueError('Measured raw payload required')
    if sha(roof_audit/'measured-building-anchors.npz')!=prior['measured_anchors_sha256']:raise ValueError('Measured anchor cache identity differs')
    for key,path in [('dtm',dtm),('dsm',dsm),('osm',osm)]:
        if sha(path)!=prior['source_hashes'][key]:raise ValueError('Registered facade source differs: '+key)
    if native['source_payload_sha256']!=meta['payload_sha256']:raise ValueError('Roof baseline source differs')
    tf=Affine(*meta['grid_transform']);h,w=meta['shape'];offset=meta['vertical_offset_m']
    if (tf.a,tf.b,tf.d,tf.e)!=(1,0,0,-1):raise ValueError('Native metre grid required')
    data=np.load(roof_audit/'measured-building-anchors.npz');p=data['centroids'];tree=cKDTree(p[:,[0,2]])
    rasters=[]
    for path in [dtm,dsm]:
        with rasterio.open(path)as f:
            if f.transform!=tf or f.shape!=(h,w)or f.crs.to_string()!=meta['crs']:raise ValueError('Exact facade grid required')
            rasters.append(f.read(1,masked=True).filled(np.nan))
    terrain,surface=rasters;cap=maximum_filter(np.where(np.isfinite(surface),surface,-np.inf),size=3)
    catalog={f['source_feature']:f for f in json.loads((roof_audit/'features.json').read_text())if f['source_feature']is not None}
    proj=Transformer.from_crs(4326,meta['crs'],always_xy=True);extent=box(*rasterio.transform.array_bounds(h,w,tf));features=[];protected_shapes=[];world_geometries=[]
    for item in json.loads(osm.read_text())['features']:
        if item['id']not in catalog:continue
        g=transform(proj.transform,shape(item['geometry']))
        if not g.intersects(extent):continue
        info=catalog[item['id']];local=transform(lambda e,n:(np.asarray(e)-tf.c,tf.f-np.asarray(n)),g)
        features.append((info,local))
        if not info['ruin']:world_geometries.append(g)
        polys=[g]if g.geom_type=='Polygon'else g.geoms
        if info['ruin']:protected_shapes.append((mapping(g),1))
        for poly in polys:
            for ring in poly.interiors:protected_shapes.append((mapping(Polygon(ring)),1))
    heritage_review_ids=heritage_review_features(features)
    protect=rasterize(protected_shapes,out_shape=(h,w),transform=tf,dtype='uint8').astype(bool)if protected_shapes else np.zeros((h,w),bool)
    protected=set(zip(*np.where(protect)[::-1]));arrays=dict(np.load(raw/'sources.npz',allow_pickle=False));cid=arrays['point_chunk'].astype(np.int64)
    v=np.column_stack([cid%(w//16)*16+arrays['point_x'],arrays['point_y'],cid//(w//16)*16+arrays['point_z']])
    occupied={tuple(x)for x in v};occupied.update(tuple(x['voxel'])for x in native['edits'])
    proposals=[];faces=[];excluded=collections.Counter();output.mkdir(parents=True)
    context_meta=dict(meta,cloud_path=str(cloud))
    context,context_report=cache_facade_returns(raw,context_meta,world_geometries,terrain,cap,output)
    context_tree=cKDTree(context[:,[0,2]])
    source_voxel_colours={tuple(vv):int(cc)for vv,cc in zip(v,arrays['point_colour'])}
    from voxel_mapper.raw_preview import BLOCKS
    for info,g in features:
        if info['id']in heritage_review_ids:
            excluded['historic_or_near_ruin_requires_review']+=1;continue
        if info['tags'].get('building')in ('roof','carport','canopy')or info['tags'].get('amenity')=='shelter':
            excluded['open_shelter']+=1;continue
        for part,poly in enumerate([g]if g.geom_type=='Polygon'else g.geoms):
            coords=np.array(poly.exterior.coords)
            for edge,(a,b)in enumerate(zip(coords[:-1],coords[1:])):
                length=float(np.linalg.norm(b-a))
                if length<3:continue
                tangent=(b-a)/length;expected=np.array([-tangent[1],tangent[0]])
                indices=np.array(tree.query_ball_point((a+b)/2,length/2+2),int);q=p[indices]
                delta=q[:,[0,2]]-a;u=delta@tangent;distance=delta@expected
                take=(u>=0)&(u<=length)&(abs(distance)<=1.5);indices=indices[take];q=p[indices]
                vv=np.floor(q).astype(int);roofcap=cap[vv[:,2],vv[:,0]]
                below=(q[:,1]+offset<roofcap-1)&(q[:,1]+offset>terrain[vv[:,2],vv[:,0]]+1)
                q=q[below];row={'feature_id':info['id'],'source_feature':info['source_feature'],'name':info['tags'].get('name'),'part':part,'edge':edge,'length_m':length,'below_roof_anchors':len(q),'status':'insufficient_vertical_support','planes':[],'voxel_clearance_withheld':0}
                faces.append(row)
                # Pure class-6 samples anchor the building identity. Add only
                # actual below-roof context observations in this fixed edge band.
                seed_indices=np.array(tree.query_ball_point((a+b)/2,length/2+2),int)
                seeds=p[seed_indices];delta=seeds[:,[0,2]]-a;along=delta@tangent;across=delta@expected
                seeds=seeds[(along>=0)&(along<=length)&(abs(across)<=1.5)]
                if len(seeds)<4:continue
                ci=np.array(context_tree.query_ball_point((a+b)/2,length/2+2),int);local_context=context[ci]
                d=local_context[:,[0,2]]-a;along=d@tangent;across=d@expected
                local_context=local_context[(along>=0)&(along<=length)&(abs(across)<=1.5)]
                if len(local_context)<12:continue
                combined=np.concatenate([seeds,local_context]);vv=np.floor(np.round(combined,8)).astype(int)
                _,unique=np.unique(vv,axis=0,return_index=True);q=combined[np.sort(unique)]
                bins=vertical_support(local_context,tangent,a);row['vertical_bins_before_fit']=len(bins)
                if len(bins)<2 or max(bins)-min(bins)<2:continue
                def normal_filter(normal):
                    hz=normal[[0,2]];size=np.linalg.norm(hz)
                    return abs(normal[1])<=.8 and size>.1 and abs(hz@expected)/size>=np.cos(np.deg2rad(25))
                # Run the vertical and oblique searches separately; a dense
                # sloping roof edge must not consume sparse vertical wall evidence.
                vertical=lambda n:abs(n[1])<=.25 and normal_filter(n)
                oblique=lambda n:.25<abs(n[1])<=.8 and normal_filter(n)
                fits=fit_surface_planes(q,seed=41+info['id']*101+edge,minimum_support=12,max_planes=4,normal_filter=vertical)
                fits+=fit_surface_planes(q,seed=43+info['id']*101+edge,minimum_support=12,max_planes=4,normal_filter=oblique)
                row['status']='no_coherent_facade_plane'
                for plane in fits:
                    anchors=q[plane['indices']];bins=vertical_support(anchors,tangent,a)
                    pure_seeds=seeds[np.abs((seeds-plane['centre'])@plane['normal'])<=.2]
                    if len(pure_seeds)<4 or np.ptp((pure_seeds[:,[0,2]]-a)@tangent)<2:continue
                    if len(bins)<2 or max(bins)-min(bins)<2:continue
                    axes,openings=potential_surface_openings(anchors,plane)
                    seed_tree=cKDTree(pure_seeds)
                    def allowed(point,is_roof):
                        x,y,z=np.floor(point).astype(int)
                        if not 0<=x<w or not 0<=z<h or protect[z,x]or tuple(np.floor(point[axes]).astype(int))in openings:return False
                        along=(point[[0,2]]-a)@tangent;across=abs((point[[0,2]]-a)@expected)
                        if not 0<=along<=length or across>1.5:return False
                        dt=terrain[z,x];ds=cap[z,x]
                        return np.isfinite(dt)and np.isfinite(ds)and point[1]+offset-dt>=2.5 and point[1]+offset<=ds-.25 and seed_tree.query(point)[0]<=4
                    result=triangulated_surface_gaps(anchors,plane,occupied=occupied,allowed=allowed,protected=protected,
                        max_edge_m=4,max_reach_m=1.75,close_quantization_cracks=True,surface_kind='wall')
                    before_clearance=len(result);result=facade_voxel_clearance(result,terrain,offset)
                    row['voxel_clearance_withheld']+=before_clearance-len(result)
                    record={'anchor_count':len(anchors),'vertical_bins':len(bins),'centre':plane['centre'].tolist(),'normal':plane['normal'].tolist(),'rmse_m':plane['rmse_m'],'potential_opening_cells_withheld':len(openings),'candidate_voxels':len(result),'pure_class6_seeds':len(pure_seeds),'tilt_from_vertical_degrees':float(np.degrees(np.arcsin(abs(plane['normal'][1]))))}
                    row['planes'].append(record)
                    for candidate in result:
                        candidate['anchor_expected_blocks']=['minecraft:'+BLOCKS[source_voxel_colours[tuple(np.floor(np.round(xyz,8)).astype(int))]]for xyz in candidate['anchor_xyz']]
                        candidate['plane_seed_xyz']=pure_seeds[:min(len(pure_seeds),16)].tolist()
                        candidate.update(feature_id=info['id'],source_feature=info['source_feature'],part=part,edge=edge,plane_centre=plane['centre'].tolist(),plane_normal=plane['normal'].tolist(),anchor_count=len(anchors),potential_openings_policy='Rectangular enclosed voids >=2 cells and lower 2.5m door zone withheld; smaller/unseen openings remain uncertain.')
                    proposals.extend(result);row['status']='candidate_facade'if result else 'no_supported_empty_face'
    count=collections.Counter(tuple(x['voxel'])for x in proposals);proposals=[x for x in proposals if count[tuple(x['voxel'])]==1]
    (output/'proposals.json').write_text(json.dumps(proposals,indent=2)+'\n');(output/'faces.json').write_text(json.dumps(faces,indent=2)+'\n')
    report={'schema':'park-facade-audit-v1','source_shape_hw':[h,w],'source_frame':prior['source_frame'],
        'source_hashes':dict(prior['source_hashes'],raw=meta['payload_sha256'],roof_native_report=sha(roof_native),measured_cache=sha(roof_audit/'measured-building-anchors.npz')),
        'baseline_world_sha256':native['output_sha256'],'mapped_footprints_audited':len(features),'edges_audited':len(faces),'edges_with_vertical_support':sum(len(x['planes'])>0 for x in faces),
        'faces_with_candidates':sum(any(p['candidate_voxels']for p in x['planes'])for x in faces),'candidate_voxels':len(proposals),'wall_fill_voxels':len(proposals),
        'candidate_building_footprints':len({x['feature_id']for x in proposals}),'near_vertical_candidate_voxels':sum(abs(x['plane_normal'][1])<=.25 for x in proposals),'oblique_candidate_voxels':sum(abs(x['plane_normal'][1])>.25 for x in proposals),'duplicate_proposal_occurrences_withheld':sum(c for c in count.values()if c>1),
        'potential_opening_cells_withheld':sum(p['potential_opening_cells_withheld']for f in faces for p in f['planes']),'voxel_clearance_proposal_occurrences_withheld':sum(f['voxel_clearance_withheld']for f in faces),
        'excluded_buildings':dict(excluded),'ruin_adjacency_review_distance_m':8,'heritage_review_feature_ids':sorted(heritage_review_ids),'earlier_unaccepted_roof_blocks_flagged_for_heritage_review':sum(x['feature_id']in heritage_review_ids for x in native['edits']),'protected_columns':len(protected),'proposals_sha256':sha(output/'proposals.json'),'context_report':context_report,
        'model_inference':False,'geometry_inference':True,'production_repair':False,
        'limitations':['Measured-anchor facade inference, not reviewed wall geometry or material labels.','Lower 2.5m door zone, mapped ruins/courtyards and potential rectangular openings withheld; unrecorded/small windows can remain ambiguous.','No full missing wall extrusion or growth from new points. Multiple fitted planes retain observed angles.','Source building classes can contain foliage errors. No building model trained or promoted.','Cloud, DTM and DSM share the 2022 survey; OSM context has a different date, not independent as-built proof.']}
    (output/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2));return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['raw','roof-audit','roof-native','dtm','dsm','osm','cloud','output']:parser.add_argument('--'+name,type=Path,required=True)
    a=parser.parse_args();run(a.raw,a.roof_audit,a.roof_native,a.dtm,a.dsm,a.osm,a.cloud,a.output)

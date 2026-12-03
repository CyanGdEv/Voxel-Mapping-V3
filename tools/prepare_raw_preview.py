"""Pack all available aligned source layers for a separate raw Bedrock atlas."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import zipfile

import numpy as np
from affine import Affine
from PIL import Image
import rasterio
from rasterio.features import rasterize
from rasterio.warp import reproject,Resampling
from pyproj import Transformer
from shapely.geometry import shape,mapping
from shapely.ops import transform as transform_geom

from voxel_mapper.raw_preview import (BLOCKS,colour,rgb_indices,height_indices,
    unique_return_voxels,merge_reviewed,STONE,GRASS,DIRT,GRAVEL,BRICK,PAVING)
from voxel_mapper.recover_paving_georef import load_reference_mosaic
from voxel_mapper.point_cloud import is_bng


def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def prepare(config,output):
    import laspy
    if output.exists():raise ValueError('Use a fresh output directory')
    files={k:Path(v) for k,v in config.items()}
    reg=json.loads(files['registration'].read_text());grid=Affine(*reg['world_grid_edge_to_bng_affine'])
    offset=reg['vertical_ground_surface']['rounded_surface_offset_m']
    meta=json.loads(files['lidar_metadata'].read_text())
    if meta['vertical_datum']!=reg['vertical_ground_surface']['datum'] or meta['horizontal_crs']!=reg['horizontal_crs']:
        raise ValueError('Horizontal/vertical source reference differs')
    if reg['horizontal_crs']!='EPSG:27700' or grid.a!=1 or grid.e!=-1 or grid.b or grid.d:
        raise ValueError('Aligned native 1m BNG display required')
    arrays={};raster_values={}
    for name in ('dtm','dsm','intensity'):
        with rasterio.open(files[name]) as src:
            if src.crs.to_epsg()!=27700 or src.transform!=grid:raise ValueError('Raster grid differs')
            a=src.read(1,masked=True).filled(np.nan)
            if arrays and a.shape!=arrays['dtm_y'].shape:raise ValueError('Raster extents differ')
            raster_values[name]=a
            if name!='intensity':arrays[name+'_y']=height_indices(a,offset)
    h,w=arrays['dtm_y'].shape
    if w%16 or h%16 or h*w>4_000_000:raise ValueError('Bounded whole-chunk crop required')
    rgb,known,rgb_grid=load_reference_mosaic(files['rgb'])
    if rgb_grid!=grid or known.shape!=(h,w):raise ValueError('RGB grid differs')
    arrays['rgb']=rgb_indices(rgb,known)
    arrays['rgb_known']=known
    # Raw intensity is a brightness display, not a material classifier.
    intensity=raster_values['intensity'];iv=np.isfinite(intensity)
    percentiles=np.percentile(intensity[iv],[2,98])
    b=np.clip((intensity-percentiles[0])/max(1.,percentiles[1]-percentiles[0]),0,1)
    grey=np.array([colour(c) for c in ('black','gray','light_gray','white')],np.uint8)
    arrays['intensity']=np.full((h,w),colour('magenta'),np.uint8)
    arrays['intensity'][iv]=grey[np.minimum(3,(b[iv]*4).astype(int))]
    land=np.zeros((h,w),np.uint8)
    with rasterio.open(files['landcover']) as src:
        reproject(src.read(1),land,src_transform=src.transform,src_crs=src.crs,
                  dst_transform=grid,dst_crs='EPSG:27700',resampling=Resampling.nearest)
    lc={1:'blue',2:'green',4:'cyan',5:'yellow',7:'red',8:'brown',9:'white',10:'light_gray',11:'lime'}
    arrays['landcover']=np.full((h,w),colour('magenta'),np.uint8)
    for code,c in lc.items():arrays['landcover'][land==code]=colour(c)
    # A GIS evidence map, not a set of invented walls/widths/materials.
    features=json.loads(files['gis'].read_text())['features']
    project=Transformer.from_crs(4326,27700,always_xy=True).transform
    roles=['heritage_designation','habitat_context','woodland_context','woodland_polygon',
           'watercourse_centerline','water_polygon','building_footprint','heritage_location']
    role_colours={'heritage_designation':'pink','habitat_context':'lime','woodland_context':'green',
                  'woodland_polygon':'green','watercourse_centerline':'cyan','water_polygon':'blue',
                  'building_footprint':'white','heritage_location':'magenta'}
    arrays['gis']=np.full((h,w),STONE,np.uint8);gis_counts={}
    # Preserve per-source masks for coverage accounting even when display overlaps.
    for sid in sorted({f['properties']['source_id'] for f in features}):
        geometries=[(mapping(transform_geom(project,shape(f['geometry']))),1) for f in features if f['properties']['source_id']==sid]
        mask=rasterize(geometries,out_shape=(h,w),transform=grid,fill=0,dtype='uint8')
        arrays['gis_source_'+sid]=mask
        gis_counts[sid]={'features':len(geometries),'display_cells':int(mask.sum())}
    for role in roles:
        geometries=[(mapping(transform_geom(project,shape(f['geometry']))),colour(role_colours[role]))
                    for f in features if f['properties']['gis_role']==role]
        if geometries:rasterize(geometries,out=arrays['gis'],transform=grid)
    reviewed=np.full((h,w),255,np.uint8);conflict=np.zeros((h,w),bool)
    with zipfile.ZipFile(files['labels']) as z:
        m=json.loads(z.read('manifest.json'))
        for record in m['samples']:
            tf=~grid*Affine(*record['georef']['transform'])
            if not np.allclose([tf.a,tf.b,tf.d,tf.e],[1,0,0,1]) or tf.c%1 or tf.f%1:
                raise ValueError('Reviewed masks must already be on the source grid')
            x,y=int(tf.c),int(tf.f);v=np.asarray(Image.open(io.BytesIO(z.read(record['labels']))))
            if x<0 or y<0 or x+v.shape[1]>w or y+v.shape[0]>h:raise ValueError('Mask outside crop')
            merge_reviewed(reviewed[y:y+v.shape[0],x:x+v.shape[1]],v,conflict[y:y+v.shape[0],x:x+v.shape[1]])
    # The archived pilot has reviewed fine labels on an explicitly recorded grid.
    pilot=np.load(files['pilot'],allow_pickle=False)
    coverage=json.loads(files['pilot_coverage'].read_text())
    # Require the original archive's explicit north-up 1m origin, not a guessed fit.
    tf=~grid*Affine(1,0,coverage['origin_bng'][0],0,-1,coverage['origin_bng'][1])
    if not np.allclose([tf.a,tf.b,tf.d,tf.e],[1,0,0,1]) or tf.c%1 or tf.f%1:
        raise ValueError('Pilot grid differs')
    x,y=int(tf.c),int(tf.f);v=pilot['labels']
    if x<0 or y<0 or x+v.shape[1]>w or y+v.shape[0]>h:raise ValueError('Pilot outside crop')
    # Generic paving and fine paving are compatible; fine labels refine only that class.
    target=reviewed[y:y+v.shape[0],x:x+v.shape[1]]
    fine=np.isin(v,[6,7,8]);incompatible=fine&(target!=255)&(target!=9)&(target!=v)
    conflict[y:y+v.shape[0],x:x+v.shape[1]] |= incompatible
    target[fine&~incompatible]=v[fine&~incompatible]
    reviewed[conflict]=255
    # Archived OSM positives are map symbols only: no path width or water depth.
    osm_counts={}
    for channel,c in [('osm_pedestrian_line','orange'),('osm_water_line','blue'),('osm_building_line','yellow')]:
        index=list(pilot['channel_names']).index(channel)
        mask=pilot['context'][:,:,index]>0
        arrays['gis'][y:y+v.shape[0],x:x+v.shape[1]][mask]=colour(c)
        osm_counts[channel]=int(mask.sum())
    arrays['reviewed']=np.full((h,w),STONE,np.uint8)
    for code,block in {1:GRASS,2:GRASS,3:DIRT,4:DIRT,5:GRAVEL,6:PAVING,7:BRICK,8:colour('gray'),9:colour('light_gray')}.items():
        arrays['reviewed'][reviewed==code]=block
    arrays['reviewed_labels']=reviewed
    if sha(files['cloud'])!=meta['classified_cloud']['sha256']:raise ValueError('Raw cloud hash mismatch')
    xs=[];ys=[];zs=[];cs=[];scanned=excluded=0
    inverse=~grid
    with laspy.open(files['cloud']) as reader:
        if not is_bng(reader.header.parse_crs()) or reader.header.point_count>15_000_000:raise ValueError('Bounded BNG cloud required')
        for p in reader.chunk_iterator(500000):
            scanned+=len(p)
            keep=~np.asarray(p.withheld,dtype=bool)&~np.asarray(p.synthetic,dtype=bool)&~np.isin(p.classification,[7,18])
            keep &= (np.asarray(p.return_number)>=1)&(np.asarray(p.return_number)<=np.asarray(p.number_of_returns))
            excluded+=int((~keep).sum())
            e,n=np.asarray(p.x)[keep],np.asarray(p.y)[keep]
            xs.append(inverse.a*e+inverse.b*n+inverse.c);zs.append(inverse.d*e+inverse.e*n+inverse.f)
            ys.append(np.asarray(p.z)[keep]-offset);cs.append(np.asarray(p.classification)[keep])
    keys,colours,conflicts=unique_return_voxels(*[np.concatenate(a) for a in (xs,ys,zs,cs)],w,h)
    # Sort once by source chunk to permit streaming native chunk writes.
    cell=keys//384;px=cell%w;pz=cell//w;py=keys%384-64
    chunk_id=(pz//16)*(w//16)+px//16
    order=np.argsort(chunk_id,kind='stable')
    arrays.update(point_chunk=chunk_id[order].astype(np.int32),point_x=(px[order]%16).astype(np.uint8),
        point_z=(pz[order]%16).astype(np.uint8),point_y=py[order].astype(np.int16),point_colour=colours[order])
    report={'schema':'untrained-source-atlas-v1','crs':'EPSG:27700','grid_transform':list(grid)[:6],
        'shape':[h,w],'vertical_offset_m':offset,'blocks':BLOCKS,'source_hashes':{k:sha(v) for k,v in files.items()},
        'rgb_known_cells':int(known.sum()),'dtm_known_cells':int(np.isfinite(raster_values['dtm']).sum()),
        'dsm_known_cells':int(np.isfinite(raster_values['dsm']).sum()),'intensity_known_cells':int(iv.sum()),
        'landcover_known_cells':int(np.isin(land,list(lc)).sum()),
        'intensity_display_p02_p98':percentiles.tolist(),'raw_points_scanned':scanned,'raw_points_excluded_flags_noise_metadata':excluded,
        'unique_return_voxels':len(keys),'conflicting_class_voxels':conflicts,'gis_sources':gis_counts,
        'reviewed_label_cells':{str(k):int(np.count_nonzero(reviewed==k)) for k in np.unique(reviewed) if k!=255},
        'label_conflicts_ignored':int(conflict.sum()),'archived_osm_positive_cells':osm_counts,
        'model_inference':False,'soil_survey_available':False,
        'policy':'Display colours only. Neutral one-block terrain skin, no inferred subsoil, walls, water depth, branches or hole filling. Satellite/GIS remain contextual maps. RGB licensing scope is user-supplied/unknown.'}
    output.mkdir(parents=True)
    np.savez_compressed(output/'sources.npz',**arrays)
    report['payload_sha256']=sha(output/'sources.npz')
    (output/'sources.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--config',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();print(json.dumps(prepare(json.loads(a.config.read_text()),a.output),indent=2))

"""Prepare an explicitly styled ground-only park preview, with source provenance."""
import argparse
import json
from pathlib import Path

import numpy as np

from voxel_mapper.ground_preview import BLOCKS,INDEX,REVIEWED,path_style,water_multipolygons
from voxel_mapper.public_evidence import sha
from voxel_mapper.raw_preview import height_indices


def prepare(raw,dtm,osm,os_polygons,landcover,output,*,osm_raw=None):
    import rasterio
    from affine import Affine
    from rasterio.features import rasterize
    from rasterio.warp import reproject,Resampling
    from pyproj import Transformer
    from shapely.geometry import shape,mapping,box
    from shapely.ops import transform
    from scipy.ndimage import binary_dilation
    if output.exists():raise ValueError('Fresh ground preview directory required')
    meta=json.loads((raw/'sources.json').read_text());tf=Affine(*meta['grid_transform']);h,w=meta['shape']
    if sha(raw/'sources.npz')!=meta['payload_sha256']or sha(dtm)!=meta['source_hashes']['dtm']:raise ValueError('Ground source identity differs')
    with rasterio.open(dtm)as f:
        if f.transform!=tf or f.crs.to_string()!=meta['crs']or f.shape!=(h,w):raise ValueError('Exact terrain grid required')
        terrain=f.read(1,masked=True).astype(float).filled(np.nan)
    raw_arrays=np.load(raw/'sources.npz',allow_pickle=False);labels=raw_arrays['reviewed_labels'];valid=np.isfinite(terrain)
    top=height_indices(terrain,meta['vertical_offset_m']);materials=np.full((h,w),INDEX['grass_block'],np.uint8)
    provenance=np.zeros((h,w),np.uint8)  # 0 unknown/background visualization, not a label.
    lc=np.zeros((h,w),np.uint8)
    with rasterio.open(landcover)as f:
        reproject(f.read(1),lc,src_transform=f.transform,src_crs=f.crs,dst_transform=tf,dst_crs=meta['crs'],resampling=Resampling.nearest)
    # Provider land cover is a broad display style, never fine ground truth.
    for codes,block in [([10,20],'coarse_dirt'),([30,40,100],'grass_block'),([60],'dirt')]:
        take=np.isin(lc,codes)&valid;materials[take]=INDEX[block];provenance[take]=1
    project=Transformer.from_crs(4326,meta['crs'],always_xy=True).transform;extent=box(*rasterio.transform.array_bounds(h,w,tf))
    def projected(feature,geographic=True):
        g=shape(feature['geometry'])
        if geographic:g=transform(project,g)
        return g if g.is_valid and g.intersects(extent)else None
    osm_features=json.loads(osm.read_text())['features'];older=json.loads(os_polygons.read_text())['features']
    relation_features=[];relation_withheld=[];osm_snapshot_date=None
    if osm_raw is not None:
        raw_osm=json.loads(osm_raw.read_text())
        if raw_osm.get('remark'):raise ValueError('Incomplete Overpass snapshot')
        relation_features,relation_withheld=water_multipolygons(raw_osm['elements'])
        osm_snapshot_date=raw_osm.get('osm3s',{}).get('timestamp_osm_base')
        existing_ids={f['id'] for f in osm_features}
        osm_features.extend(f for f in relation_features if f['id']not in existing_ids)
    woods=[];water=[];current_water=[];path_rows=[]
    for f in osm_features:
        tags=f['properties'];g=projected(f)
        if g is None:continue
        if g.geom_type in('Polygon','MultiPolygon'):
            if tags.get('natural')=='wood'or tags.get('landuse')=='forest':woods.append(g)
            if (tags.get('natural')=='water'or tags.get('waterway')=='riverbank'or tags.get('landuse')=='reservoir')and tags.get('tunnel')!='yes':
                water.append((g,'OSM:'+f['id']));current_water.append(g)
    older_water_skipped=0;historical_water_withheld=[]
    for f in older:
        g=projected(f)
        if g is None:continue
        role=f['properties']['gis_role']
        if role=='woodland_polygon':woods.append(g)
        if role=='water_polygon':
            overlaps_current=any(g.intersects(current.buffer(2))for current in current_water)
            if overlaps_current:older_water_skipped+=1
            historical_water_withheld.append({'source':'OS:'+str(f['properties'].get('objectid')),
                'reason':'Historical context cannot establish present-day water',
                'overlaps_current_mapping':overlaps_current})
            # Always keep historical-only water out of current block placement.
            # A flat DTM or absence from newer OSM cannot confirm water. Current
            # relations supply their own boundaries and retain dry inner rings.
    if woods:
        mask=rasterize([(mapping(g),1)for g in woods],out_shape=(h,w),transform=tf,dtype='uint8').astype(bool)&valid
        materials[mask]=INDEX['coarse_dirt'];provenance[mask]=2
    # Polygons preserve mapped plaza outlines. Lines use published or clearly
    # recorded nominal widths, maintaining connections beneath tree cover.
    styled=[]
    for f in osm_features:
        style=path_style(f['properties']);g=projected(f)
        if style is None or g is None:continue
        area=g.geom_type in('Polygon','MultiPolygon')and f['properties'].get('area')=='yes'
        if not area:
            if g.geom_type=='Polygon':g=g.exterior
            if g.geom_type not in('LineString','MultiLineString'):continue
            g=g.buffer(style['width_m']/2,cap_style=1,join_style=1)
        rank=2 if area else 1 if style['width_source']=='published'else 0
        styled.append((rank,f,g,style,area))
    for rank,f,g,style,area in sorted(styled,key=lambda row:(row[0],row[1]['id'])):
        mask=rasterize([(mapping(g),1)],out_shape=(h,w),transform=tf,dtype='uint8').astype(bool)&valid
        materials[mask]=INDEX[style['block']];provenance[mask]=5 if area else 4 if style['width_source']=='published'else 3
        path_rows.append(dict(style,source_feature=f['id'],polygon_area=area,raster_cells=int(mask.sum())))
    water_rows=[];water_mask=np.zeros((h,w),bool)
    for g,sid in water:
        mask=rasterize([(mapping(g),1)],out_shape=(h,w),transform=tf,dtype='uint8').astype(bool)&valid
        if not mask.any():continue
        # Preserve directly reviewed ground against conflicting contextual maps.
        conflict=mask&np.isin(labels,list(REVIEWED));mask&=~conflict
        if not mask.any():continue
        values=terrain[mask];p10,p90=np.percentile(values,[10,90]);q=np.rint(values).astype(int);unique,counts=np.unique(q,return_counts=True);mode=int(unique[np.argmax(counts)]);dominance=float(counts.max()/len(q))
        flat=(p90-p10<=1.)or dominance>=.5
        proxy=mode-int(meta['vertical_offset_m'])-1
        border=binary_dilation(mask,structure=np.array([[0,1,0],[1,1,1],[0,1,0]],bool))&~mask&valid
        # A conservative preview surface stays below neighbouring land blocks,
        # avoiding a guessed raised lake surface overflowing mapped shorelines.
        original_mask=mask.copy();geometry_conflict=False
        if flat and border.any():
            shore=int(top[border].min())
            if proxy-shore>1:flat=False;geometry_conflict=True
            else:proxy=min(proxy,shore)
        if flat and int(top[mask].min())<proxy-1:
            flat=False;geometry_conflict=True
        if flat:
            # Do not cut high banks into a guessed water plane. A rasterized
            # historical shoreline may include terrain that is no longer water.
            mask&=top<=proxy+1
            top[mask]=proxy;mode_name='flat_DTM_shore_capped_proxy'
        else:
            # Sloping/uncertain channels retain measured DTM steps; no deep
            # guessed basin is carved to make a single water level fit.
            mode_name='DTM_draped_boundary_conflict_proxy'if geometry_conflict else 'DTM_draped_channel_proxy'
        materials[mask]=INDEX['water'];provenance[mask]=7;water_mask|=mask
        water_rows.append({'source':sid,'cells':int(mask.sum()),'reviewed_ground_conflicts_withheld':int(conflict.sum()),'surface_style':mode_name,'DTM_p10_p90_m':[float(p10),float(p90)],'modal_DTM_support_fraction':dominance,'display_water_bottom_y':proxy if flat else None,'high_bank_cells_withheld':int(np.count_nonzero(original_mask&~mask)),'bathymetry_known':False})
    for code,block in REVIEWED.items():
        take=(labels==code)&valid;materials[take]=INDEX[block];provenance[take]=6
    materials[~valid]=0
    base_y=max(-64,int(top[valid].min())-4)
    if np.any(top[valid]<base_y):raise ValueError('Preview water/terrain below native floor')
    # Spawn on a reviewed paving cell, retaining the raw-view translation.
    zz,xx=np.where(np.isin(labels,[6,7,9])&valid)
    if not len(xx):zz,xx=np.where(valid&(materials!=INDEX['water']))
    if not len(xx):zz,xx=np.where(valid)
    i=int(np.argmin((xx-min(600,w-1))**2+(zz-min(420,h-1))**2));sx,sz=int(xx[i]),int(zz[i]);spawn=[2304+sx,int(top[sz,sx])+4,sz]
    output.mkdir(parents=True)
    arrays={'ground':materials,'dtm_y':top,'measured_terrain_y':height_indices(terrain,meta['vertical_offset_m']),'style_provenance':provenance,'accepted_ground_labels':labels,
        'point_chunk':np.empty(0,np.int32),'point_x':np.empty(0,np.uint8),'point_z':np.empty(0,np.uint8),'point_y':np.empty(0,np.int16),'point_colour':np.empty(0,np.uint8)}
    np.savez_compressed(output/'sources.npz',**arrays)
    profile={'base_y':base_y,'support_block':'stone','support_policy':'Artificial solid preview backing only; no measured geology, soil depth or lake-bed depth.'}
    report={'schema':'ground-only-natural-preview-v1','shape':[h,w],'crs':meta['crs'],'grid_transform':meta['grid_transform'],'vertical_offset_m':meta['vertical_offset_m'],
        'preview_kind':'ground_only_natural_materials','model_inference':False,'geometry_inference':True,'production_repair':False,'block_palette':BLOCKS,'ground_profile':profile,
        'payload_sha256':sha(output/'sources.npz'),'source_hashes':{name:sha(p)for name,p in [('raw',raw/'sources.npz'),('dtm',dtm),('osm',osm),('os_polygons',os_polygons),('landcover',landcover)]+([('osm_raw',osm_raw)]if osm_raw is not None else [])},
        'terrain_cells':int(valid.sum()),'ground_material_cells':{b:int(np.count_nonzero(materials==i))for i,b in enumerate(BLOCKS)if i and np.any(materials==i)},
        'provenance_cells':{str(i):int(np.count_nonzero(provenance==i))for i in np.unique(provenance)},'mapped_path_features_rendered':len(path_rows),
        'nominal_width_path_features':sum(not x['polygon_area']and x['width_source']=='nominal_preview'for x in path_rows),'water_features_rendered':len(water_rows),'historical_water_features_superseded':older_water_skipped,
        'reviewed_ground_label_cells':int(np.count_nonzero(np.isin(labels,list(REVIEWED))&valid)),'new_accepted_labels_added':0,
        'osm_snapshot_date':osm_snapshot_date,'water_relation_features':len(relation_features),'water_relations_withheld':relation_withheld,'historical_water_features_withheld':len(historical_water_withheld),'water_policy':'Current OSM polygon/complete multipolygon boundaries only; historical context never creates present-day water. OSM currency and water levels remain unverified.','water_cells':int(water_mask.sum()),'soil_depth_inferred':False,'water_depth_inferred':False,'spawn_xyz':spawn,
        'limitations':['Source-based visual styles, not a calibrated ground model or fine material ground truth.','Most path widths are nominal preview corridors; mapped areas and published widths retained.','Water is one block over artificial support, with DTM/shore-based level proxies; no bathymetry.','Grass/woodland-floor/bare-ground styles are contextual placeholders; ground under removed structures/canopy can be unknown.','Historical-only water is withheld. Current OSM can also be stale; dry underlying styles are not accepted labels.','No trees, buildings, ride geometry, markers or original world chunks are copied.']}
    (output/'sources.json').write_text(json.dumps(report,indent=2)+'\n');(output/'paths.json').write_text(json.dumps(path_rows,indent=2)+'\n');(output/'water.json').write_text(json.dumps(water_rows,indent=2)+'\n')
    layout={'name':'Alton Towers - Ground Terrain Preview','spawn_xyz':spawn,'direction_markers':False,'views':[{'title':'GROUND TERRAIN AND PATHS','role':'ground','height_role':'dtm_y','points':False,'x_offset':2304,'z_offset':0}]}
    (output/'water-withheld.json').write_text(json.dumps(historical_water_withheld+relation_withheld,indent=2)+'\n')
    (output/'layout.json').write_text(json.dumps(layout,indent=2)+'\n');print(json.dumps(report,indent=2));return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ['raw','dtm','osm','os-polygons','landcover','output']:p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--osm-raw',type=Path,help='Complete cached Overpass snapshot; retain water relation islands/holes')
    a=p.parse_args();prepare(a.raw,a.dtm,a.osm,a.os_polygons,a.landcover,a.output,osm_raw=a.osm_raw)

"""Align surveyed OS surface polygons with the existing native terrain/evidence grid."""
import argparse
import collections
import json
from pathlib import Path
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.ground_preview import BLOCKS,INDEX


def prepare(survey,base,output,dtm,*,ground_materials=False):
    import rasterio
    from affine import Affine
    from rasterio.features import rasterize
    from shapely.geometry import shape,mapping,box
    if output.exists():raise ValueError('Fresh paving payload required')
    acquisition=json.loads((survey/'report.json').read_text())
    if not acquisition['complete']:raise ValueError('Complete surveyed acquisition required')
    if sha(survey/'surface-candidates.geojson')!=acquisition['source_file_sha256']:raise ValueError('Survey identity differs')
    meta=json.loads((base/'sources.json').read_text());a=dict(np.load(base/'sources.npz',allow_pickle=False))
    if sha(base/'sources.npz')!=meta['payload_sha256']or meta['crs']!='EPSG:27700':raise ValueError('Registered base identity differs')
    tf=Affine(*meta['grid_transform']);h,w=meta['shape'];extent=box(*rasterio.transform.array_bounds(h,w,tf))
    with rasterio.open(dtm)as f:
        if f.transform!=tf or f.shape!=(h,w)or f.crs.to_string()!=meta['crs']:raise ValueError('Exact native terrain registration required')
        terrain=f.read(1)
    materials=a['ground'].copy();provenance=a['style_provenance'].copy()
    woodland_placeholder=materials==INDEX['coarse_dirt']
    if ground_materials:materials[woodland_placeholder]=INDEX['grass_block']
    # Remove nominal OSM-width/polygon displays before drawing the surveyed set.
    # Background grass is an explicit preview style, not newly reviewed ground.
    old=np.isin(provenance,[3,4,5]);materials[old]=INDEX['grass_block'];provenance[old]=0
    counts=collections.Counter();geometries=[];rows=[];withheld=[];invalid=[]
    for f in json.loads((survey/'surface-candidates.geojson').read_text())['features']:
        props=f['properties'];g=shape(f['geometry']);ident=props['TOID'];group=props.get('DescriptiveGroup','');term=props.get('DescriptiveTerm','')
        if not g.is_valid:invalid.append(ident);continue
        if 'Bridge'in term or 'Footbridge'in term:
            withheld.append({'TOID':ident,'reason':'Bridge elevation needs structure/DSM evidence; do not drape onto terrain'});continue
        role='surveyed_path'if 'Path'in group else'surveyed_road'if 'Road Or Track'in group and props.get('Make')=='Manmade'else'hardstanding_candidate'if group=='General Surface'and props.get('Make')=='Manmade'else'natural_track_context'
        if role=='natural_track_context':counts[role]+=1;continue
        clipped=g.intersection(extent)
        if clipped.is_empty:continue
        if role=='hardstanding_candidate'and not ground_materials:
            # Broad manmade surface does not establish a path/plaza. Preserve
            # candidates separately until their role can be resolved.
            counts[role]+=1;continue
        geometries.append((mapping(clipped),1));counts[role]+=1
        rows.append({'TOID':ident,'role':role,'geometry_confidence':'OS provider survey geometry; field accuracy not independently verified',
            'elevation_confidence':'aligned 2022 1m DTM drape; local grade/steps not independently surveyed here',
            'material_confidence':'user-requested stone display; actual material unknown','VersionDate':props.get('VersionDate'),
            'DescriptiveTerm':term,'holes':sum(len(p.interiors)for p in([clipped]if clipped.geom_type=='Polygon'else clipped.geoms)if p.geom_type=='Polygon')})
    mask=rasterize(geometries,out_shape=(h,w),transform=tf,dtype='uint8').astype(bool)if geometries else np.zeros((h,w),bool)
    valid=a['measured_terrain_y']!=-32768;mask&=valid
    previous_water=(materials==INDEX['water'])&mask
    reviewed_paving=np.isin(a['accepted_ground_labels'],[6,7,8,9])&valid
    materials[reviewed_paving]=INDEX['stone']
    materials[mask]=INDEX['stone'];provenance[mask]=8
    if ground_materials:
        from voxel_mapper.ground_preview import REVIEWED
        for code,block in REVIEWED.items():
            take=(a['accepted_ground_labels']==code)&valid
            materials[take]=INDEX[block];provenance[take]=6
    a['ground']=materials;a['style_provenance']=provenance;a['dtm_y'][mask|old|reviewed_paving]=a['measured_terrain_y'][mask|old|reviewed_paving]
    output.mkdir(parents=True);np.savez_compressed(output/'sources.npz',**a)
    with rasterio.open(output/'surveyed-path-mask.tif','w',driver='GTiff',width=w,height=h,count=1,dtype='uint8',crs=meta['crs'],transform=tf,compress='deflate')as f:f.write(mask.astype('uint8'),1)
    with rasterio.open(output/'surveyed-path-elevation-odn.tif','w',driver='GTiff',width=w,height=h,count=1,dtype='float32',crs=meta['crs'],transform=tf,nodata=-9999,compress='deflate')as f:f.write(np.where(mask,terrain,-9999).astype('float32'),1)
    report={'schema':'surveyed-ground-material-preview-v1'if ground_materials else'surveyed-stone-path-preview-v1','ground_materials_mode':ground_materials,'woodland_dirt_placeholder_cells_restyled_grass':int(woodland_placeholder.sum())if ground_materials else 0,'acquisition':acquisition,'roles':dict(counts),'features_rendered':len(rows),'stone_path_cells':int(mask.sum()),
        'reviewed_paving_cells_also_styled_stone':0 if ground_materials else int(reviewed_paving.sum()),'reviewed_paving_cells_using_original_material':int(reviewed_paving.sum())if ground_materials else 0,'polygon_holes':sum(r['holes']for r in rows),'invalid_features':invalid,'bridges_withheld':withheld,'old_nominal_path_cells_removed':int(old.sum()),
        'water_proxy_conflict_cells_styled_stone_for_review':int(previous_water.sum()),'shape':[h,w],'grid_transform':meta['grid_transform'],'crs':meta['crs'],
        'vertical_offset_m':meta['vertical_offset_m'],'terrain_file_sha256':sha(dtm),'geometry_simplification_m':0,'new_accepted_labels':0,
        'material_policy':'All rendered paths/roads use minecraft:stone by user request, independently of real-world paving labels.',
        'coverage':'Entire cached OSM Alton Towers Resort boundary lies inside the queried terrain-grid envelope; provider omissions remain possible.'}
    meta.update(payload_sha256=sha(output/'sources.npz'),ground_material_cells={b:int(np.count_nonzero(materials==i))for i,b in enumerate(BLOCKS)if i and np.any(materials==i)},
        surveyed_paving=report,new_accepted_labels_added=0,water_cells=int(np.count_nonzero(materials==INDEX['water'])),provenance_cells={str(i):int(np.count_nonzero(provenance==i))for i in np.unique(provenance)})
    meta['limitations']+=['Stone is the requested default display, not an inferred real material.','Bridge elevations and broad manmade hardstanding candidates are withheld.','OSM path width styles were removed; replacement grass is an unknown-background preview style.','Premium OS source terms apply; redistribution rights not verified.']
    if ground_materials:
        meta['limitations']=['Grass under vegetation and stone on broad manmade hardstanding are preview defaults, not material ground truth.','Reviewed material labels override generic styles; original targets stay unchanged.','Manmade hardstanding may include surfaces other than plazas; role/material remain uncertain.','Bridges require separate elevations; water depths remain unknown.','Premium OS terms apply; no independent boundary accuracy or Minecraft-client validation.']
        report['material_policy']='Grass vegetation-floor preview; stone generic paths and manmade hardstanding; original reviewed fine paving retained.'
    (output/'sources.json').write_text(json.dumps(meta,indent=2)+'\n');(output/'alignment-report.json').write_text(json.dumps(report,indent=2)+'\n');(output/'surveyed-features.json').write_text(json.dumps(rows,indent=2)+'\n')
    layout=json.loads((base/'layout.json').read_text());layout['name']='Alton Towers - Grass Paths and Plazas'if ground_materials else'Alton Towers - Surveyed Stone Paths and Terrain';(output/'layout.json').write_text(json.dumps(layout,indent=2)+'\n')
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ['survey','base','output','dtm']:p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--ground-materials',action='store_true',help='Grass vegetation floor, include mapped manmade hardstanding previews, retain reviewed paving materials')
    a=p.parse_args();print(json.dumps(prepare(a.survey,a.base,a.output,a.dtm,ground_materials=a.ground_materials),indent=2))

"""Attach scoped material sources to cached surveyed polygons; accept no new labels."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.polygon_materials import OSM_MATERIALS,match_polygon_material_sources


def audit(survey,osm,ngd,reviewed,output):
    from affine import Affine
    from pyproj import Transformer
    from shapely.geometry import shape
    from shapely import force_2d
    from shapely.ops import transform
    from rasterio.features import rasterize
    if output.exists():raise ValueError('Fresh material audit required')
    collection=json.loads(survey.read_text());osm_data=json.loads(osm.read_text());ngd_data=json.loads(ngd.read_text())
    if collection.get('crs',{}).get('properties',{}).get('name')!='EPSG:27700':raise ValueError('Surveyed BNG polygons required')
    project=Transformer.from_crs(4326,27700,always_xy=True).transform;sources=[]
    for f in osm_data['features']:
        p=f['properties'];surface=p.get('surface')
        if 'highway'not in p or surface not in OSM_MATERIALS:continue
        g=transform(project,force_2d(shape(f['geometry'])))
        if not g.is_valid or g.geom_type not in('LineString','MultiLineString','Polygon','MultiPolygon'):continue
        sources.append({'id':f['id'],'source_kind':'OSM_explicit_surface_tag','source_url':'https://www.openstreetmap.org/'+f['id'],
            'geometry':g,'material':OSM_MATERIALS[surface],'surface_tag':surface,'lineage_family':'OSM_lineage_unresolved',
            'upstream_source_tag':p.get('source'),'observed_date':p.get('check_date:surface'),
            'bridge':p.get('bridge')not in(None,'no'),'tunnel':p.get('tunnel')not in(None,'no','building_passage')})
    for f in ngd_data['features']:
        p=f['properties'];g=transform(project,force_2d(shape(f['geometry'])))
        if not g.is_valid:continue
        sources.append({'id':p['osid'],'source_kind':'OS_NGD_PathLink_surface_constraint',
            'source_url':'https://api.os.uk/features/ngd/ofa/v1/collections/trn-ntwk-pathlink-3/items/'+p['osid'],
            'geometry':g,'material':None,'surface_constraint':p.get('surfacetype'),'lineage_family':'ordnance-survey',
            'version_date':p.get('versiondate'),'observed_date':None,'heightingmethod':p.get('heightingmethod'),
            'bridge':bool(p.get('startgradeseparation')or p.get('endgradeseparation')),'tunnel':False})
    rows=match_polygon_material_sources(collection['features'],sources)
    meta=json.loads((reviewed/'sources.json').read_text())
    if sha(reviewed/'sources.npz')!=meta['payload_sha256']or meta['crs']!='EPSG:27700':raise ValueError('Reviewed source grid identity differs')
    a=np.load(reviewed/'sources.npz');labels=a['accepted_ground_labels']if'accepted_ground_labels'in a else a['reviewed_labels'];tf=Affine(*meta['grid_transform']);h,w=labels.shape
    names={1:'grass',2:'worn_grass',3:'dry_soil',4:'mud',5:'gravel',6:'stone_paving',7:'brick',8:'asphalt',9:'paving_unspecified'}
    for feature,row in zip(collection['features'],rows):
        g=shape(feature['geometry']);left,bottom,right,top=g.bounds
        x=max(0,int(np.floor(left-tf.c)));z=max(0,int(np.floor(tf.f-top)));endx=min(w,int(np.ceil(right-tf.c)));endz=min(h,int(np.ceil(tf.f-bottom)))
        counts={}
        if endx>x and endz>z:
            mask=rasterize([(feature['geometry'],1)],out_shape=(endz-z,endx-x),transform=tf*Affine.translation(x,z),dtype='uint8').astype(bool)
            values,n=np.unique(labels[z:endz,x:endx][mask],return_counts=True)
            counts={names[int(code)]:int(count)for code,count in zip(values,n)if int(code)in names}
        row['reviewed_cell_counts']=counts;row['reviewed_source_sha256']=meta['payload_sha256']if counts else None
        if counts:row['status_before_reviewed_patches']=row['status'];row['status']='reviewed_patches_present'
        row['whole_polygon_assignment_accepted']=False
        # Preserve exact source geometry and original properties; append audit only.
        feature['properties']['mapper_material_evidence']=row
    output.mkdir(parents=True);output.chmod(0o700)
    path=output/'polygons-with-material-evidence.geojson';path.write_text(json.dumps(collection));path.chmod(0o600)
    with(output/'polygon-material-evidence.csv').open('w',newline='')as f:
        writer=csv.writer(f);writer.writerow(['TOID','status','candidate','reviewed_cells','OSM_sources','NGD_surface_constraints','whole_polygon_verified'])
        for row in rows:writer.writerow([row['TOID'],row['status'],row['material_candidate'],json.dumps(row['reviewed_cell_counts']),';'.join(m['source_url']for m in row['matches']if m['source_kind'].startswith('OSM')), ';'.join(sorted({str(m.get('surface_constraint'))for m in row['matches']if m['source_kind'].startswith('OS_NGD')})),False])
    (output/'polygon-material-evidence.csv').chmod(0o600)
    report={'schema':'polygon-material-source-audit-v1','source_hashes':{name:sha(path)for name,path in [('survey',survey),('osm',osm),('ngd',ngd),('reviewed',reviewed/'sources.npz')]},
        'polygons':len(rows),'status_counts':dict(Counter(r['status']for r in rows)),
        'polygons_with_reviewed_cells':sum(bool(r['reviewed_cell_counts'])for r in rows),
        'polygons_with_OSM_surface_matches':sum(any(m['source_kind'].startswith('OSM')for m in r['matches'])for r in rows),
        'polygons_with_NGD_surface_constraints':sum(any(m['source_kind'].startswith('OS_NGD')for m in r['matches'])for r in rows),
        'mapped_candidate_materials_including_reviewed_patch_polygons':dict(Counter(r['material_candidate']for r in rows if r['material_candidate'])),
        'whole_polygon_materials_verified':0,'new_accepted_labels':0,'world_blocks_changed':0,
        'matching_policy':'.2m interior inset for matching only; minimum 2m line overlap or 4m² area overlap; never change polygon boundaries/holes.',
        'limitations':['OSM observations may be stale or based on shared OS/aerial sources.','NGD sealed/unsealed is not a precise material classification.','Reviewed cells verify annotation scope, not all physical returns or entire polygons.','Mixed surfaces and vertical mismatches require review; no calibrated confidence or park-wide material accuracy.','Public document leads need georegistration/as-built checks before assignment.','Premium/ODbL terms and redistribution rights apply; no raw geometry in Git.']}
    (output/'report.json').write_text(json.dumps(report,indent=2)+'\n');(output/'report.json').chmod(0o600)
    print(json.dumps(report,indent=2));return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ['survey','osm','ngd','reviewed','output']:p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();audit(a.survey,a.osm,a.ngd,a.reviewed,a.output)

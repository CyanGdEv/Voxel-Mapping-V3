"""Integrate all acquired OS feature families, with per-feature render/withhold status."""
import json
from pathlib import Path
from collections import Counter
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.retaining_walls import wall_block

def prepare(cache,packed,shell_plan,vegetation_receipt,output):
    from affine import Affine
    from shapely.geometry import shape,mapping,Point,LineString
    from rasterio.features import rasterize
    from scipy.ndimage import binary_dilation
    import rasterio
    a=dict(np.load(packed/'sources.npz'));meta=json.loads((packed/'sources.json').read_text());tf=Affine(*meta['grid_transform']);h,w=meta['shape'];terrain=a['dtm_y'];areas=json.loads((cache/'Topography_TopographicArea.geojson').read_text())['features'];lines=json.loads((cache/'Topography_TopographicLine.geojson').read_text())['features'];points=json.loads((cache/'Topography_TopographicPoint.geojson').read_text())['features']
    def mask(geoms):return rasterize(geoms,out_shape=(h,w),transform=tf,dtype='uint8').astype(bool)if geoms else np.zeros((h,w),bool)
    structures=mask([(f['geometry'],1)for f in areas if 'Building'in str(f['properties'].get('DescriptiveGroup'))]);paths=mask([(f['geometry'],1)for f in areas if 'Path'in str(f['properties'].get('DescriptiveGroup'))or 'Road Or Track'in str(f['properties'].get('DescriptiveGroup'))]);water=mask([(f['geometry'],1)for f in areas if 'Inland Water'in str(f['properties'].get('DescriptiveGroup'))]);exclusion=binary_dilation(structures|paths|water,iterations=1)
    from voxel_mapper.feature_continuity import boundary_column_levels
    boundary_blocked=structures|paths|water
    inventory=[];edits={}
    ruin_layer=cache/'ruin-measured-restore-plan.json'
    if ruin_layer.exists():
        measured_ruin=json.loads(ruin_layer.read_text())
        if measured_ruin['source_hashes']['terrain_payload']!=sha(packed/'sources.npz'):raise ValueError('Measured ruin layer grid identity differs')
        for e in measured_ruin['edits']:edits[tuple(e['xyz'])]=e
    foliage={tuple(e['xyz']):e['after']for e in json.loads(vegetation_receipt.read_text())['edits']}
    # Preserve existing buildings. Inferred procedural cover can yield to measured footprints.
    shells=json.loads(shell_plan.read_text());shell_status={r['TOID']:r for r in shells['features']}
    for e in shells['voxels']:
        xyz=(e['x']+2304,e['y'],e['z']);before=foliage.get(xyz,'minecraft:air');edits[xyz]={'xyz':list(xyz),'before':before,'after':'minecraft:'+e['block'],'states':{'minecraft:vertical_half':'bottom'}if e['block'].endswith('_slab')else{},'kind':e['basis'],'TOID':e['TOID']}
    accepted_building_mask=mask([(f['geometry'],1)for f in areas if shell_status.get(f['properties']['TOID'],{}).get('status')=='supported_shell_candidate'])
    for xyz,before in foliage.items():
        x,y,z=xyz;gx=x-2304
        if 0<=gx<w and 0<=z<h and accepted_building_mask[z,gx]and before in ('minecraft:short_grass','minecraft:tall_grass','minecraft:fern','minecraft:oak_leaves')and xyz not in edits:
            edits[xyz]={'xyz':list(xyz),'before':before,'after':'minecraft:air','states':{},'kind':'clear_procedural_groundcover_inside_supported_building','TOID':None}
    # Bounded local rasterization; never simplify polygons or fill courtyard holes.
    def cells(f,boundary=False):
        g=shape(f['geometry'])
        if not g.is_valid or g.is_empty:return []
        if boundary and g.geom_type in ('Polygon','MultiPolygon'):g=g.boundary
        left,bottom,right,top=g.bounds;x0=max(0,int(np.floor(left-tf.c))-1);z0=max(0,int(np.floor(tf.f-top))-1);x1=min(w,int(np.ceil(right-tf.c))+1);z1=min(h,int(np.ceil(tf.f-bottom))+1)
        if x1<=x0 or z1<=z0:return []
        m=rasterize([(mapping(g),1)],out_shape=(z1-z0,x1-x0),transform=tf*Affine.translation(x0,z0),all_touched=boundary,dtype='uint8');z,x=np.where(m);return zip(x+x0,z+z0)
    # Read LiDAR once for bank/spot/bridge checks.
    with rasterio.open('/workspace/evidence/alton/ea-2022/ea-national-dtm.tif')as f:dtm=f.read(1)
    with rasterio.open('/workspace/evidence/alton/ea-2022/ea-national-dsm.tif')as f:dsm=f.read(1)
    for layer,features in [('area',areas),('line',lines),('point',points)]:
        for f in features:
            p=f['properties'];group=str(p.get('DescriptiveGroup'));term=str(p.get('DescriptiveTerm'));row={'TOID':p['TOID'],'layer':layer,'group':group,'term':term,'source_version':p.get('VersionDate'),'status':'context_retained_no_unseen_geometry'};inventory.append(row)
            if 'Building'in group:
                row['status']=shell_status.get(p['TOID'],{}).get('status','building_line_context');continue
            if 'Spot Height'in term:
                g=shape(f['geometry']);x,z=~tf*(g.x,g.y);x,z=int(x),int(z);v=p.get('HeightAboveDatum')
                row['spot_height_odn']=v
                if 0<=x<w and 0<=z<h and isinstance(v,(int,float)):row['DTM_residual_m']=float(v-dtm[z,x]);row['status']='terrain_validation_anchor'
                continue
            if 'bridge'in term.lower()or 'Overhead'in term:
                row['status']='elevated_structure_height_connection_review';continue
            if 'Closing'in group or 'Division'in term:row['status']='cartographic_or_internal_line_not_physical_wall';continue
            if 'Step'in term:row['status']='step_route_geometry_context';continue
            if layer=='point':
                # Explicit survey-location ground marks, never invented underground structures.
                if any(v in term for v in ['Well','Culvert','Fountain','Weir','Waterfall','Mast','Telephone','Letter Box']):
                    positions=list(cells(f));row['status']='survey_location_ground_marker'
                    for x,z in positions:
                        y=int(terrain[z,x]);old='minecraft:'+__import__('voxel_mapper.ground_preview',fromlist=['BLOCKS']).BLOCKS[int(a['ground'][z,x])]
                        if old not in ('minecraft:grass_block','minecraft:stone','minecraft:water'):continue
                        if old=='minecraft:water':continue
                        xyz=(int(x)+2304,y,int(z));edits.setdefault(xyz,{'xyz':list(xyz),'before':old,'after':'minecraft:cobblestone','states':{},'kind':'diagnostic_OS_point_location_not_object_shape','TOID':p['TOID']})
                continue
            if 'Inland Water'in group:
                row['status']='water_geometry_context_no_new_depth_or_level'
                if 'Fountain'not in term:continue
                row['status']='fountain_footprint_rim_preview'
                for x,z in cells(f,True):
                    xyz=(int(x)+2304,int(terrain[z,x])+1,int(z));edits.setdefault(xyz,{'xyz':list(xyz),'before':'minecraft:air','after':'minecraft:stone_bricks','states':{},'kind':'one_block_fountain_outline_height_unknown','TOID':p['TOID']})
                continue
            if 'Landform'in group:
                row['status']='terrain_breakline_surface_texture'
                for x,z in cells(f,True):
                    if exclusion[z,x]or a['ground'][z,x]!=1:continue
                    xyz=(int(x)+2304,int(terrain[z,x]),int(z));edits.setdefault(xyz,{'xyz':list(xyz),'before':'minecraft:grass_block','after':'minecraft:cobblestone'if 'Cliff'in term else'minecraft:coarse_dirt','states':{},'kind':'mapped_terrain_breakline_display_not_geology','TOID':p['TOID']})
                continue
            if layer=='line'and p.get('PhysicalPresence')=='Obstructing':
                row['status']='untyped_boundary_pattern_height_proxy_requires_native_coverage_audit'
                boundary_cells=list(cells(f,True));boundary_set=set(boundary_cells);row['total_boundary_columns']=len(boundary_cells);row['protected_crossing_columns']=0
                for x,z in boundary_cells:
                    if structures[z,x]or paths[z,x]or water[z,x]:row['protected_crossing_columns']+=1;continue
                    for y in boundary_column_levels(x,z,boundary_set,terrain,boundary_blocked):
                        xyz=(int(x)+2304,y,int(z));edits.setdefault(xyz,{'xyz':list(xyz),'before':foliage.get(xyz,'minecraft:air'),'after':'minecraft:'+wall_block(*xyz),'states':{},'kind':'mapped_boundary_connected_height_proxy','TOID':p['TOID']})
    # Terrain-supported stair/slab candidates on explicitly mapped steps.
    from tools.repair_step_preview import step_shape
    stepmask=mask([(f['geometry'],1)for f in areas+lines if 'Step'in str(f['properties'].get('DescriptiveTerm'))]);stepmask&=~structures
    for z,x in zip(*np.where(stepmask)):
        y=int(terrain[z,x]);upper=[d for nx,nz,d in [(x+1,z,0),(x-1,z,1),(x,z+1,2),(x,z-1,3)]if 0<=nx<w and 0<=nz<h and (stepmask[nz,nx]or paths[nz,nx])and terrain[nz,nx]-y==1]
        if not upper:continue
        name,direction=step_shape(upper);xyz=(int(x)+2304,y+1,int(z));states={'minecraft:vertical_half':'bottom'}if direction is None else{'weirdo_direction':direction,'upside_down_bit':0}
        edits.setdefault(xyz,{'xyz':list(xyz),'before':'minecraft:air','after':'minecraft:'+name,'states':states,'kind':'mapped_step_DTM_transition_candidate','TOID':None})
    report={'operation_family':'structures','edits':list(edits.values()),'counts':dict(Counter(e['kind']for e in edits.values())),'inventory':inventory,'inventory_status_counts':dict(Counter(r['status']for r in inventory)),'source_hashes':{name:sha(cache/(name+'.geojson'))for name in ['Topography_TopographicArea','Topography_TopographicLine','Topography_TopographicPoint']},'limitations':['All acquired features inventoried; contextual/unsupported features are not fabricated into solid geometry.','Boundary height proxies and point markers are diagnostic, not surveyed architectural objects.','Building shells use class6/DSM or OS BHA constrained heights; source confidence remains separate.','Water depth and underground culvert geometry not inferred.','Elevated bridges/overhead features remain review items unless validated by the prior bridge connection pipeline.']}
    if ruin_layer.exists():report['measured_ruin_layer_sha256']=sha(ruin_layer)
    output.write_text(json.dumps(report,indent=2));print(report['counts']);print(report['inventory_status_counts'])

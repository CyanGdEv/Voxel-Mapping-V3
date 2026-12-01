"""Repair whole-feature continuity with native preconditions and coverage receipts."""
import json
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
from voxel_mapper.feature_continuity import NativeBlocks,ring_height_profile,bounded_roof_holes,boundary_column_levels
from voxel_mapper.public_evidence import sha

def prepare(cache,packed,native,foliage,shells,measured,osm,output,*,navigation=(),bridge=None):
    from affine import Affine
    from rasterio.features import rasterize
    from shapely.geometry import shape,mapping,Point
    from shapely.ops import transform,unary_union
    from scipy.spatial import cKDTree
    from pyproj import Transformer
    from voxel_mapper.retaining_walls import wall_block
    from voxel_mapper.heritage_scope import protected_building_shapes
    from tools.reconstruct_os_buildings import roof_piece
    meta=json.loads((packed/'sources.json').read_text());tf=Affine(*meta['grid_transform']);h,w=meta['shape'];ground=np.load(packed/'sources.npz')['dtm_y'];reader=NativeBlocks(native)
    areas=json.loads((cache/'Topography_TopographicArea.geojson').read_text())['features'];lines=json.loads((cache/'Topography_TopographicLine.geojson').read_text())['features'];osmfeatures=json.loads(osm.read_text())['features'];project=Transformer.from_crs(4326,27700,always_xy=True).transform
    heritage=[g for _,g in protected_building_shapes(osmfeatures,project)]
    scopeids={'way/70684272','way/107364372','way/70684271','way/70689505'}
    scope=unary_union([transform(project,shape(f['geometry'])) for f in osmfeatures if f.get('id') in scopeids]).buffer(2)
    def raster(g,boundary=False):
        left,bottom,right,top=g.bounds;x0=max(0,int(np.floor(left-tf.c))-1);z0=max(0,int(np.floor(tf.f-top))-1);x1=min(w,int(np.ceil(right-tf.c))+1);z1=min(h,int(np.ceil(tf.f-bottom))+1)
        if x1<=x0 or z1<=z0:return []
        a=rasterize([(mapping(g),1)],out_shape=(z1-z0,x1-x0),transform=tf*Affine.translation(x0,z0),all_touched=boundary,dtype='uint8');zz,xx=np.where(a);return [(int(x+x0),int(z+z0)) for x,z in zip(xx,zz)]
    def mask(features):
        return rasterize([(f['geometry'],1) for f in features],out_shape=(h,w),transform=tf,dtype='uint8').astype(bool) if features else np.zeros((h,w),bool)
    buildings=mask([f for f in areas if 'Building' in str(f['properties'].get('DescriptiveGroup'))]);paths=mask([f for f in areas if any(k in str(f['properties'].get('DescriptiveGroup')) for k in ['Path','Road Or Track'])]);water=mask([f for f in areas if 'Inland Water' in str(f['properties'].get('DescriptiveGroup'))]);archways=mask([f for f in areas if 'Archway' in str(f['properties'].get('DescriptiveTerm'))])
    plants={tuple(e['xyz']):e['after'] for e in json.loads(foliage.read_text())['edits'] if e['after'] in ('minecraft:oak_leaves','minecraft:short_grass','minecraft:tall_grass','minecraft:fern')}
    protected_navigation=set()
    for receipt in navigation:
        data=json.loads(receipt.read_text())
        for e in data.get('placed_transitions',[])+[e for e in data.get('edits',[]) if e.get('kind')=='mapped_step_DTM_transition_candidate']:
            x,y,z=e['xyz']
            for dy in (0,1,2):protected_navigation.add((x,y+dy,z))
    if bridge is not None:
        data=json.loads(bridge.read_text())
        for x,z in data['all_deck_cells']:
            for dy in (0,1,2):protected_navigation.add((x+2304,data['deck_block_y']+dy,z))
    edits={};audit=[];counts=Counter();rows=[]
    def add(x,y,z,block,kind,toid,states=None):
        xyz=(x+2304,int(y),z)
        if xyz in protected_navigation:counts[kind+':protected_navigation']+=1;return
        old,oldstates=reader.get(*xyz)
        audit.append({'xyz':list(xyz),'kind':kind,'TOID':toid})
        if old==block and oldstates==(states or {}):counts[kind+':existing']+=1;return
        if old!='minecraft:air' and plants.get(xyz)!=old:counts[kind+':solid_conflict']+=1;return
        if xyz in edits:return
        edits[xyz]={'xyz':list(xyz),'before':old,'after':block,'states':states or {},'kind':kind,'TOID':toid}
    # Restore all supported non-heritage shell targets using actual current blocks,
    # rather than assuming every cell absent from one older receipt is air.
    plan=json.loads(shells.read_text());byid=defaultdict(list)
    for e in plan['voxels']:byid[e['TOID']].append(e)
    for f in areas:
        p=f['properties'];toid=p['TOID'];target=byid.get(toid)
        if not target:continue
        g=shape(f['geometry'])
        if any(g.intersects(r) for r in heritage):continue
        row={'TOID':toid,'family':'supported_building','planned_cells':len(target)};rows.append(row)
        for e in target:
            name='minecraft:'+e['block'];states={'minecraft:vertical_half':'bottom'} if name.endswith('_slab') else {}
            add(e['x'],e['y'],e['z'],name,e['basis'],toid,states)
        cells=raster(g);xs=[x for x,z in cells];zs=[z for x,z in cells]
        if not cells:continue
        x0,x1=min(xs),max(xs)+1;z0,z1=min(zs),max(zs)+1;foot=np.zeros((z1-z0,x1-x0),bool);support=foot.copy();heights=np.full(foot.shape,np.nan)
        for x,z in cells:foot[z-z0,x-x0]=True
        for e in target:
            if e['basis']!='local_interpolated_roof_or_DSM_class6_consistent_roof':continue
            x,z=e['x']-x0,e['z']-z0
            if 0<=x<x1-x0 and 0<=z<z1-z0:
                support[z,x]=True;heights[z,x]=e['y']+(.5 if e['block'].endswith('_slab') else 1)
        holes=bounded_roof_holes(foot,support,heights);row['bounded_roof_gap_cells']=len(holes);row['unresolved_roof_footprint_cells']=int((foot&~support).sum())-len(holes)
        for (x,z),level in holes.items():
            y,name=roof_piece(level);add(x+x0,y,z+z0,'minecraft:'+name,'bounded_enclosed_roof_plane_gap',toid,{'minecraft:vertical_half':'bottom'} if name.endswith('_slab') else {})
    # Mapped ruin wall runs. Height anchors remain original class6 returns only.
    observed=json.loads(measured.read_text())['edits'];points=np.array([[e['xyz'][0]-2304+.5,e['xyz'][1]+.5,e['xyz'][2]+.5] for e in observed]);bng=np.column_stack([points[:,0]+tf.c,tf.f-points[:,2]])
    for f in areas:
        p=f['properties'];g=shape(f['geometry'])
        if 'Building' not in str(p.get('DescriptiveGroup')) or not scope.intersects(g) or 'Archway' in str(p.get('DescriptiveTerm')):continue
        if not g.is_valid or g.geom_type not in ('Polygon','MultiPolygon'):continue
        for polygon in ([g] if g.geom_type=='Polygon' else g.geoms):
            for ring in [polygon.exterior,*polygon.interiors]:
                cells=raster(ring,True)
                # Restrict anchors to this exact mapped ring; avoid a neighbouring wall.
                selected=[i for i,pt in enumerate(bng) if ring.distance(Point(*pt))<=1.5]
                buckets=defaultdict(list)
                for i in selected:
                    x,y,z=points[i];gx,gz=int(x),int(z)
                    if y<=ground[gz,gx]+2:continue
                    station=ring.project(Point(*bng[i]));buckets[int(np.floor(station))].append((station,y))
                anchors=[(float(np.mean([s for s,y in v])),float(np.quantile([y for s,y in v],.9))) for v in buckets.values()]
                stations=[ring.project(Point(tf.c+x+.5,tf.f-z-.5)) for x,z in cells]
                levels=ring_height_profile(stations,[a for a,b in anchors],[b for a,b in anchors],ring.length)
                row={'TOID':p['TOID'],'family':'ruin_wall','ring_cells':len(cells),'anchor_bins':len(anchors),'unresolved_height_columns':int(np.isnan(levels).sum()),'protected_route_columns':0,'inconsistent_height_columns':0,'supported_wall_columns':0};rows.append(row)
                for (x,z),height in zip(cells,levels):
                    if not np.isfinite(height):continue
                    bottom=int(ground[z,x])+1
                    if not 2<=height-bottom<=35:row['inconsistent_height_columns']+=1;continue
                    if paths[z,x] or archways[z,x]:row['protected_route_columns']+=1;continue
                    row['supported_wall_columns']+=1
                    for y in range(bottom,int(np.floor(height))+1):add(x,y,z,'minecraft:gray_wool','OS_ruin_wall_profile_inferred_from_local_class6',p['TOID'])
    boundary_blocked=buildings|paths|water
    # Mapped obstructing boundaries: omit actual crossings, not a dilated buffer.
    for f in lines:
        p=f['properties'];group=str(p.get('DescriptiveGroup'));term=str(p.get('DescriptiveTerm'))
        if p.get('PhysicalPresence')!='Obstructing' or any(k in group for k in ('Building','Closing','Water')) or any(k in term for k in ('Division','Step','Overhead')):continue
        g=shape(f['geometry'])
        if g.is_empty or not g.is_valid:continue
        cells=raster(g,True);cellset=set(cells);row={'TOID':p['TOID'],'family':'mapped_boundary_height_proxy','total_columns':len(cells),'protected_crossing_columns':0,'eligible_columns':0};rows.append(row)
        for x,z in cells:
            if buildings[z,x] or paths[z,x] or water[z,x]:row['protected_crossing_columns']+=1;continue
            row['eligible_columns']+=1
            for y in boundary_column_levels(x,z,cellset,ground,boundary_blocked):add(x,y,z,'minecraft:'+wall_block(x+2304,y,z),'mapped_boundary_connected_height_proxy',p['TOID'])
    # Remove only recorded upper plant halves orphaned by a new solid placement.
    for xyz,e in list(edits.items()):
        x,y,z=xyz;above=(x,y+1,z)
        if e['before']=='minecraft:tall_grass' and plants.get(above)=='minecraft:tall_grass' and above not in edits and reader.get(*above)[0]=='minecraft:tall_grass':edits[above]={'xyz':list(above),'before':'minecraft:tall_grass','after':'minecraft:air','states':{},'kind':'clear_recorded_orphaned_plant_half','TOID':e['TOID']}
    report={'operation_family':'structures','edits':list(edits.values()),'continuity_audit_voxels':audit,'features':rows,'audit_counts':dict(counts),'protected_navigation_voxels':[list(p) for p in sorted(protected_navigation)],'source_hashes':{str(p):sha(p) for p in [packed/'sources.npz',shells,measured,osm,foliage,cache/'Topography_TopographicArea.geojson',cache/'Topography_TopographicLine.geojson',*navigation,*([bridge] if bridge else [])]},'limitations':['Ruin wall geometry follows OS mapped rings; continuous opaque wall skins and heights between local class6 anchors are inferred, not surveyed openings.','Mapped paths and archways retain route clearance. Unmapped windows and doors require architectural review.','Roof repair only closes small enclosed gaps bounded by a consistent supported plane; courtyard/exterior gaps stay open.','OS generic obstructing boundaries are pattern height proxies, not verified fences or measured wall heights.','Existing non-procedural solids are preserved; conflicts and unsupported height columns are reported.']}
    output.write_text(json.dumps(report,indent=2));print('edits',len(edits),'kinds',dict(Counter(e['kind'] for e in edits.values())));print('ruin unresolved',sum(r.get('unresolved_height_columns',0) for r in rows),'features',len(rows))

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('cache','packed','native','foliage','shells','measured','osm','output'):
        parser.add_argument('--'+key,type=Path,required=True)
    parser.add_argument('--navigation',type=Path,action='append',default=[])
    parser.add_argument('--bridge',type=Path)
    args=parser.parse_args()
    prepare(**vars(args))

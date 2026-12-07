"""Complete supported building roof envelopes within OS polygons, using wool/slabs."""
import json
from collections import defaultdict,Counter
from pathlib import Path
import numpy as np
from voxel_mapper.feature_continuity import NativeBlocks
from voxel_mapper.public_evidence import sha

def nearest_roof_profile(xy,levels,queries):
    from scipy.spatial import cKDTree
    if not len(xy):raise ValueError('Original roof support required')
    distance,index=cKDTree(xy).query(queries)
    return np.asarray(levels)[index],distance

def prepare(cache,packed,shells,osm,foliage,native,output):
    from affine import Affine
    from rasterio.features import rasterize
    from shapely.geometry import shape,mapping
    from pyproj import Transformer
    from voxel_mapper.heritage_scope import protected_building_shapes
    from tools.reconstruct_os_buildings import roof_piece
    meta=json.loads((packed/'sources.json').read_text());tf=Affine(*meta['grid_transform']);h,w=meta['shape'];ground=np.load(packed/'sources.npz')['dtm_y'];reader=NativeBlocks(native)
    heritage=[g for _,g in protected_building_shapes(json.loads(osm.read_text())['features'],Transformer.from_crs(4326,27700,always_xy=True).transform)]
    plans=json.loads(shells.read_text());byid=defaultdict(list)
    for e in plans['voxels']:
        if e['basis']=='local_interpolated_roof_or_DSM_class6_consistent_roof':byid[e['TOID']].append(e)
    plants={tuple(e['xyz']):e['after'] for e in json.loads(foliage.read_text())['edits'] if e['after'] in ('minecraft:oak_leaves','minecraft:short_grass','minecraft:tall_grass','minecraft:fern')}
    edits={};targets={};rows=[];counts=Counter()
    def place(x,y,z,name,states,kind,toid):
        xyz=(int(x)+2304,int(y),int(z));targets[xyz]={'xyz':list(xyz),'after':name,'states':states,'kind':kind,'TOID':toid};old,oldstates=reader.get(*xyz)
        if old==name and oldstates==states:
            edits.pop(xyz,None)
            return
        # Roof material is explicitly white; existing full structural roof samples
        # at planned roof positions may change material. Ground/water are protected.
        if y<=ground[z,x] or old in ('minecraft:water','minecraft:lava'):counts['terrain_or_water_conflict']+=1;return
        if old.endswith('_leaves') and plants.get(xyz)!=old:counts['measured_foliage_conflict']+=1;return
        edits[xyz]={'xyz':list(xyz),'before':old,'after':name,'states':states,'kind':kind,'TOID':toid}
    for f in json.loads((cache/'Topography_TopographicArea.geojson').read_text())['features']:
        p=f['properties'];toid=p['TOID'];samples=byid.get(toid)
        if not samples:continue
        g=shape(f['geometry'])
        if not g.is_valid or any(g.intersects(r) for r in heritage):continue
        left,bottom,right,top=g.bounds;x0=max(0,int(np.floor(left-tf.c))-1);z0=max(0,int(np.floor(tf.f-top))-1);x1=min(w,int(np.ceil(right-tf.c))+1);z1=min(h,int(np.ceil(tf.f-bottom))+1)
        transform=tf*Affine.translation(x0,z0);mask=rasterize([(mapping(g),1)],out_shape=(z1-z0,x1-x0),transform=transform,dtype='uint8').astype(bool);zz,xx=np.where(mask);query=np.column_stack([xx+x0,zz+z0]);xy=np.array([[e['x'],e['z']] for e in samples]);levels=np.array([e['y']+(.5 if e['block'].endswith('_slab') else 1) for e in samples]);inferred,distance=nearest_roof_profile(xy,levels,query);roof={};unsupported=0;terrain_conflict_proxies=0
        relative_height=float(np.median(levels-ground[xy[:,1],xy[:,0]]))
        for (x,z),height in zip(query,inferred):
            if not 2<=height-ground[z,x]<=36:
                eaves=p.get('AbsH2');proxy=eaves-meta['vertical_offset_m'] if isinstance(eaves,(int,float)) else np.nan
                height=proxy if np.isfinite(proxy) and 2<=proxy-ground[z,x]<=80 else ground[z,x]+relative_height
                terrain_conflict_proxies+=1
                if not 2<=height-ground[z,x]<=80:unsupported+=1;continue
            y,name=roof_piece(height);roof[int(x),int(z)]=y
            place(x,y,z,'minecraft:'+name,{'minecraft:vertical_half':'bottom'} if name.endswith('_slab') else {},'completed_white_wool_roof_surface',toid)
        # Vertical risers prevent slots between adjacent roof samples at different levels.
        for (x,z),y in roof.items():
            lower=[roof[n] for n in [(x-1,z),(x+1,z),(x,z-1),(x,z+1)] if n in roof]
            if lower:
                for yy in range(max(min(lower),int(ground[z,x])+1),y):place(x,yy,z,'minecraft:white_wool',{},'white_wool_roof_vertical_join',toid)
        # Include full surveyed perimeter, including diagonal and courtyard edges.
        wall=rasterize([(mapping(g.boundary),1)],out_shape=mask.shape,transform=transform,all_touched=True,dtype='uint8').astype(bool);wz,wx=np.where(wall);wallquery=np.column_stack([wx+x0,wz+z0]);tops,_=nearest_roof_profile(query,np.array([roof.get(tuple(q),-1000) for q in query]),wallquery)
        for (x,z),top in zip(wallquery,tops):
            base=int(ground[z,x])+1
            if not 1<=top-base<=35:continue
            for y in range(base,int(top)):
                xyz=(int(x)+2304,y,int(z));old,_=reader.get(*xyz)
                if xyz in targets:continue
                if old!='minecraft:air' and plants.get(xyz)!=old and not old.endswith('_slab') and not old.endswith('_stairs'):continue
                place(x,y,z,'minecraft:gray_wool',{},'solid_wall_to_completed_roof_join',toid)
        rows.append({'TOID':toid,'roof_footprint_cells':len(query),'original_support_cells':len(samples),'inferred_completion_cells':int(np.count_nonzero(distance>0)),'max_inference_distance_m':float(distance.max()),'invalid_height_cells':unsupported,'terrain_conflict_proxy_cells':terrain_conflict_proxies})
    for xyz,e in list(edits.items()):
        x,y,z=xyz;above=(x,y+1,z)
        if e['before']=='minecraft:tall_grass' and above not in edits and plants.get(above)=='minecraft:tall_grass' and reader.get(*above)[0]=='minecraft:tall_grass':edits[above]={'xyz':list(above),'before':'minecraft:tall_grass','after':'minecraft:air','states':{},'kind':'clear_recorded_orphaned_plant_half','TOID':e['TOID']}
    plan={'operation_family':'structures','edits':list(edits.values()),'surface_targets':list(targets.values()),'features':rows,'audit_counts':dict(counts),'source_hashes':{str(p):sha(p) for p in [packed/'sources.npz',shells,osm,foliage,cache/'Topography_TopographicArea.geojson']},'limitations':['Complete roof-envelope inference from nearest original supported height within each OS feature. Larger unseen gaps are inferred, not surveyed roof architecture. Terrain-conflicting inferred cells use OS eaves or the same feature median measured roof clearance as an explicit proxy.','Roofs use white wool, bottom-half white wool slabs, and full wool vertical joins. Walls use gray wool.','Heritage ruin footprints remain roofless unless a separately reviewed real roof exists; no roofs are invented over ruin courtyards.','Polygon holes and footprint boundaries remain unchanged. Unsupported building features without roof anchors are not roofed.']}
    output.write_text(json.dumps(plan,indent=2));print('edits',len(edits),'kinds',dict(Counter(e['kind'] for e in edits.values())),'features',len(rows),'invalid',sum(r['invalid_height_cells'] for r in rows))

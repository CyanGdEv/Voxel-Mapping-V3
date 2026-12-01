"""Use OS bridge footprints with longitudinal DSM profiles and native preflight."""
import json
from pathlib import Path
import numpy as np
from affine import Affine
from rasterio.features import rasterize
from shapely.geometry import shape,mapping
from voxel_mapper.feature_continuity import NativeBlocks
from voxel_mapper.public_evidence import sha
from tools.thorpe_bridge_profile_trial import longitudinal_profile
from tools.repair_chessington_tiger_bridge import slab_at_surface


def prepare(source,packed,native,output):
    import rasterio
    m=json.loads((packed/'park.json').read_text());tf=Affine(*m['grid_transform']);h,w=m['shape'];offset=m['vertical_offset_m'];features=json.loads((source/'os/Topography_TopographicArea.geojson').read_text())['features'];reader=NativeBlocks(native)
    with rasterio.open(source/'ea-dsm.tif')as d:surface=d.read(1)
    rows=[];all_edits={};plants={'minecraft:short_grass','minecraft:fern','minecraft:oak_leaves','minecraft:oak_log'};allowed={'minecraft:air','minecraft:stone','minecraft:grass_block','minecraft:dirt','minecraft:coarse_dirt','minecraft:dirt_with_roots','minecraft:water','minecraft:normal_stone_slab','minecraft:stone_bricks','minecraft:cracked_stone_bricks','minecraft:mossy_stone_bricks','minecraft:cobblestone','minecraft:andesite','minecraft:polished_andesite','minecraft:gray_concrete','minecraft:gray_wool','minecraft:brick_block','minecraft:hardened_clay','minecraft:polished_granite','minecraft:acacia_planks'}
    for f in features:
        p=f['properties']
        if 'bridge'not in str(p.get('DescriptiveTerm','')).lower():continue
        row={'TOID':p['TOID'],'status':'withheld'};rows.append(row);g=shape(f['geometry'])
        core=rasterize([(mapping(g),1)],out_shape=(h,w),transform=tf,dtype='uint8').astype(bool);zz,xx=np.where(core)
        if len(xx)<8:row['reason']='too_few_surface_cells';continue
        xy=np.c_[xx+.5,zz+.5];centre=xy.mean(0);_,_,v=np.linalg.svd(xy-centre);along=(xy-centre)@v[0];central=np.abs((xy-centre)@v[1])<=2.5
        try:chain,profile,raw=longitudinal_profile(along[central],surface[core][central])
        except ValueError as error:row['reason']=str(error);continue
        deck=rasterize([(mapping(g),1)],out_shape=(h,w),transform=tf,all_touched=True,dtype='uint8').astype(bool);edits={};heights={};conflicts=[]
        for z,x in zip(*np.where(deck)):
            d=(np.array([x+.5,z+.5])-centre)@v[0];odn=float(np.interp(d,chain,profile));y,states,top=slab_at_surface(odn-offset);old,oldstates=reader.get(int(x),y,int(z))
            if old not in allowed|plants:conflicts.append({'xyz':[int(x),y,int(z)],'block':old});continue
            for yy in [y+1,y+2]:
                name,st=reader.get(int(x),yy,int(z))
                if name in plants:edits[(int(x),yy,int(z))]={'xyz':[int(x),yy,int(z)],'before':name,'before_states':st,'after':'minecraft:air','states':{},'kind':'clear_procedural_bridge_headroom','TOID':p['TOID']}
                elif name!='minecraft:air':conflicts.append({'xyz':[int(x),yy,int(z)],'block':name})
            edits[(int(x),y,int(z))]={'xyz':[int(x),y,int(z)],'before':old,'before_states':oldstates,'after':'minecraft:normal_stone_slab','states':states,'kind':'OS_footprint_DSM_profile_bridge_candidate','TOID':p['TOID'],'top_surface_y':top};heights[(int(x),int(z))]=top
        if not heights:row['reason']='no_permitted_deck_cells';row['native_conflicts']=conflicts;continue
        maxstep=max([abs(y-heights[n])for(x,z),y in heights.items()for n in [(x+1,z),(x,z+1)]if n in heights]or[0]);start=next(iter(heights));seen={start};queue=[start]
        for x,z in queue:
            for n in [(x-1,z),(x+1,z),(x,z-1),(x,z+1)]:
                if n in heights and n not in seen:seen.add(n);queue.append(n)
        row.update(footprint_cells=len(heights),height_range_ODN=[float(profile.min()),float(profile.max())],native_conflicts=conflicts,max_adjacent_step_m=maxstep,entrance_connections_verified=False)
        if conflicts:row['reason']='native_building_terrain_or_headroom_conflict';continue
        if maxstep>.5 or len(seen)!=len(heights):row['reason']='disconnected_or_unwalkable_profile';continue
        overlap=set(edits)&set(all_edits)
        if any(edits[k]['after']!=all_edits[k]['after']or edits[k]['states']!=all_edits[k]['states']for k in overlap):row['reason']='conflicting_bridge_overlap';continue
        all_edits.update(edits);row['status']='integrated_profile_candidate';row['profile_chainage_m']=chain.tolist();row['profile_ODN']=profile.tolist();row['terminal_or_filtered_outlier_bins']=np.flatnonzero(abs(raw-profile)>.5).tolist()
    report={'operation_family':'structures','edits':list(all_edits.values()),'bridge_features':rows,'geometry_source':'OS MasterMap Topography','source_hashes':{str(p):sha(p)for p in [source/'os/Topography_TopographicArea.geojson',source/'ea-dsm.tif',packed/'park.npz']},'limitations':['DSM-supported bridge surfaces remain provisional; covering/rail returns can remain.','Incomplete or conflicting bridge solutions are withheld, never forced through buildings or terrain.','Some endpoint metres use explicitly recorded local outlier repair.','No hidden clearance, supports, railings or entrance ramps are invented.','Normal stone slab is an inspection material, not verified deck material.']};output.write_text(json.dumps(report,indent=2));print('Bridge results',[(r['TOID'],r['status'],r.get('reason'))for r in rows],flush=True)

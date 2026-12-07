"""Rebase a bridge trial into another park frame with native conflict checks."""
import json
from pathlib import Path
from affine import Affine
from voxel_mapper.feature_continuity import NativeBlocks


def prepare(trial_plan,trial_metadata,target_metadata,native,output):
    p=json.loads(trial_plan.read_text());a=json.loads(trial_metadata.read_text());b=json.loads(target_metadata.read_text());source_tf=Affine(*a['grid_transform']);target_tf=Affine(*b['grid_transform']);reader=NativeBlocks(native);edits={};rows=[]
    if a['crs']!=b['crs']:raise ValueError('CRS mismatch')
    groups={}
    for e in p['edits']:groups.setdefault(e['osm_way_id'],[]).append(e)
    plants={'minecraft:short_grass','minecraft:fern','minecraft:oak_leaves','minecraft:oak_log'};surface={'minecraft:air','minecraft:stone','minecraft:grass_block','minecraft:dirt','minecraft:coarse_dirt','minecraft:dirt_with_roots','minecraft:water','minecraft:normal_stone_slab','minecraft:stone_bricks','minecraft:cracked_stone_bricks','minecraft:mossy_stone_bricks','minecraft:cobblestone','minecraft:andesite','minecraft:polished_andesite','minecraft:gray_concrete','minecraft:gray_wool','minecraft:brick_block','minecraft:hardened_clay','minecraft:polished_granite','minecraft:acacia_planks'}
    for way,group in groups.items():
        staged={};conflicts=[]
        for e in group:
            sx,sy,sz=e['xyz'];E,N=source_tf*(sx+.5,sz+.5);x,z=~target_tf*(E,N);x,z=int(x//1),int(z//1);y=int(sy+a['vertical_offset_m']-b['vertical_offset_m']);old,states=reader.get(x,y,z)
            if old not in surface|plants:conflicts.append({'xyz':[x,y,z],'block':old});continue
            for yy in [y+1,y+2]:
                above,st=reader.get(x,yy,z)
                if above in plants:staged[(x,yy,z)]={'xyz':[x,yy,z],'before':above,'before_states':st,'after':'minecraft:air','states':{},'kind':'remove_procedural_plant_from_bridge_headroom','osm_way_id':way}
                elif above!='minecraft:air':conflicts.append({'xyz':[x,yy,z],'block':above})
            staged[(x,y,z)]={**e,'xyz':[x,y,z],'before':old,'before_states':states,'top_surface_y':e['top_surface_y']+a['vertical_offset_m']-b['vertical_offset_m']}
        row={'osm_way_id':way,'status':'withheld_native_conflict'if conflicts else'integrated_native_preflight_clear','deck_cells':len(group),'conflicts':conflicts};rows.append(row)
        if not conflicts:edits.update(staged)
    result={**p,'edits':list(edits.values()),'target_frame':b['grid_transform'],'target_vertical_offset_m':b['vertical_offset_m'],'integration':rows,'limitations':p['limitations']+['Integration preflight preserves buildings and withholds a whole bridge on solid headroom/deck conflicts.']};output.write_text(json.dumps(result,indent=2));print([(r['osm_way_id'],r['status'],len(r['conflicts']))for r in rows],flush=True)

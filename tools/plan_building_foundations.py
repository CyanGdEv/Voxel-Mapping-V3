"""Audit real native wall bases and add terrain-connected foundation plinths."""
import json,struct
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
from voxel_mapper.bedrock_patch import snapshot
from voxel_mapper.public_evidence import sha

def foundation_levels(ground_block_y,wall_bottom_y,*,max_gap=3):
    gap=int(wall_bottom_y)-int(ground_block_y)-1
    return list(range(int(ground_block_y)+1,int(wall_bottom_y)))if 0<gap<=max_gap else[]

def prepare(shells,packed,current_native,output,navigation,bridge,*,osm=None):
    from amulet.level.formats.leveldb_world.interface.chunk.base_leveldb_interface import BaseLevelDBInterface
    p=json.loads(shells.read_text());a=dict(np.load(packed/'sources.npz'));records=snapshot(current_native);codec=BaseLevelDBInterface();cache={}
    def name(x,y,z):
        key=struct.pack('<ii',x//16,z//16)+b'\x2f'+struct.pack('b',y//16)
        if key not in records:return 'minecraft:air'
        if key not in cache:cache[key]=codec._load_palette_blocks(records[key][3:])[:2]
        values,palette=cache[key];return palette[int(values[x%16,y%16,z%16])].compound['name'].py_str
    protected_heritage=[]
    if osm is not None:
        from voxel_mapper.heritage_scope import protected_building_shapes
        from pyproj import Transformer
        from shapely.geometry import Point
        project=Transformer.from_crs(4326,27700,always_xy=True).transform
        protected_heritage=[g for _,g in protected_building_shapes(json.loads(osm.read_text())['features'],project)]
    columns={}
    for e in p['voxels']:
        if 'facade'not in e['basis']or e['block']!='gray_wool':continue
        key=(e['x']+2304,e['z']);old=columns.get(key)
        if old is None or e['y']<old['y']:columns[key]=e
    protected=set()
    for receipt in navigation:
        data=json.loads(receipt.read_text());points=[e['xyz']for e in data.get('placed_transitions',[])]+[e['xyz']for e in data.get('edits',[])if e.get('kind')=='mapped_step_DTM_transition_candidate']
        for x,y,z in points:
            for dy in [0,1,2]:protected.add((x,y+dy,z))
    bp=json.loads(bridge.read_text())
    for x,z in bp['all_deck_cells']:
        for dy in [0,1,2]:protected.add((x+2304,bp['deck_block_y']+dy,z))
    plants={'minecraft:oak_leaves','minecraft:fern','minecraft:short_grass','minecraft:tall_grass'};edits=[];rows=[];counts=Counter()
    for (x,z),e in columns.items():
        if protected_heritage and any(g.covers(Point(406912+x-2304+.5,343984-z-.5)) for g in protected_heritage):counts['protected_heritage_column']+=1;continue
        g=int(a['dtm_y'][z,x-2304]);bottom=e['y'];wall=name(x,bottom,z)
        if wall not in ('minecraft:gray_wool','minecraft:white_wool','minecraft:stone','minecraft:stone_bricks','minecraft:andesite','minecraft:cobblestone','minecraft:cracked_stone_bricks','minecraft:mossy_stone_bricks','minecraft:polished_andesite'):counts['missing_or_non_full_wall_base']+=1;continue
        row={'xz':[x,z],'terrain_block_y':g,'wall_bottom_y':bottom,'TOID':e['TOID']};rows.append(row);levels=foundation_levels(g,bottom)
        if not levels:row['status']='already_at_terrain_or_gap_outside_limit';counts[row['status']]+=1;continue
        support=name(x,g,z)
        if support in ('minecraft:air','minecraft:water')or support in plants or support.endswith('_slab')or support.endswith('_stairs')or support=='minecraft:grass_path':row['status']='terrain_support_requires_review';counts[row['status']]+=1;continue
        positions=[(x,y,z)for y in levels]
        if any(v in protected for v in positions):row['status']='protected_navigation_clearance';counts[row['status']]+=1;continue
        gap=[(y,name(x,y,z))for y in levels]
        if any(n not in ('minecraft:air',*plants)for y,n in gap):row['status']='already_supported_by_existing_blocks';counts[row['status']]+=1;continue
        row['status']='terrain_connected_foundation_candidate';row['gap_blocks']=len(gap);counts[row['status']]+=1
        for y,old in gap:edits.append({'xyz':[x,y,z],'before':old,'after':'minecraft:stone_bricks','states':{},'kind':'terrain_connected_inferred_foundation_plinth','TOID':e['TOID']})
    report={'operation_family':'structures','edits':edits,'foundation_columns':rows,'audit_counts':dict(counts),'source_shell_sha256':sha(shells),'terrain_sha256':sha(packed/'sources.npz'),'limitations':['Foundations are inferred visible plinths connecting mapped walls to actual terrain blocks, not surveyed underground construction.','No fill beneath bridges, protected steps, ruins/archways or non-building supports.','Existing non-plant solids retained; gaps beyond3blocks withheld.','Stone-brick plinth is a preview style, not measured foundation material.']}
    output.write_text(json.dumps(report,indent=2));print(report['audit_counts'],'blocks',len(edits))

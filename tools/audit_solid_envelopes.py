"""Verify complete native wall/roof targets, including cells not changed by patching."""
import json
from collections import Counter
from voxel_mapper.feature_continuity import NativeBlocks

def verify(wall_plan,roof_plan,native,output):
    walls=json.loads(wall_plan.read_text());roofs=json.loads(roof_plan.read_text());reader=NativeBlocks(native);badwalls=[];badroofs=[];palette=Counter()
    full_wall_blocks={'minecraft:'+name for name in ('gray_wool','white_wool','andesite','stone','stone_bricks','cracked_stone_bricks','mossy_stone_bricks','polished_andesite','cobblestone')}
    for xyz in walls['wall_envelope_targets']:
        name,states=reader.get(*xyz)
        if name not in full_wall_blocks:badwalls.append([xyz,name])
    for e in roofs['surface_targets']:
        name,states=reader.get(*e['xyz'])
        if name!=e['after'] or states!=e['states']:badroofs.append([e['xyz'],e['after'],name])
        if e['kind']!='solid_wall_to_completed_roof_join':palette[name]+=1
    report={'solid_Towers_wall_targets':len(walls['wall_envelope_targets']),'nonfull_wall_targets':badwalls,'roof_and_join_targets':len(roofs['surface_targets']),'mismatched_roof_and_join_targets':badroofs,'roof_palette':dict(palette),'supported_roof_features':len(roofs['features']),'unresolved_roof_height_cells':sum(f['invalid_height_cells'] for f in roofs['features']),'unresolved_Towers_wall_columns':sum(f['unresolved_columns'] for f in walls['features']),'terrain_conflict_proxy_cells':sum(f['terrain_conflict_proxy_cells'] for f in roofs['features']),'minecraft_client_tested':False}
    output.write_text(json.dumps(report,indent=2))
    if badwalls or badroofs:raise ValueError(f'Envelope check failed: {len(badwalls)} wall cells, {len(badroofs)} roof/join cells')
    print(report)
    return report

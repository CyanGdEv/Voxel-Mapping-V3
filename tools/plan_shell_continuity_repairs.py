"""Only add missing supported shell faces; retain previous accepted solid geometry."""
import json
from pathlib import Path
from collections import Counter

def prepare(new_shells,current_receipt,foliage_receipt,output):
    new=json.loads(new_shells.read_text());current=json.loads(current_receipt.read_text());foliage=json.loads(foliage_receipt.read_text());current_blocks={tuple(e['xyz']):e['after']for e in current['edits']};plant_blocks={tuple(e['xyz']):e['after']for e in foliage['edits']};plants={'minecraft:oak_leaves','minecraft:short_grass','minecraft:tall_grass','minecraft:fern'};edits=[];audit=[];touched=set()
    for e in new['voxels']:
        xyz=(e['x']+2304,e['y'],e['z']);audit.append({'xyz':list(xyz),'kind':e['basis'],'TOID':e['TOID']})
        before=current_blocks.get(xyz,plant_blocks.get(xyz,'minecraft:air'))
        if before!='minecraft:air'and before not in plants:continue
        edits.append({'xyz':list(xyz),'before':before,'after':'minecraft:'+e['block'],'states':{'minecraft:vertical_half':'bottom'}if e['block'].endswith('_slab')else{},'kind':e['basis'],'TOID':e['TOID']});touched.add(xyz)
    for e in foliage['edits']:
        x,y,z=e['xyz']
        if e['after']=='minecraft:tall_grass'and e['states'].get('upper_block_bit')==1 and(x,y-1,z)in touched and(x,y,z)not in touched:
            if current_blocks.get((x,y,z),e['after'])=='minecraft:tall_grass':edits.append({'xyz':[x,y,z],'before':'minecraft:tall_grass','after':'minecraft:air','states':{},'kind':'clear_orphaned_procedural_plant_half','TOID':None})
    rows=[f for f in new['features']if f['status']=='supported_shell_candidate'];report={'operation_family':'structures','edits':edits,'continuity_audit_voxels':audit,'features':new['features'],'supported_building_candidates':len(rows),'remaining_unresolved_roof_cells':sum(f['cells']-f['supported_cells']-f.get('locally_interpolated_roof_cells',0)for f in rows),'remaining_unresolved_wall_columns':sum(f['unresolved_wall_columns']for f in rows),'preserve_previous_solid_geometry':True,'counts':dict(Counter(e['kind']for e in edits)),'limitations':['Facade skin is inferred from OS footprint and supported roof/eaves heights, not measured architectural details.','Boundary supercover uses cells touched by surveyed wall lines; up to one block quantisation width.','Roof extrapolation stays within footprint, within2m of original support and a bounded consistent local plane.','Courtyards, archways, ruins and unsupported roof areas remain protected or unresolved.']}
    output.write_text(json.dumps(report,indent=2));print(report['counts']);print('unresolved roof cells',report['remaining_unresolved_roof_cells'],'wall columns',report['remaining_unresolved_wall_columns'])

"""Replace provenance-owned inferred shell additions with direct measured returns.

Only additions originally placed into air are eligible for removal. Other solids,
including pre-existing measured roofs, remain untouched. No opening gap filling.
"""
import json,struct
from pathlib import Path
from shapely.geometry import shape,Point
from shapely.ops import transform,unary_union
from pyproj import Transformer
from voxel_mapper.bedrock_patch import snapshot
from voxel_mapper.public_evidence import sha

def prepare(osm,feature_ids,receipts,measured,current_native,output):
    from amulet.level.formats.leveldb_world.interface.chunk.base_leveldb_interface import BaseLevelDBInterface
    project=Transformer.from_crs(4326,27700,always_xy=True).transform
    fs=json.loads(osm.read_text())['features']
    if set(feature_ids)-{f.get('id') for f in fs}:raise ValueError('Missing heritage scope feature')
    scope=unary_union([transform(project,shape(f['geometry'])) for f in fs if f.get('id') in feature_ids]).buffer(2)
    records=snapshot(current_native);codec=BaseLevelDBInterface();cache={};owned={}
    def block(x,y,z):
        key=struct.pack('<ii',x//16,z//16)+b'\x2f'+struct.pack('b',y//16)
        if key not in records:return 'minecraft:air',{}
        if key not in cache:cache[key]=codec._load_palette_blocks(records[key][3:])[:2]
        values,palette=cache[key];entry=palette[int(values[x%16,y%16,z%16])].compound
        return entry['name'].py_str,{k:v.py_data for k,v in entry['states'].items()}
    for receipt in receipts:
        data=json.loads(receipt.read_text())
        for e in data.get('edits',data.get('voxels',[])):
            xyz=e.get('xyz',e.get('world_xyz'))
            if xyz is None:continue
            x,y,z=xyz
            if not scope.covers(Point(406912+x-2304+.5,343984-z-.5)):continue
            before=e.get('before',e.get('previous'));after=e.get('after','minecraft:'+e.get('block','air'))
            if before=='minecraft:air' and after in ('minecraft:gray_wool','minecraft:white_wool','minecraft:white_wool_slab') and block(*xyz)[0]==after:owned[tuple(xyz)]=after
    observed={tuple(e['xyz']):e for e in json.loads(measured.read_text())['edits']}
    edits=[]
    for xyz,old in owned.items():
        desired='minecraft:gray_wool' if xyz in observed else 'minecraft:air'
        if old!=desired:edits.append({'xyz':list(xyz),'before':old,'after':desired,'states':{},'kind':'provenance_owned_inferred_shell_correction'})
    for xyz,e in observed.items():
        if xyz not in owned and block(*xyz)[0]=='minecraft:air':edits.append(e)
    report={'operation_family':'structures','edits':edits,'scope_features':list(feature_ids),'owned_inferred_additions':len(owned),'measured_voxels':len(observed),'receipt_paths':[str(p) for p in receipts],'source_hashes':{str(p):sha(p) for p in [osm,measured,*receipts]},'limitations':['Only inferred additions with recorded air predecessors are removed. Existing source geometry stays intact.','Sparse class6 observations are retained without fabricating walls, windows, arches or roofs.','Historic complex remains an incomplete measured reconstruction requiring architectural surface review.']}
    output.write_text(json.dumps(report,indent=2));print({k:v for k,v in report.items() if k not in ('edits','receipt_paths','limitations')},'edits',len(edits))

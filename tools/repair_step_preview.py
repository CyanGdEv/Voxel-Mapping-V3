"""Repair diagnostic step geometry: supported half-block rises above terrain."""
import json,zipfile
from pathlib import Path
from collections import Counter
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.bedrock_patch import extract_archive
from voxel_mapper.retaining_walls import wall_block

def step_shape(upper):
    if len(upper)==1:return ('stone_stairs',upper[0])
    return ('normal_stone_slab',None)


def prepare(cache,packed,output):
    from rasterio.features import rasterize
    from affine import Affine
    a=np.load(packed/'sources.npz');meta=json.loads((packed/'sources.json').read_text());tf=Affine(*meta['grid_transform']);height=a['dtm_y'];mask=np.zeros(height.shape,bool)
    for name in ['Topography_TopographicArea.geojson','Topography_TopographicLine.geojson']:
        fs=json.loads((cache/name).read_text())['features'];geoms=[(f['geometry'],1)for f in fs if 'Step'in str(f['properties'].get('DescriptiveTerm'))]
        mask|=rasterize(geoms,out_shape=height.shape,transform=tf,all_touched=True,dtype='uint8').astype(bool)
    # Preserve the accepted bridge corridor independently of local bare-earth DTM.
    bridge=json.loads((cache/'bridge-connection-plan.json').read_text())
    for x,z in bridge['all_deck_cells']:mask[max(0,z-1):z+2,max(0,x-1):x+2]=False
    nodes=[];unsupported=[]
    for z,x in zip(*np.where(mask)):
        if a['ground'][z,x]==13 or height[z,x]==-32768:continue
        y=int(height[z,x]);upper=[]
        for nx,nz,d in [(x+1,z,0),(x-1,z,1),(x,z+1,2),(x,z-1,3)]:
            if 0<=nz<height.shape[0]and 0<=nx<height.shape[1]and (mask[nz,nx]or a['ground'][nz,nx]in (6,7,8,9,11)):
                delta=int(height[nz,nx])-y
                if delta==1:upper.append(d)
                elif delta>1:unsupported.append([int(x),int(z),int(nx),int(nz),delta])
        if upper:
            name,direction=step_shape(upper);nodes.append({'x':int(x),'z':int(z),'ground_y':y,'block':name,'direction':direction})
    plan=json.loads((cache/'structure-placement-plan.json').read_text())
    output.write_text(json.dumps({'nodes':nodes,'old_placements':plan['placements'],'unsupported_terrain_edges':unsupported,'packed_sha256':sha(packed/'sources.npz'),'basis':'Preview stairs above supported ground; multi-direction low landings use half slabs. Not surveyed individual riser geometry.'},indent=2));print('Step transitions',len(nodes),'large terrain edges',len(unsupported))


def export(plan_path,packed,baseline,output,work):
    import amulet
    from amulet.api.block import Block
    from amulet_nbt import StringTag,IntTag,ByteTag
    from voxel_mapper.ground_preview import BLOCKS
    from voxel_mapper.raw_preview import finalize_display_heightmap
    if output.exists()or work.exists():raise ValueError('Fresh output required')
    p=json.loads(plan_path.read_text());a=np.load(packed/'sources.npz');assert sha(packed/'sources.npz')==p['packed_sha256'];identity=sha(baseline)
    extract_archive(baseline,work);w=amulet.load_level(str(work));edits=[];chunks=set();withheld=Counter()
    def get(x,y,z):return w.get_version_block(x,y,z,'minecraft:overworld',('bedrock',(1,21,120)))[0]
    def put(x,y,z,b):
        old=get(x,y,z)
        if old==b:return
        w.set_version_block(x,y,z,'minecraft:overworld',('bedrock',(1,21,120)),b);chunks.add((x//16,z//16));edits.append({'xyz':[x,y,z],'before':str(old),'after':str(b)})
    placed=[]
    wall_receipt=baseline.with_name('Alton_Gardens_Retaining_Walls.json')
    inferred_wall_positions={tuple(e['xyz'])for e in json.loads(wall_receipt.read_text())['edits']}
    boundary_positions={(e['x']+2304,e['y']+1,e['z'])for e in p['old_placements']if e['role']=='obstructing_boundary'}
    try:
        for e in p['old_placements']:
            x,z=e['x']+2304,e['z'];y=e['y']
            if e['role']=='steps':
                b=get(x,y,z)
                if b.namespaced_name in ('minecraft:orange_wool','minecraft:stone_stairs'):put(x,y,z,Block('minecraft',BLOCKS[int(a['ground'][z,e['x']])]))
            elif e['role']=='obstructing_boundary':
                b=get(x,y+1,z)
                if b.namespaced_name=='minecraft:light_gray_wool':put(x,y+1,z,Block('minecraft',wall_block(x,y+1,z)))
        for e in p['nodes']:
            x,z=e['x']+2304,e['z'];y=e['ground_y']+1
            # Mapped steps take precedence over inferred wall/diagnostic boundary geometry.
            for yy in [y,y+1,y+2]:
                if (x,yy,z)in inferred_wall_positions|boundary_positions:
                    b=get(x,yy,z)
                    if b.namespaced_name not in ('minecraft:air','minecraft:white_wool','minecraft:blue_wool'):put(x,yy,z,Block('minecraft','air'))
            if get(x,y,z).namespaced_name!='minecraft:air' or get(x,y+1,z).namespaced_name!='minecraft:air' or get(x,y+2,z).namespaced_name!='minecraft:air':withheld['obstructed_transition']+=1;continue
            support=get(x,y-1,z)
            if support.namespaced_name in ('minecraft:air','minecraft:water'):withheld['unsupported_transition']+=1;continue
            props={'minecraft:vertical_half':StringTag('bottom')}if e['block']=='normal_stone_slab'else{'weirdo_direction':IntTag(e['direction']),'upside_down_bit':ByteTag(0)}
            put(x,y,z,Block('minecraft',e['block'],props));placed.append(dict(e,xyz=[x,y,z]))
        for cx,cz in chunks:
            c=w.get_chunk(cx,cz,'minecraft:overworld');finalize_display_heightmap(c);c.changed=True
        w.save()
    finally:w.close()
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6)as archive:
        for f in sorted(work.rglob('*')):
            if f.is_file()and not f.name.endswith('.lock'):archive.write(f,f.relative_to(work))
    check=work.with_name(work.name+'-check');extract_archive(output,check);w=amulet.load_level(str(check))
    try:
        final_edits={tuple(e['xyz']):e for e in edits}
        for e in final_edits.values():
            b=get(*e['xyz'])
            if str(b)!=e['after']:raise ValueError('Native edit differs')
        for e in placed:
            x,y,z=e['xyz']
            if any(get(x,yy,z).namespaced_name!='minecraft:air'for yy in [y+1,y+2]):raise ValueError('Headroom differs')
    finally:w.close()
    assert sha(baseline)==identity
    report={'edits':edits,'placed_transitions':placed,'counts':dict(Counter(e['block']for e in placed)),'native_edit_checks':len(edits),'withheld':dict(withheld),'unsupported_terrain_edges':p['unsupported_terrain_edges'],'baseline_preserved':True,'output_sha256':sha(output),'minecraft_client_tested':False,'limitations':['Large terrain jumps or native obstacles remain unresolved; not every staircase is certified walkable.','DTM-based stair/slab transitions are inferred preview geometry.','Remaining light-grey boundary markers receive the requested texture at their existing height; they are not verified retaining walls.']}
    output.with_suffix('.json').write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items()if k not in ('edits','placed_transitions','unsupported_terrain_edges')},indent=2))

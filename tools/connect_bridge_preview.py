"""Connect a bounded bridge candidate across LiDAR-supported mapped approaches."""
import json,zipfile
from pathlib import Path
from collections import deque
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.bedrock_patch import extract_archive


def connected(cells,start,end):
    seen={tuple(start)};queue=deque(seen)
    while queue:
        x,z=queue.popleft()
        if (x,z)==tuple(end):return True
        for p in [(x+1,z),(x-1,z),(x,z+1),(x,z-1)]:
            if p in cells and p not in seen:seen.add(p);queue.append(p)
    return False


def plan(source,packed,dsm,output):
    import rasterio
    from rasterio.features import rasterize
    from shapely.geometry import LineString,mapping
    from affine import Affine
    meta=json.loads((packed/'sources.json').read_text());arrays=np.load(packed/'sources.npz');terrain=arrays['dtm_y'];ground=arrays['ground'];tf=Affine(*meta['grid_transform'])
    original=json.loads(source.read_text());bridge=[e for e in original['placements']if e['role']=='bridge_deck_candidate']
    pts=np.array([[e['x'],e['z']]for e in bridge]);centre=pts.mean(0);_,_,axes=np.linalg.svd(pts-centre);axis=axes[0];y=bridge[0]['deck_block_y'];anchors=[]
    for sign in [-1,1]:
        for distance in range(4,21):
            x,z=np.round(centre+sign*axis*distance).astype(int)
            if terrain[z,x]==y and ground[z,x]in (6,7,8,9,11):anchors.append((int(x),int(z)));break
        else:raise ValueError('No bounded mapped terrain anchor')
    line=LineString([tf*(x+.5,z+.5)for x,z in anchors]).buffer(1.5,cap_style=1)
    mask=rasterize([(mapping(line),1)],out_shape=terrain.shape,transform=tf,dtype='uint8')
    with rasterio.open(dsm)as f:
        if f.transform!=tf or f.shape!=terrain.shape:raise ValueError('DSM grid differs')
        surface=f.read(1,masked=True)-meta['vertical_offset_m']
    cells={(e['x'],e['z'])for e in bridge};extension=[]
    for z,x in zip(*np.where(mask)):
        key=(int(x),int(z))
        if key in cells:continue
        # Require mapped approach, measured continuous elevated surface and no terrain excavation.
        if ground[z,x]not in (6,7,8,9,11)or np.ma.is_masked(surface[z,x])or abs(float(surface[z,x])-(y+1))>.75 or terrain[z,x]>y:continue
        cells.add(key);extension.append({'x':int(x),'z':int(z),'y':y,'dsm_surface_local':float(surface[z,x])})
    if not connected(cells,*anchors):raise ValueError('Supported approach corridor remains disconnected')
    report={'schema':'lidar-supported-bridge-connection-v1','baseline_terrain_sha256':sha(packed/'sources.npz'),'dsm_sha256':sha(dsm),'anchors':anchors,'deck_block_y':y,'original_cells':len(bridge),'extension_cells':extension,'all_deck_cells':[list(p)for p in sorted(cells)],'four_neighbour_connected':True,'limitations':['Approach width is a 3m inspection corridor inside mapped paving, not independently surveyed bridge width.','Extensions are inferred from continuous DSM surfaces and mapped approaches; no support/rail inference.']}
    output.write_text(json.dumps(report,indent=2));print('Anchors',anchors,'extension cells',len(extension))


def apply(plan_path,baseline,output,work):
    import amulet
    from amulet.api.block import Block
    from voxel_mapper.raw_preview import finalize_display_heightmap
    if output.exists()or work.exists():raise ValueError('Fresh derivative paths required')
    identity=sha(baseline);p=json.loads(plan_path.read_text());extract_archive(baseline,work);w=amulet.load_level(str(work));changes=[];cleared_markers=[];chunks=set();y=p['deck_block_y']
    try:
        for e in p['extension_cells']:
            x,z=e['x']+2304,e['z'];old,_=w.get_version_block(x,y,z,'minecraft:overworld',('bedrock',(1,21,120)))
            if old.namespaced_name not in ('minecraft:air','minecraft:stone','minecraft:white_wool','minecraft:light_gray_wool','minecraft:orange_wool'):raise ValueError('Unexpected native conflict')
            for yy in [y+1,y+2]:
                b,_=w.get_version_block(x,yy,z,'minecraft:overworld',('bedrock',(1,21,120)))
                if b.namespaced_name=='minecraft:light_gray_wool':
                    w.set_version_block(x,yy,z,'minecraft:overworld',('bedrock',(1,21,120)),Block('minecraft','air'));cleared_markers.append({'xyz':[x,yy,z],'before':b.namespaced_name,'reason':'Diagnostic boundary marker conflicts with LiDAR-supported bridge approach'})
                elif b.namespaced_name!='minecraft:air':raise ValueError('Approach headroom obstructed: '+b.namespaced_name+str((x,yy,z)))
            w.set_version_block(x,y,z,'minecraft:overworld',('bedrock',(1,21,120)),Block('minecraft','blue_wool'));chunks.add((x//16,z//16));changes.append(dict(e,before=old.namespaced_name))
        for cx,cz in chunks:
            c=w.get_chunk(cx,cz,'minecraft:overworld');finalize_display_heightmap(c);c.changed=True
        w.save()
    finally:w.close()
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6)as z:
        for f in sorted(work.rglob('*')):
            if f.is_file()and not f.name.endswith('.lock'):z.write(f,f.relative_to(work))
    check=work.with_name(work.name+'-check');extract_archive(output,check);w=amulet.load_level(str(check));walkable=set()
    try:
        for x,z in p['all_deck_cells']:
            blocks=[w.get_version_block(x+2304,yy,z,'minecraft:overworld',('bedrock',(1,21,120)))[0].namespaced_name for yy in [y,y+1,y+2]]
            if blocks[0]!='minecraft:air'and blocks[1:]==['minecraft:air','minecraft:air']:walkable.add((x,z))
        if not connected(walkable,*p['anchors']):raise ValueError('Exported bridge not walkable')
        for x,z in p['anchors']:
            if (x,z)not in walkable:raise ValueError('Anchor does not meet deck')
    finally:w.close()
    assert sha(baseline)==identity
    output.with_suffix('.json').write_text(json.dumps(dict(p,changes=changes,cleared_diagnostic_markers=cleared_markers,native_walkability_verified=True,headroom_blocks=2,output_sha256=sha(output),baseline_preserved=True,minecraft_client_tested=False),indent=2))
    print('Verified connected native deck and both anchors:',len(walkable),'cells')

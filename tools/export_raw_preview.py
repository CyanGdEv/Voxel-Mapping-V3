"""Add a diagnostic source/model atlas beside an unchanged baseline using Amulet.

Run in the pinned Bedrock runtime, after prepare_raw_preview in the GIS runtime.
This is an explicitly diagnostic derivative, never an accepted repair plan.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import zipfile

import numpy as np

from voxel_mapper.bedrock_patch import extract_archive,snapshot
from voxel_mapper.raw_preview import BLOCKS,place_surface,colour,finalize_display_heightmap,validate_point_payload,point_voxel_position,validate_preview_identity


def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def add_points(chunk,arrays,start,end,block_ids):
    y=arrays['point_y'][start:end];x=arrays['point_x'][start:end];z=arrays['point_z'][start:end]
    colours=arrays['point_colour'][start:end]
    for cy in np.unique(y//16):
        section=chunk.blocks.get_sub_chunk(int(cy)).copy();take=y//16==cy
        section[x[take],y[take]%16,z[take]]=block_ids[colours[take]]
        chunk.blocks.add_sub_chunk(int(cy),section)


def export(packed,baseline,output,work,report_path,*,layout=None,allow_model_preview=False):
    import amulet
    from amulet.api.block import Block
    from amulet_nbt import StringTag,IntTag
    if output.exists() or work.exists() or report_path.exists():raise ValueError('Use fresh world, work and report paths')
    meta=json.loads((packed/'sources.json').read_text())
    validate_preview_identity(packed,meta,allow_model_preview=allow_model_preview)
    arrays=dict(np.load(packed/'sources.npz',allow_pickle=False))
    h,w=meta['shape']
    if h%16 or w%16 or w*h>4_000_000:raise ValueError('Bounded aligned crop required')
    stride_x=((w+255)//256)*256+256;stride_z=((h+127)//128)*128+128
    # Baseline extents are checked below before any creation. Atlas translations
    # are layout offsets only; all six views retain one metre per block.
    views=[('RAW RETURNS + AERIAL','rgb','dtm_y',stride_x,0,True),
           ('DSM OBSERVED SURFACE','rgb','dsm_y',2*stride_x,0,False),
           ('SATELLITE LAND COVER','landcover','dtm_y',stride_x,stride_z,False),
           ('GIS CONTEXT MAP','gis','dtm_y',2*stride_x,stride_z,False),
           ('RAW GROUND INTENSITY','intensity','dtm_y',stride_x,2*stride_z,False),
           ('REVIEWED GROUND LABELS','reviewed','dtm_y',2*stride_x,2*stride_z,False)]
    if layout is not None:
        views=[(v['title'],v['role'],v.get('height_role','dtm_y'),v['x_offset'],v['z_offset'],v.get('points',False)) for v in layout['views']]
        if not 1<=len(views)<=32:raise ValueError('Display view budget exceeded')
        for title,role,hr,ox,oz,points in views:
            if type(points) is not bool:raise ValueError('Explicit boolean point overlay required')
            if type(ox) is not int or type(oz) is not int or ox%16 or oz%16:raise ValueError('Chunk-aligned integer view offsets required')
            if arrays[role].shape!=(h,w) or arrays[hr].shape!=(h,w):raise ValueError('Display layer shape differs')
            if arrays[role].dtype!=np.uint8 or np.any(arrays[role]>=len(BLOCKS)):raise ValueError('Unsupported display palette')
    if any(v[5] for v in views):validate_point_payload(arrays,w,h)
    extract_archive(baseline,work)
    original=snapshot(work)
    world=amulet.load_level(str(work));dim='minecraft:overworld'
    existing=set(world.all_chunk_coords(dim));allowed=set();platforms=[];samples=[];written=0;surface_counts={}
    translator=world.translation_manager.get_version('bedrock',tuple(world.level_wrapper.version[:3])).block
    native=[Block('minecraft',b) for b in BLOCKS]
    universal=[translator.to_universal(b)[0] for b in native]
    if any(b.namespace!='universal_minecraft' for b in universal):raise ValueError('Unsupported display palette translation')
    starts=np.searchsorted(arrays['point_chunk'],np.arange((w//16)*(h//16)+1))
    try:
        for title,role,height_role,ox,oz,points in views:
            footprint={(ox//16+x,oz//16+z) for z in range(h//16) for x in range(w//16)}
            if footprint&existing or footprint&allowed:raise ValueError('Atlas overlaps existing or other view chunks')
            allowed |= footprint;surface_counts[title]=int(np.count_nonzero(arrays[height_role]!=-32768))
            print('Writing '+title,flush=True)
            for cz in range(h//16):
                for cx in range(w//16):
                    c=world.create_chunk(ox//16+cx,oz//16+cz,dim)
                    ids=np.array([c.block_palette.get_add_block(b) for b in universal],np.uint32)
                    zz,xx=cz*16,cx*16
                    heights=arrays[height_role][zz:zz+16,xx:xx+16]
                    palette=arrays[role][zz:zz+16,xx:xx+16]
                    place_surface(c,heights,palette,ids)
                    if points:
                        i=cz*(w//16)+cx;add_points(c,arrays,int(starts[i]),int(starts[i+1]),ids)
                    finalize_display_heightmap(c);c.changed=True;written+=1
                    if written%512==0:world.save();world.purge();print('chunks '+str(written),flush=True)
                    # Independent reopen checks chosen non-point surface samples.
                    if not points and cx%32==0 and cz%16==0 and heights[8,8]!=-32768:
                        samples.append(([ox+xx+8,int(heights[8,8]),oz+zz+8],BLOCKS[int(palette[8,8])]))
            # A long, simple white/black direction marker at each view's north edge.
            # Text itself is supplied by the external labelled map and coordinate guide.
            for cx in range(4):
                key=(ox//16+cx,oz//16-2)
                if key in existing or key in allowed:raise ValueError('Marker overlaps protected chunks')
                allowed.add(key);c=world.create_chunk(*key,dim)
                ids=np.array([c.block_palette.get_add_block(b) for b in universal],np.uint32)
                heights=np.full((16,16),125,np.int16)
                palette=np.full((16,16),colour('black'),np.uint8);palette[::4,:]=colour('white')
                place_surface(c,heights,palette,ids);finalize_display_heightmap(c);c.changed=True
        # Spawn on an explicitly artificial viewing platform, not inferred terrain.
        spawn=layout.get('spawn_xyz',[views[0][3]+32,128,views[0][4]-24]) if layout is not None else [stride_x+32,160,-40]
        for cx in range(2 if layout is None else 0):
            key=(stride_x//16+1+cx,-3)
            if key in existing or key in allowed:raise ValueError('Spawn overlaps protected chunks')
            allowed.add(key);c=world.create_chunk(*key,dim)
            platforms.append(list(key))
            ids=np.array([c.block_palette.get_add_block(b) for b in universal],np.uint32)
            place_surface(c,np.full((16,16),158,np.int16),np.full((16,16),colour('white'),np.uint8),ids)
            finalize_display_heightmap(c);c.changed=True
        tag=world.level_wrapper.root_tag.compound
        display_name=layout.get('name','Public evidence atlas') if layout is not None else 'Alton Towers - RAW Sources - No AI'
        tag['LevelName']=StringTag(display_name)
        for axis,value in zip('XYZ',spawn):tag['Spawn'+axis]=IntTag(value)
        tag['GameType']=IntTag(1);tag['Difficulty']=IntTag(0)
        tag['randomtickspeed']=IntTag(0)
        world.save()
    finally:world.close()
    # Copying and adding new chunks must preserve every original logical record.
    after=snapshot(work)
    if any(after.get(k)!=v for k,v in original.items()):raise ValueError('An original database record changed')
    added=set(after)-set(original)
    for k in added:
        if len(k) not in (9,10) or struct.unpack('<ii',k[:8]) not in allowed:
            raise ValueError('Unexpected non-atlas database record')
    # Use the existing archive/snapshot utilities, and Amulet's actual world codec.
    (work/'levelname.txt').write_text(display_name)
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(work.rglob('*')):
            if p.is_file() and not p.name.endswith('.lock'):z.write(p,p.relative_to(work))
    # Re-extract the deliverable, compare the complete database, then independently
    # reopen it through Amulet (rather than verifying only in-memory arrays).
    check=work.with_name(work.name+'-export-check')
    if check.exists():raise ValueError('Fresh verification path required')
    extract_archive(output,check)
    if snapshot(check)!=after:raise ValueError('Exported database did not reproduce exactly')
    reopened=amulet.load_level(str(check));checked=0
    try:
        for xyz,expected in samples:
            block,_=reopened.get_version_block(*xyz,dim,('bedrock',(1,21,120)))
            if block.base_name!=expected:raise ValueError('Reopened source surface differs at '+str(xyz))
            checked+=1
        # Sample raw-return voxels throughout the complete sorted cloud.
        for view in views:
            if not view[5] or not len(arrays['point_y']):continue
            for i in np.linspace(0,len(arrays['point_y'])-1,128,dtype=int):
                xyz=point_voxel_position(arrays,i,w,view[3:5])
                block,_=reopened.get_version_block(*xyz,dim,('bedrock',(1,21,120)))
                if block.base_name!=BLOCKS[int(arrays['point_colour'][i])]:raise ValueError('Reopened raw-return voxel differs')
                checked+=1
    finally:reopened.close()
    result={'schema':'native-experimental-model-atlas-v1' if meta['model_inference'] else 'native-untrained-source-atlas-v1','baseline_sha256':sha(baseline),'source_payload_sha256':meta['payload_sha256'],
        'output_sha256':sha(output),'output_bytes':output.stat().st_size,'original_records_preserved':len(original),
        'original_records_changed':0,'added_native_records':len(added),'added_chunks':len(allowed),
        'independently_reopened_block_checks':checked,'surface_cells_per_view':surface_counts,
        'platform_chunks_added':platforms,
        'views':[{'title':v[0],'role':v[1],'height_role':v[2],'points':v[5],'x_offset':v[3],'z_offset':v[4],'source_shape':[h,w]} for v in views],
        'spawn_xyz':spawn,'model_inference':meta['model_inference'],'geometry_inference':meta.get('geometry_inference',False),'semantic_review':meta.get('semantic_review',False),'production_repair':False,'minecraft_client_tested':False,
        'limitations':['Metre-quantized source display, not final material reconstruction.',
            'One-block terrain skin; no soil depth, building walls or missing vegetation invented.',
            'GIS overlaps use display precedence; individual source masks remain in payload.',
            'Player records preserved: an existing imported player may retain its old position; use supplied teleport coordinates.',
            'Source dates/resolutions differ; aerial RGB licence/acquisition scope remains unknown.']}
    if meta['model_inference']:
        result['model_artifacts']=meta['model_artifacts']
        result['limitations'].append('Unaccepted local model predictions; no reviewed foliage negatives or independent-area accuracy. Not physical track materials.')
    if meta.get('geometry_inference'):
        result['limitations'].append(meta.get('geometry_policy','This view includes inferred short connections and unresolved semantic colour highlights for review; none are accepted production repairs.'))
    if meta.get('semantic_review'):
        result['limitations'].append('Semantic colours encode reviewed annotations and, where enabled, unaccepted predictions; not physical construction materials. Existing reference records are preserved.')
    report_path.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2),flush=True)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('packed','baseline','output','work','report'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--layout',type=Path,help='Explicit bounded contextual display views; never production reconstruction')
    p.add_argument('--allow-model-preview',action='store_true',help='Explicitly permit hash-bound unaccepted model overlays in new diagnostic chunks')
    a=p.parse_args();export(a.packed,a.baseline,a.output,a.work,a.report,layout=json.loads(a.layout.read_text()) if a.layout else None,allow_model_preview=a.allow_model_preview)

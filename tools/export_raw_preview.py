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
from voxel_mapper.raw_preview import BLOCKS,place_surface,colour,finalize_display_heightmap,validate_point_payload,point_voxel_position,validate_preview_identity,source_anchor_blocks


def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def add_points(chunk,arrays,start,end,block_ids):
    y=arrays['point_y'][start:end];x=arrays['point_x'][start:end];z=arrays['point_z'][start:end]
    colours=arrays['point_colour'][start:end]
    for cy in np.unique(y//16):
        section=chunk.blocks.get_sub_chunk(int(cy)).copy();take=y//16==cy
        section[x[take],y[take]%16,z[take]]=block_ids[colours[take]]
        chunk.blocks.add_sub_chunk(int(cy),section)


def export(packed,baseline,output,work,report_path,*,layout=None,allow_model_preview=False,ground_only=False):
    import amulet
    from amulet.api.block import Block
    from amulet_nbt import StringTag,IntTag,ByteTag
    if output.exists() or work.exists() or report_path.exists():raise ValueError('Use fresh world, work and report paths')
    meta=json.loads((packed/'sources.json').read_text())
    validate_preview_identity(packed,meta,allow_model_preview=allow_model_preview)
    arrays=dict(np.load(packed/'sources.npz',allow_pickle=False))
    h,w=meta['shape']
    palette_names=BLOCKS
    if ground_only:
        from voxel_mapper.ground_preview import BLOCKS as GROUND_BLOCKS,fill_ground_support
        if meta.get('preview_kind')!='ground_only_natural_materials' or meta.get('block_palette')!=GROUND_BLOCKS or layout is None:
            raise ValueError('Explicit ground-only schema/layout required')
        if len(layout['views'])!=1 or layout.get('direction_markers',True) or any(v.get('points',False)for v in layout['views']):
            raise ValueError('Ground-only world must have one surface and no overlays/markers')
        palette_names=GROUND_BLOCKS
    elif 'block_palette'in meta:
        raise ValueError('Custom natural palette requires explicit ground-only mode')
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
            if arrays[role].dtype!=np.uint8 or np.any(arrays[role]>=len(palette_names)):raise ValueError('Unsupported display palette')
    if any(v[5] for v in views):validate_point_payload(arrays,w,h)
    baseline_identity=sha(baseline)
    extract_archive(baseline,work)
    intentionally_omitted=0
    if ground_only:
        import shutil,leveldb
        intentionally_omitted=len(snapshot(work))
        shutil.rmtree(work/'db')  # Fresh working copy only; source archive is immutable.
        seed=leveldb.LevelDB(str(work/'db'),create_if_missing=True);seed.close()
    original=snapshot(work)
    world=amulet.load_level(str(work));dim='minecraft:overworld'
    existing=set(world.all_chunk_coords(dim));allowed=set();platforms=[];samples=[];written=0;surface_counts={}
    translator=world.translation_manager.get_version('bedrock',tuple(world.level_wrapper.version[:3])).block
    native=[Block('minecraft',b,{'liquid_depth':IntTag(0)}if b=='water'else {}) for b in palette_names]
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
                    if ground_only:
                        fill_ground_support(c,heights,meta['ground_profile']['base_y'],ids[palette_names.index('stone')])
                    place_surface(c,heights,palette,ids)
                    if points:
                        i=cz*(w//16)+cx;add_points(c,arrays,int(starts[i]),int(starts[i+1]),ids)
                    finalize_display_heightmap(c);c.changed=True;written+=1
                    if written%512==0:world.save();world.purge();print('chunks '+str(written),flush=True)
                    # Independent reopen checks chosen non-point surface samples.
                    if not points and cx%32==0 and cz%16==0 and heights[8,8]!=-32768:
                        samples.append(([ox+xx+8,int(heights[8,8]),oz+zz+8],palette_names[int(palette[8,8])]))
            # A long, simple white/black direction marker at each view's north edge.
            # Text itself is supplied by the external labelled map and coordinate guide.
            for cx in range(4 if layout is None or layout.get('direction_markers',True)else 0):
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
        if ground_only:
            tag['domobspawning']=ByteTag(0);tag['Generator']=IntTag(5)
            if 'FlatWorldLayers'not in tag:
                tag['FlatWorldLayers']=StringTag(json.dumps({'biome_id':1,'block_layers':[],'encoding_version':6,'preset_id':None,'structure_options':None,'world_version':'version.post_1_18'},separators=(',',':')))
        world.save()
    finally:world.close()
    if ground_only:
        import leveldb
        compact=leveldb.LevelDB(str(work/'db'),create_if_missing=False)
        try:compact.compact()
        finally:compact.close()
    # Copying and adding new chunks must preserve every original seed record.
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
        'platform_chunks_added':platforms,'direction_markers_added':layout is None or layout.get('direction_markers',True),
        'views':[{'title':v[0],'role':v[1],'height_role':v[2],'points':v[5],'x_offset':v[3],'z_offset':v[4],'source_shape':[h,w]} for v in views],
        'spawn_xyz':spawn,'model_inference':meta['model_inference'],'geometry_inference':meta.get('geometry_inference',False),'semantic_review':meta.get('semantic_review',False),'production_repair':False,'minecraft_client_tested':False,
        'limitations':['Metre-quantized source display, not final material reconstruction.',
            'One-block terrain skin; no soil depth, building walls or missing vegetation invented.',
            'GIS overlaps use display precedence; individual source masks remain in payload.',
            'Player records preserved: an existing imported player may retain its old position; use supplied teleport coordinates.',
            'Source dates/resolutions differ; aerial RGB licence/acquisition scope remains unknown.']}
    if sha(baseline)!=baseline_identity:raise ValueError('Source template archive changed')
    if ground_only:
        result.update(schema='native-ground-only-preview-v1',standalone=True,source_template_preserved=True,source_records_intentionally_omitted=intentionally_omitted,ground_profile=meta['ground_profile'],block_palette=palette_names,trees_buildings_rides_included=False,limitations=meta['limitations'])
    if meta['model_inference']:
        result['model_artifacts']=meta['model_artifacts']
        result['limitations'].append('Unaccepted local model predictions; no reviewed foliage negatives or independent-area accuracy. Not physical track materials.')
    if meta.get('geometry_inference') and not ground_only:
        result['limitations'].append(meta.get('geometry_policy','This view includes inferred short connections and unresolved semantic colour highlights for review; none are accepted production repairs.'))
    if meta.get('semantic_review'):
        result['limitations'].append('Semantic colours encode reviewed annotations and, where enabled, unaccepted predictions; not physical construction materials. Existing reference records are preserved.')
    report_path.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2),flush=True)
    return result


def append_surface_preview(packed,baseline,output,work,report_path,audit,*,allow_unaccepted=False,source_offset=(2304,0)):
    """Append inferred surfaces to *air only* in a fresh diagnostic world copy.

    Uses the existing Amulet native codec; never widens production patch gates.
    Complete affected arrays/heights and every unrelated record are verified.
    """
    import collections
    import leveldb
    from amulet.level.formats.leveldb_world.interface.chunk.base_leveldb_interface import BaseLevelDBInterface
    from amulet_nbt import NamedTag,CompoundTag,StringTag,IntTag
    if not allow_unaccepted:raise ValueError('Explicit unaccepted surface preview opt-in required')
    if any(p.exists() for p in (output,work,report_path)):raise ValueError('Fresh preview output/work/report paths required')
    meta=json.loads((packed/'sources.json').read_text());receipt=json.loads((audit/'report.json').read_text())
    validate_preview_identity(packed,meta)
    if receipt['production_repair'] is not False or receipt['model_inference'] is not False or receipt['geometry_inference'] is not True:
        raise ValueError('Only unaccepted geometric surface previews supported')
    if sha(audit/'proposals.json')!=receipt['proposals_sha256'] or receipt['source_hashes']['raw']!=meta['payload_sha256']:
        raise ValueError('Surface evidence identity mismatch')
    rows=json.loads((audit/'proposals.json').read_text())
    if not 1<=len(rows)<=100000:raise ValueError('Bounded nonempty surface proposals required')
    if len(source_offset)!=2 or any(type(v)is not int or v%16 for v in source_offset):raise ValueError('Native source offset required')
    h,w=meta['shape'];edits=[]
    for row in rows:
        if row['geometry_type']!='inferred' or row['accepted_for_block_edits'] is not False or row['status']!='unaccepted_surface_preview':
            raise ValueError('Unaccepted inference provenance required')
        x,y,z=row['voxel']
        if any(type(v)is not int for v in (x,y,z)) or not 0<=x<w or not 0<=z<h or not -64<=y<320:raise ValueError('Surface outside source grid')
        if row['surface'] not in ('roof','wall'):raise ValueError('Unsupported surface role')
        edits.append(dict(row,xyz=[x+source_offset[0],y,z+source_offset[1]],after='minecraft:'+('cyan_concrete'if row['surface']=='roof'else'orange_concrete')))
    if len({tuple(e['xyz'])for e in edits})!=len(edits):raise ValueError('Duplicate surface position')
    baseline_identity=sha(baseline)
    if receipt.get('baseline_world_sha256',baseline_identity)!=baseline_identity:raise ValueError('Surface audit baseline identity differs')
    extract_archive(baseline,work);original=snapshot(work);codec=BaseLevelDBInterface.__new__(BaseLevelDBInterface);cache={}
    import amulet
    probe=amulet.load_level(str(work))
    try:minimum_y=int(probe.bounds('minecraft:overworld').min_y)
    finally:probe.close()
    if minimum_y!=-64:raise ValueError('Preview height encoding requires minimum world Y=-64')
    # Amulet's read-only bounds probe can refresh level metadata on close. Restore
    # original non-database bytes before exporting this append-only derivative.
    with zipfile.ZipFile(baseline)as source:
        asset_names={n for n in source.namelist()if not n.startswith('db/')and not n.endswith('/')}
        for path in work.rglob('*'):
            if path.is_file()and path.relative_to(work).parts[0]!='db'and path.relative_to(work).as_posix()not in asset_names:path.unlink()
        for name in asset_names:(work/name).write_bytes(source.read(name))
    def decode(key):
        if key not in cache:
            raw=original.get(key)
            if raw is None:cache[key]=None
            else:
                if raw[:2]!=b'\x09\x01':raise ValueError('Unsupported native surface storage')
                values,palette,tail=codec._load_palette_blocks(raw[3:])
                if tail:raise ValueError('Secondary storage protected')
                cache[key]=(values,palette)
        return cache[key]
    def subkey(x,y,z):return struct.pack('<ii',x//16,z//16)+b'\x2f'+struct.pack('b',y//16)
    def block_at(x,y,z):
        pair=decode(subkey(x,y,z))
        return 'minecraft:air' if pair is None else pair[1][int(pair[0][x%16,y%16,z%16])].compound['name'].py_str
    accepted=[];withheld=collections.Counter()
    context_arrays=dict(np.load(packed/'sources.npz',allow_pickle=False)) if any('anchor_expected_blocks'in e for e in edits)else None
    for e in edits:
        if e.get('source_feature') is None:
            withheld['unmapped_surface_requires_review']+=1;continue
        x,y,z=e['xyz'];prefix=struct.pack('<ii',x//16,z//16)
        if prefix+b'\x2b'not in original or prefix+b'\x31'in original:
            withheld['missing_chunk_or_block_entity']+=1;continue
        if block_at(x,y,z)!='minecraft:air':withheld['occupied_before']+=1;continue
        # Every triangle is bound to original measured source positions. Mixed
        # context needs an explicit source-palette proof and class-6 plane seeds.
        anchors=np.floor(np.round(np.asarray(e['anchor_xyz']),8)).astype(int);anchors[:,[0,2]]+=source_offset
        if anchors.shape!=(3,3):raise ValueError('Three measured triangle anchors required')
        expected=e.get('anchor_expected_blocks')
        if expected is None:expected=['minecraft:white_concrete']*len(anchors)
        else:
            if expected!=source_anchor_blocks(context_arrays,w,h,e['anchor_xyz']):raise ValueError('Source-context anchor proof differs')
            seeds=np.asarray(e.get('plane_seed_xyz',[]),float)
            if seeds.ndim!=2 or seeds.shape[1]!=3 or not 4<=len(seeds)<=64:raise ValueError('Original building-plane seeds required')
            if any(name!='minecraft:white_concrete'for name in source_anchor_blocks(context_arrays,w,h,seeds)):raise ValueError('Plane seed lacks pure source-class-6 evidence')
            sv=np.floor(np.round(seeds,8)).astype(int)
            if len(np.unique(sv,axis=0))<4:raise ValueError('Distinct original building-plane seeds required')
            sv[:,[0,2]]+=source_offset
            if any(block_at(*map(int,p))!='minecraft:white_concrete'for p in sv):
                withheld['plane_seed_changed']+=1;continue
        if len(expected)!=len(anchors)or any(block_at(*map(int,a))!=name for a,name in zip(anchors,expected)):
            withheld['source_anchor_changed_or_registration_mismatch']+=1;continue
        accepted.append(e)
    # 'accepted' here means passed *preview preconditions*, never accepted evidence.
    if not accepted:raise ValueError('No surface passed native preview preconditions')
    grouped=collections.defaultdict(list)
    for e in accepted:grouped[subkey(*e['xyz'])].append(e)
    changes={};expected={}
    for key,group in grouped.items():
        pair=decode(key)
        if pair is None:
            prefix=key[:8]+b'\x2f';near=next((k for k in original if len(k)==10 and k[:9]==prefix),None)
            if near is None:raise ValueError('No native source palette for missing subchunk')
            version=int(decode(near)[1][0].compound['version'].py_int)
            palette=[NamedTag(CompoundTag({'name':StringTag('minecraft:air'),'states':CompoundTag({}),'version':IntTag(version)}))]
            before=np.zeros((16,16,16),np.uint32);header=b'\x09\x01'+key[9:10]
        else:
            before,palette=pair;palette=list(palette);header=original[key][:3]
        values=before.copy();names=[p.compound['name'].py_str for p in palette]
        version=int(palette[0].compound['version'].py_int)
        for e in group:
            if e['after']not in names:
                names.append(e['after']);palette.append(NamedTag(CompoundTag({'name':StringTag(e['after']),'states':CompoundTag({}),'version':IntTag(version)})))
            x,y,z=e['xyz'];values[x%16,y%16,z%16]=names.index(e['after'])
        raw=header+codec._save_palette_subchunk(values,palette)
        final,pp,tail=codec._load_palette_blocks(raw[3:])
        if tail or not np.array_equal(values,final):raise ValueError('Surface codec roundtrip failed')
        changed=set(map(tuple,np.argwhere(final!=before)))
        requested={(e['xyz'][0]%16,e['xyz'][1]%16,e['xyz'][2]%16)for e in group}
        if changed!=requested:raise ValueError('Unrequested native block difference')
        changes[key]=raw;expected[key]=values
    affected={k[:8]for k in grouped};height_changes=0;all_after=original.copy()
    all_after.update(changes)
    subchunks=collections.defaultdict(list)
    for key in all_after:
        if len(key)==10 and key[8]==47:subchunks[key[:8]].append(key)
    height_prefixes={k[:8]for k in original if len(k)==9 and k[8]==43}
    previous_height_encodings=collections.Counter();height_columns_checked=0
    for prefix in height_prefixes:
        top=np.full((16,16),-65,np.int16);oldtop=top.copy()
        for key in subchunks[prefix]:
            if all_after[key][:2]!=b'\x09\x01':raise ValueError('Unsupported storage in height audit')
            values,palette,tail=codec._load_palette_blocks(all_after[key][3:])
            if tail:raise ValueError('Unsupported storage in height audit')
            cy=struct.unpack('b',key[9:])[0]
            if not -4<=cy<20:raise ValueError('Source subchunk outside verified world bounds')
            air=np.array([p.compound['name'].py_str=='minecraft:air'for p in palette])
            np.maximum(top,np.max(np.where(~air[values],np.arange(16)[None,:,None]+16*cy,-65),axis=1),out=top)
            before_pair=decode(key)
            if before_pair is not None:
                before_values,before_palette=before_pair
                before_air=np.array([p.compound['name'].py_str=='minecraft:air'for p in before_palette])
                np.maximum(oldtop,np.max(np.where(~before_air[before_values],np.arange(16)[None,:,None]+16*cy,-65),axis=1),out=oldtop)
        key=prefix+b'\x2b';old=original[key];stored=np.frombuffer(old[:512],'<i2').reshape(16,16)
        native_before=oldtop.T+65
        kind='native_relative' if np.array_equal(stored,native_before) else 'legacy_absolute' if np.array_equal(stored,oldtop.T+1) else 'mixed_or_stale'
        previous_height_encodings[kind]+=1
        new=(top.T+65).astype('<i2').tobytes()+old[512:]
        height_changes+=int(np.count_nonzero(np.frombuffer(old[:512],'<i2')!=np.frombuffer(new[:512],'<i2')))
        height_columns_checked+=256
        if new!=old:changes[key]=new
    db=leveldb.LevelDB(str(work/'db'),create_if_missing=False)
    try:
        for key,value in changes.items():db.put(key,value)
        db.compact()  # Drop obsolete records so the park download stays bounded.
    finally:db.close()
    final=snapshot(work)
    if set(final)!=set(original)|set(changes) or any(final.get(k)!=changes.get(k,v)for k,v in original.items()):raise ValueError('Unrelated native records changed')
    if any(final[k]!=v for k,v in changes.items()):raise ValueError('Native preview write differs')
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6)as z:
        for path in sorted(work.rglob('*')):
            if path.is_file()and not path.name.endswith('.lock'):z.write(path,path.relative_to(work))
    check=work.with_name(work.name+'-export-check');extract_archive(output,check)
    if snapshot(check)!=final:raise ValueError('Export/re-extraction differs')
    import amulet
    reopened=amulet.load_level(str(check))
    try:
        for e in accepted:
            block,entity=reopened.get_version_block(*e['xyz'],'minecraft:overworld',('bedrock',(1,21,120)))
            if block.namespaced_name!=e['after']or entity is not None:raise ValueError('Independent Amulet surface verification failed')
    finally:reopened.close()
    if snapshot(check)!=final:raise ValueError('Independent read changed database')
    with zipfile.ZipFile(baseline)as old,zipfile.ZipFile(output)as new:
        files=lambda archive:{n:archive.read(n)for n in archive.namelist()if not n.startswith('db/')and not n.endswith('/')}
        if files(old)!=files(new):raise ValueError('World assets changed')
    if sha(baseline)!=baseline_identity:raise ValueError('Baseline archive changed')
    result={'schema':'unaccepted-native-building-surface-preview-v1','baseline_sha256':sha(baseline),'output_sha256':sha(output),'output_bytes':output.stat().st_size,
        'audit_report_sha256':sha(audit/'report.json'),'source_payload_sha256':meta['payload_sha256'],
        'source_offset_xz':list(source_offset),'new_surface_blocks':len(accepted),'surface_counts':dict(collections.Counter(e['surface']for e in accepted)),
        'features_changed':len({e['feature_id']for e in accepted}),'withheld_native_preconditions':dict(withheld),
        'changed_chunks':len(affected),'changed_native_records':len(changes),'new_native_records':len(set(final)-set(original)),
        'original_records':len(original),'unrelated_native_records_unchanged':True,'non_database_assets_unchanged':True,
        'affected_height_columns_checked':height_columns_checked,'height_entries_changed':height_changes,
        'previous_height_encodings':dict(previous_height_encodings),'native_minimum_y':-64,'height_encoding':'top_y_plus_1_minus_min_y',
        'independent_amulet_checks':len(accepted),'existing_blocks_replaced':0,'leveldb_compacted':True,'minecraft_client_tested':False,
        'model_inference':False,'geometry_inference':True,'production_repair':False,
        'edits':accepted,'limitations':receipt['limitations']}
    report_path.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items()if k not in ('edits','limitations')},indent=2))
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('packed','baseline','output','work','report'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--layout',type=Path,help='Explicit bounded contextual display views; never production reconstruction')
    p.add_argument('--allow-model-preview',action='store_true',help='Explicitly permit hash-bound unaccepted model overlays in new diagnostic chunks')
    p.add_argument('--ground-only',action='store_true',help='Create a clean ground-only copy; omit source chunks/entities and use natural material styles')
    p.add_argument('--surface-audit',type=Path,help='Append bounded inferred building surfaces to air in a fresh diagnostic copy')
    p.add_argument('--allow-surface-preview',action='store_true',help='Explicit unaccepted surface-preview opt-in; no production repair acceptance')
    a=p.parse_args()
    if a.surface_audit and a.ground_only:p.error('Choose ground-only generation or surface-append mode')
    if a.surface_audit:
        append_surface_preview(a.packed,a.baseline,a.output,a.work,a.report,a.surface_audit,allow_unaccepted=a.allow_surface_preview)
    else:
        export(a.packed,a.baseline,a.output,a.work,a.report,layout=json.loads(a.layout.read_text()) if a.layout else None,allow_model_preview=a.allow_model_preview,ground_only=a.ground_only)

"""Check every source surface cell and raw-return voxel in a native atlas."""
import argparse
import json
from pathlib import Path
import struct

import numpy as np

from voxel_mapper.bedrock_patch import snapshot
from voxel_mapper.raw_preview import BLOCKS,validate_preview_identity


def atlas_chunk_sets(report):
    """Describe added chunks explicitly; offsets need not separate baselines."""
    sources=set();markers=set()
    for view in report['views']:
        h,w=view['source_shape'];x,z=view['x_offset']//16,view['z_offset']//16
        sources.update((x+cx,z+cz) for cx in range(w//16) for cz in range(h//16))
        if report.get('direction_markers_added',True):markers.update((x+cx,z-2) for cx in range(4))
    legacy_points=any(v.get('points',i==0) for i,v in enumerate(report['views']))
    first=report['views'][0]['x_offset']//16
    platforms=report.get('platform_chunks_added',[[first+1,-3],[first+2,-3]] if legacy_points else [])
    return sources,markers|{tuple(p) for p in platforms}


def verify(packed,world,report):
    from amulet.level.formats.leveldb_world.interface.chunk.base_leveldb_interface import BaseLevelDBInterface
    meta=json.loads((packed/'sources.json').read_text())
    validate_preview_identity(packed,meta,allow_model_preview=True)
    r=json.loads(report.read_text());a=dict(np.load(packed/'sources.npz',allow_pickle=False))
    h,w=meta['shape'];records=snapshot(world)
    codec=BaseLevelDBInterface.__new__(BaseLevelDBInterface)
    palette_names=meta.get('block_palette',BLOCKS)
    ground=meta.get('ground_profile') if r.get('standalone') else None
    names={'minecraft:'+name:i for i,name in enumerate(palette_names)}
    starts=np.searchsorted(a['point_chunk'],np.arange((w//16)*(h//16)+1))
    surfaces=points_checked=overlap=support_checked=0;source_chunks,new_markers=atlas_chunk_sets(r)
    new_chunks=source_chunks|new_markers
    for index,view in enumerate(r['views']):
        if 'role' in view:role,height_role=view['role'],view['height_role']
        else:role,height_role=[('rgb','dtm_y'),('rgb','dsm_y'),('landcover','dtm_y'),
                              ('gis','dtm_y'),('intensity','dtm_y'),('reviewed','dtm_y')][index]
        for cz in range(h//16):
            for cx in range(w//16):
                wc=(view['x_offset']//16+cx,view['z_offset']//16+cz)
                prefix=struct.pack('<ii',*wc);cache={}
                def decode(cy):
                    if cy not in cache:
                        raw=records.get(prefix+b'\x2f'+struct.pack('b',int(cy)))
                        if raw is None:raise ValueError('Missing source subchunk')
                        if raw[:2]!=b'\x09\x01':raise ValueError('Unexpected native storage')
                        values,palette,tail=codec._load_palette_blocks(raw[3:])
                        if tail:raise ValueError('Unexpected secondary storage')
                        for entry in palette:
                            if entry.compound['name'].py_str=='minecraft:water' and int(entry.compound['states']['liquid_depth'].py_int)!=0:raise ValueError('Expected source water, not a flowing substitute')
                        lookup=np.array([names[p.compound['name'].py_str] for p in palette],np.uint8)
                        cache[cy]=lookup[values]
                    return cache[cy]
                yy=a[height_role][cz*16:cz*16+16,cx*16:cx*16+16].T
                pp=a[role][cz*16:cz*16+16,cx*16:cx*16+16].T
                xx,zz=np.indices((16,16));valid=yy!=-32768
                expected=pp.copy()
                if view.get('points',index==0):
                    cid=cz*(w//16)+cx;start,end=map(int,starts[cid:cid+2])
                    px,pz,py,pc=[a[k][start:end] for k in ('point_x','point_z','point_y','point_colour')]
                    same=py==yy[px,pz];overlap+=int(same.sum())
                    expected[px[same],pz[same]]=pc[same]
                    for cy in np.unique(py//16):
                        take=py//16==cy
                        if not np.array_equal(decode(cy)[px[take],py[take]%16,pz[take]],pc[take]):
                            raise ValueError('Native raw-return voxels differ from source')
                    points_checked+=end-start
                for cy in np.unique(yy[valid]//16):
                    take=valid&(yy//16==cy)
                    if not np.array_equal(decode(cy)[xx[take],yy[take]%16,zz[take]],expected[take]):
                        raise ValueError('Native source surface differs')
                if ground and valid.any():
                    base=ground['base_y'];support_checked+=int(np.sum(yy[valid]-base))
                    for cy in range(base//16,int(yy[valid].max())//16+1):
                        ygrid=np.arange(16)[None,:,None]+16*cy
                        expected_volume=np.zeros((16,16,16),np.uint8)
                        fill=valid[:,None,:]&(ygrid>=base)&(ygrid<yy[:,None,:])
                        expected_volume[fill]=palette_names.index('stone')
                        for lx,lz in np.argwhere(valid&(yy//16==cy)):expected_volume[lx,int(yy[lx,lz])%16,lz]=pp[lx,lz]
                        if not np.array_equal(decode(cy),expected_volume):raise ValueError('Ground support volume contains unexpected geometry')
                surfaces+=int(valid.sum())
    # Count all non-air indices in all atlas chunks, including verification of no
    # unexpected solid extrusion. Original chunks are excluded by coordinates.
    native_nonair=0;marker_nonair=0
    heightmaps={struct.unpack('<ii',k[:8]):np.full((16,16),-65,np.int16) for k in records
                if len(k)==9 and k[8]==43 and struct.unpack('<ii',k[:8]) in new_chunks}
    for key,raw in records.items():
        if len(key)!=10 or key[8]!=47:continue
        cx,cz=struct.unpack('<ii',key[:8])
        atlas_source=(cx,cz) in source_chunks
        if (cx,cz) not in new_chunks:continue
        if raw[:2]!=b'\x09\x01':raise ValueError('Unexpected atlas storage')
        values,palette,tail=codec._load_palette_blocks(raw[3:])
        if tail:raise ValueError('Unexpected atlas secondary storage')
        air=np.array([p.compound['name'].py_str=='minecraft:air' for p in palette])
        count=int(np.count_nonzero(~air[values]));native_nonair+=count
        if not atlas_source:marker_nonair+=count
        cy=struct.unpack('b',key[9:10])[0]
        top=heightmaps.setdefault((cx,cz),np.full((16,16),-65,np.int16))
        local=np.max(np.where(~air[values],np.arange(16)[None,:,None]+cy*16,-65),axis=1)
        np.maximum(top,local,out=top)
    for coord,top in heightmaps.items():
        data=records[struct.pack('<ii',*coord)+b'\x2b']
        actual=np.frombuffer(data[:512],dtype='<i2').reshape(16,16)
        if not np.array_equal(actual,top.T+65):raise ValueError('Native height metadata differs from observed top')
    if ground and source_chunks!=new_chunks:raise ValueError('Unexpected non-ground chunks')
    if ground and any(len(k)not in(9,10)or struct.unpack('<ii',k[:8])not in source_chunks for k in records):raise ValueError('Source world/global entities remain in standalone ground preview')
    expected_nonair=surfaces+support_checked+points_checked-overlap+marker_nonair
    if native_nonair!=expected_nonair:raise ValueError('Unexpected additional/missing atlas blocks')
    return {'schema':'complete-native-source-verification-v1','all_surface_cells_checked':surfaces,
        'all_raw_return_voxels_checked':0 if meta.get('geometry_inference') or meta.get('semantic_review') or meta.get('model_inference') else points_checked,
        'all_display_point_voxels_checked':points_checked,'model_inference_preview':meta['model_inference'],'inferred_geometry_preview':meta.get('geometry_inference',False),'semantic_review_preview':meta.get('semantic_review',False),'surface_return_voxel_overlaps':overlap,
        'artificial_marker_platform_blocks':marker_nonair,'new_nonair_blocks':native_nonair,
        'expected_nonair_blocks':expected_nonair,'ground_support_blocks_checked':support_checked,'standalone_ground_only':bool(ground),'source_chunks_checked':len(source_chunks),
        'native_heightmap_columns_checked':256*len(heightmaps),'native_heightmaps_match_observed_tops':True,'native_minimum_y':-64,'height_encoding':'top_y_plus_1_minus_min_y',
        'source_payload_sha256':meta['payload_sha256'],'world_archive_sha256':r['output_sha256'],
        'native_block_count_matches':True,'minecraft_client_tested':False}


def verify_surface_update(baseline,world,report):
    """Independently compare all changed arrays and global v9 height metadata."""
    from amulet.level.formats.leveldb_world.interface.chunk.base_leveldb_interface import BaseLevelDBInterface
    r=json.loads(report.read_text());before=snapshot(baseline);after=snapshot(world)
    codec=BaseLevelDBInterface.__new__(BaseLevelDBInterface)
    expected={}
    for e in r['edits']:
        x,y,z=e['xyz'];key=struct.pack('<ii',x//16,z//16)+b'\x2f'+struct.pack('b',y//16)
        expected.setdefault(key,{})[(x%16,y%16,z%16)]=e['after']
    changed={k for k in set(before)|set(after)if before.get(k)!=after.get(k)}
    if set(before)-set(after):raise ValueError('A baseline record disappeared')
    blocks_checked=metadata=0
    for key in changed:
        if len(key)==9 and key[8]==43:
            if before[key][512:]!=after[key][512:]:raise ValueError('Biome metadata changed')
            metadata+=1;continue
        if key not in expected:raise ValueError('Unrequested non-height record changed')
        values,palette,tail=codec._load_palette_blocks(after[key][3:])
        if tail:raise ValueError('Secondary storage changed')
        if key in before:
            old,old_palette,old_tail=codec._load_palette_blocks(before[key][3:])
            if old_tail or old_palette!=palette[:len(old_palette)]:raise ValueError('Existing block palette changed')
        else:
            old=np.zeros((16,16,16),np.uint32);old_palette=palette[:1]
            if old_palette[0].compound['name'].py_str!='minecraft:air':raise ValueError('New section is not empty by default')
        delta=set(map(tuple,np.argwhere(old!=values)))
        if delta!=set(expected[key]):raise ValueError('Unexpected native geometry change')
        for pos,name in expected[key].items():
            if old_palette[int(old[pos])].compound['name'].py_str!='minecraft:air' or palette[int(values[pos])].compound['name'].py_str!=name:
                raise ValueError('Surface replaced existing geometry or differs')
            blocks_checked+=1
    heights={k[:8]:np.full((16,16),-65,np.int16)for k in after if len(k)==9 and k[8]==43}
    for key,raw in after.items():
        if len(key)!=10 or key[8]!=47 or key[:8]not in heights:continue
        if raw[:2]!=b'\x09\x01':raise ValueError('Unsupported global height storage')
        values,palette,tail=codec._load_palette_blocks(raw[3:])
        if tail:raise ValueError('Unexpected secondary height storage')
        cy=struct.unpack('b',key[9:])[0];air=np.array([p.compound['name'].py_str=='minecraft:air'for p in palette])
        np.maximum(heights[key[:8]],np.max(np.where(~air[values],np.arange(16)[None,:,None]+16*cy,-65),axis=1),out=heights[key[:8]])
    for prefix,top in heights.items():
        actual=np.frombuffer(after[prefix+b'\x2b'][:512],'<i2').reshape(16,16)
        if not np.array_equal(actual,top.T+65):raise ValueError('Global native height is inconsistent')
    if blocks_checked!=r['new_surface_blocks']:raise ValueError('Missing/unrecorded surface additions')
    return {'schema':'independent-full-surface-update-verification-v1','new_air_only_blocks_checked':blocks_checked,
        'existing_blocks_replaced':0,'changed_geometry_subchunks_checked':len(expected),
        'changed_height_records_checked':metadata,'native_height_records_checked':len(heights),
        'native_height_columns_checked':256*len(heights),'all_native_heights_match_client_encoding':True,
        'unchanged_original_records':len(before)-len(changed&set(before)),'removed_original_records':0,
        'added_records':len(set(after)-set(before)),'unrequested_record_changes':0,'biome_payloads_unchanged':True,
        'baseline_sha256':r['baseline_sha256'],'world_archive_sha256':r['output_sha256'],
        'minecraft_client_tested':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('packed','world','report','output'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--baseline-extracted',type=Path,help='Verify an append-only surface update and all native heightmaps against this extracted baseline')
    a=p.parse_args()
    if a.output.exists():raise ValueError('Fresh verification report required')
    result=verify_surface_update(a.baseline_extracted,a.world,a.report) if a.baseline_extracted else verify(a.packed,a.world,a.report); a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))

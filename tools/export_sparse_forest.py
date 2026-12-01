"""Vectorised native forest patch with complete chunk and archive readback."""
import json,struct,zipfile
from pathlib import Path
from collections import defaultdict
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.bedrock_patch import snapshot,extract_archive
from tools.generate_surveyed_park import native_block_spec


def export(payload,forest_report,baseline,output,work,*,display_name,spawn_focus=None):
    import leveldb
    from amulet_nbt import NamedTag,CompoundTag,StringTag,ByteTag,IntTag,load
    from amulet.level.formats.leveldb_world.interface.chunk.base_leveldb_interface import BaseLevelDBInterface
    if output.exists()or work.exists():raise ValueError('Fresh output required')
    report=json.loads(forest_report.read_text())
    if sha(payload)!=report['payload_sha256']:raise ValueError('Tree payload provenance mismatch')
    a=dict(np.load(payload));xyz=a['xyz'];codes=a['block_id'];names=a['names'].tolist()
    if not len(xyz):raise ValueError('No renderable trees in sparse payload')
    if xyz.ndim!=2 or xyz.shape[1]!=3 or len(codes)!=len(xyz)or len(np.unique(xyz,axis=0))!=len(xyz):raise ValueError('Tree coordinates must be unique XYZ rows')
    if np.any(xyz[:,1]<-64)or np.any(xyz[:,1]>319)or np.any(codes>=len(names)):raise ValueError('Tree payload outside native world/palette bounds')
    identity=sha(baseline);extract_archive(baseline,work);original=snapshot(work);codec=BaseLevelDBInterface();groups=xyz//16;order=np.lexsort((groups[:,1],groups[:,2],groups[:,0]));xyz=xyz[order];codes=codes[order];groups=groups[order];cuts=np.r_[0,np.flatnonzero(np.any(groups[1:]!=groups[:-1],axis=1))+1,len(xyz)];changes={};expected={};sample=next(v for k,v in original.items()if len(k)==10 and k[8]==47);version=codec._load_palette_blocks(sample[3:])[1][0].compound['version'].py_int
    def tag(name):
        native,states=native_block_spec(name);return NamedTag(CompoundTag({'name':StringTag(native),'states':CompoundTag({k:StringTag(v)if isinstance(v,str)else ByteTag(v)if k.endswith('_bit')else IntTag(v)for k,v in states.items()}),'version':IntTag(version)}))
    mutable={'minecraft:air','minecraft:short_grass','minecraft:tall_grass','minecraft:fern','minecraft:oak_leaves','minecraft:spruce_leaves','minecraft:oak_log','minecraft:oak_fence','minecraft:spruce_fence'}
    for lo,hi in zip(cuts[:-1],cuts[1:]):
        cx,cy,cz=map(int,groups[lo]);key=struct.pack('<ii',cx,cz)+b'\x2f'+struct.pack('b',cy);raw=original.get(key)
        if raw is None:values=np.zeros((16,16,16),np.uint32);palette=[tag('air')]
        else:
            if raw[:2]!=b'\x09\x01':raise ValueError('Unsupported secondary storage')
            values,palette,tail=codec._load_palette_blocks(raw[3:]);values=values.copy()
            if tail:raise ValueError('Unsupported tail storage')
        p=xyz[lo:hi]%16;indices=values[p[:,0],p[:,1],p[:,2]];before_names=np.array([t.compound['name'].py_str for t in palette])
        if any(name not in mutable for name in before_names[indices]):raise ValueError('Native solid conflict; no forest write performed')
        local=[]
        for name in names:
            entry=tag(name)
            try:index=palette.index(entry)
            except ValueError:index=len(palette);palette.append(entry)
            local.append(index)
        values[p[:,0],p[:,1],p[:,2]]=np.asarray(local,np.uint32)[codes[lo:hi]];changes[key]=b'\x09\x01'+struct.pack('b',cy)+codec._save_palette_subchunk(values,palette);expected[key]=(values,palette)
    merged=original.copy();merged.update(changes);bychunk=defaultdict(list)
    for k,v in merged.items():
        if len(k)==10 and k[8]==47:bychunk[k[:8]].append((k,v))
    for prefix in {k[:8]for k in changes}:
        top=np.full((16,16),-65,np.int16)
        for k,raw in bychunk[prefix]:
            values,palette,_=codec._load_palette_blocks(raw[3:]);cy=struct.unpack('b',k[9:])[0];air=np.array([p.compound['name'].py_str=='minecraft:air'for p in palette]);np.maximum(top,np.max(np.where(~air[values],np.arange(16)[None,:,None]+16*cy,-65),axis=1),out=top)
        key=prefix+b'\x2b';changes[key]=(top.T+65).astype('<i2').tobytes()+original[key][512:]
    db=leveldb.LevelDB(str(work/'db'),create_if_missing=False)
    try:
        for k,v in changes.items():db.put(k,v)
        db.compact()
    finally:db.close()
    final=snapshot(work)
    if any(final.get(k)!=changes.get(k,v)for k,v in original.items())or set(final)!=set(original)|set(changes):raise ValueError('Unrelated native record changed')
    for key,(wanted,palette)in expected.items():
        actual,ap,tail=codec._load_palette_blocks(final[key][3:]);assert not tail and np.array_equal(actual,wanted)and ap==palette
    raw=(work/'level.dat').read_bytes();level=load(raw[8:],compressed=False,little_endian=True);level.compound['LevelName']=StringTag(display_name);rendered=[r for r in report['trees']if r['status']=='procedural_tree_in_observed_envelope'];focus_x=level.compound.get('SpawnX',IntTag(rendered[0]['origin_xyz'][0])).py_int;focus_z=level.compound.get('SpawnZ',IntTag(rendered[0]['origin_xyz'][2])).py_int;focus_x,focus_z=spawn_focus if spawn_focus is not None else(focus_x,focus_z);first=min(rendered,key=lambda r:(r['origin_xyz'][0]-focus_x)**2+(r['origin_xyz'][2]-focus_z)**2);spawn=[first['origin_xyz'][0],first['origin_xyz'][1]+first['achieved_height_blocks']+5,first['origin_xyz'][2]]
    for axis,value in zip('XYZ',spawn):level.compound['Spawn'+axis]=IntTag(value)
    body=level.save_to(compressed=False,little_endian=True);(work/'level.dat').write_bytes(raw[:4]+struct.pack('<I',len(body))+body);(work/'levelname.txt').write_text(display_name)
    with zipfile.ZipFile(output,'x',zipfile.ZIP_DEFLATED,compresslevel=6)as z:
        for f in sorted(work.rglob('*')):
            if f.is_file()and not f.name.endswith('.lock'):z.write(f,f.relative_to(work))
    check=work.with_name(work.name+'-check');extract_archive(output,check);assert snapshot(check)==final;assert sha(baseline)==identity
    result={'forest':report,'baseline_sha256':identity,'output_sha256':sha(output),'output_bytes':output.stat().st_size,'spawn_xyz':spawn,'native_tree_cells_verified':len(xyz),'modified_subchunks':len(expected),'archive_roundtrip_passed':True,'unrelated_native_records_unchanged':True,'minecraft_client_tested':False};output.with_suffix('.json').write_text(json.dumps(result,indent=2));print({k:result[k]for k in ['native_tree_cells_verified','modified_subchunks','spawn_xyz','output_bytes']},flush=True)

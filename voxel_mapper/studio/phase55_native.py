"""Amulet-independent storage port of Phase 55 composed chunk volumes.

Reconstruction and chunk_volume remain upstream code. Every palette state and
cell (air included) is checked after archive extraction and native DB reopening.
This adapter does not claim game-client certification.
"""
import io
import json
import struct
import tempfile
import time
import zipfile
from functools import lru_cache
from itertools import zip_longest
from pathlib import Path
import numpy as np
import nbtlib as nbt
from .bedrock_storage import Database,require_storage
from .bedrock_palette import NativeState
from .bedrock_codec import decode_storage,read_exact,serialize_state,BITS
from .bedrock_export import level_bytes
from voxel_mapper.public_evidence import sha
from voxel_mapper.performance import ExpectedVolumes,ordered_bounded,worker_count
from voxel_mapper.incremental_chunks import digest,codec_identity,reusable,SCHEMA

BLOCK_VERSION=0x01157801  # 1.21.120.1 persistent block-state version.
BIOMES=(b'\x01'+struct.pack('<I',1))*25

def palette():
    from tools.generate_surveyed_park import NAMES,native_block_spec
    result=[]
    for name in NAMES:
        native,states=native_block_spec(name)
        result.append(NativeState(native,tuple(sorted((k,'string' if isinstance(v,str) else 'byte' if k.endswith('_bit') else 'int',v) for k,v in states.items()))))
    if len(set(result))!=len(result):raise ValueError('Ambiguous upstream native palette')
    return result

@lru_cache(maxsize=128)
def _state_bytes(value):return serialize_state(value,BLOCK_VERSION)

def encode_section(section,states):
    from voxel_mapper.performance import index_palette
    unique,inverse=index_palette(section,len(states))
    bits=next(n for n in BITS if n>=(len(unique)-1).bit_length())
    values=inverse.transpose(0,2,1).ravel().astype(np.uint32)
    per_word=32//bits;words=np.zeros((4096+per_word-1)//per_word,dtype='<u4')
    for i in range(per_word):
        part=values[i::per_word];words[:len(part)]|=part<<(i*bits)
    return bytes([bits<<1])+words.tobytes()+struct.pack('<I',len(unique))+b''.join(_state_bytes(states[int(n)]) for n in unique)

def snapshot(path):
    with Database(Path(path)/'db',create=False) as db:return dict(db.items())

def read_section(raw,expected_sy,states):
    stream=io.BytesIO(raw)
    if read_exact(stream,3)!=struct.pack('<BBb',9,1,expected_sy):raise ValueError('Native section header mismatch')
    lookup={v:i for i,v in enumerate(states)}
    def validate(name,typed):
        value=NativeState(name,tuple(sorted((k,v['type'],v['value']) for k,v in typed.items())))
        if value not in lookup:raise ValueError('Native block name or typed states differ from Phase 55')
    values=decode_storage(stream,BLOCK_VERSION,validate)
    if stream.read(1):raise ValueError('Trailing native section bytes')
    # Disk order XZY, upstream arrays XYZ.
    return np.asarray([lookup[v] for v in values],dtype=np.uint16).reshape(16,16,16).transpose(0,2,1)

def get_optional(db,key):
    try:return db.get(key)
    except KeyError:return None

def compare_records(before,after,checkpoint=lambda:None):
    """Exact ordered comparison, with constant-size record storage."""
    missing=object()
    count=0
    for left,right in zip_longest(before,after,fillvalue=missing):
        if left!=right:raise ValueError("Native archive roundtrip differs")
        count+=1
        if count%1024==0:checkpoint()
    return count

def extract(archive,folder):
    with zipfile.ZipFile(archive) as z:
        if z.testzip():raise ValueError('Native archive CRC mismatch')
        for info in z.infolist():
            p=Path(info.filename)
            if p.is_absolute() or '..' in p.parts or '\\' in info.filename:raise ValueError('Unsafe world archive path')
        z.extractall(folder)

def export(packed,output,work,template_native=None,*,prior_world=None,prior_report=None,chunk_workers=None,progress=None,checkpoint=lambda:None,on_blocks=None):
    from tools.generate_surveyed_park import chunk_volume,NAMES,native_block_spec,ID
    require_storage();started=time.perf_counter();emit=progress or (lambda stage:None)
    packed,output,work=map(Path,(packed,output,work))
    if output.exists() or work.exists():raise ValueError('Fresh native output required')
    meta=json.loads((packed/'park.json').read_text())
    if sha(packed/'park.npz')!=meta['payload_sha256'] or meta['native_palette']!=NAMES:raise ValueError('Packed source or palette identity mismatch')
    timings={};stage_started=time.perf_counter()
    with np.load(packed/'park.npz',allow_pickle=False) as archive:a=dict(archive)
    timings['packed_load']=time.perf_counter()-stage_started
    h,w=meta['shape']
    if min(h,w)<=0 or h%16 or w%16:raise ValueError('Complete 16 m native grid required')
    states=palette()
    @lru_cache(maxsize=128)
    def decoded(raw,sy):return read_section(raw,sy,states)
    identity=codec_identity(NAMES,native_block_spec,BLOCK_VERSION,BIOMES)
    prior={};previous={};reuse_status='cold'
    if prior_world is not None or prior_report is not None:
        if prior_world is None or prior_report is None:raise ValueError('Both prior world and receipt required')
        old=json.loads(Path(prior_report).read_text())
        if old.get('archive_roundtrip_passed') is not True or old.get('output_sha256')!=sha(Path(prior_world)):raise ValueError('Prior native archive verification failed')
        if any(old.get(k)!=meta.get(k) for k in ('park','shape','bounds_bng','grid_transform','vertical_offset_m')):raise ValueError('Prior world registration differs')
        cache=old.get('incremental_chunks',{})
        if cache.get('codec_identity')==identity and cache.get('schema')==SCHEMA:
            with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
                extract(prior_world,tmp);prior=snapshot(tmp)
            previous=cache.get('content_hashes',{});reuse_status='eligible'
        else:reuse_status='codec_changed'
    work.mkdir(parents=True)
    raw=level_bytes(meta['park'],meta['spawn_xyz']);tag=nbt.File.parse(io.BytesIO(raw[8:]),byteorder='little')
    tag.pop('NetworkVersion',None);tag['Generator']=nbt.Int(5);tag['Difficulty']=nbt.Int(0)
    layers=json.loads(str(tag['FlatWorldLayers']));layers['preset_id']=None;tag['FlatWorldLayers']=nbt.String(json.dumps(layers))
    for key in ('lastOpenedWithVersion','MinimumCompatibleClientVersion'):tag[key]=nbt.List[nbt.Int]([1,21,120,0,0])
    tag['InventoryVersion']=nbt.String('1.21.120');payload=io.BytesIO();tag.write(payload,byteorder='little');data=payload.getvalue()
    (work/'level.dat').write_bytes(struct.pack('<II',10,len(data))+data);(work/'levelname.txt').write_text(meta['park'],encoding='utf-8')
    hashes={};reused=0;written=0;blocks=0
    def compose(pair):
        checkpoint();cx,cz=pair;v,start=chunk_volume(a,cx,cz,meta['ground_base_y']);return cx,cz,v,start
    def region_order():
        # Emit complete 4 x 2 native-chunk regions in a serpentine sweep so
        # the live viewport follows the same bounded work the user sees.
        nx,nz=w//16,h//16
        for rz in range(0,nz,2):
            starts=list(range(0,nx,4))
            if (rz//2)%2:starts.reverse()
            for x0 in starts:
                for cz in range(rz,min(nz,rz+2)):
                    for cx in range(x0,min(nx,x0+4)):
                        yield cx,cz
    emit('native_compose_encode');stage_started=time.perf_counter()
    with ExpectedVolumes(work.parent) as spool:
        with Database(work/'db',create=True) as db:
            for cx,cz,v,start in ordered_bounded(compose,region_order(),worker_count(chunk_workers)):
                checkpoint();prefix=struct.pack('<ii',cx,cz);current=digest(v,start);hashes[f'{cx},{cz}']=current;spool.put(v,start)
                if start < -64 or start+v.shape[1]>320:raise ValueError('Native vertical range exceeded')
                records=reusable(prior,prefix,v,start,previous.get(f'{cx},{cz}'),current)
                if records is None:
                    records={prefix+b'\x2c':b'\x2a',prefix+b'\x36':struct.pack('<i',2)}
                    for i in range(0,v.shape[1],16):
                        section=v[:,i:i+16,:]
                        if section.any():
                            sy=(start+i)//16
                            records[prefix+b'\x2f'+struct.pack('b',sy)]=struct.pack('<BBb',9,1,sy)+encode_section(section,states)
                    top=np.max(np.where(v!=0,np.arange(v.shape[1])[None,:,None]+start,-65),axis=1)
                    records[prefix+b'\x2b']=(top.T+65).astype('<i2').tobytes()+BIOMES
                else:reused+=1
                db.batch(records);written+=1;blocks+=int(np.count_nonzero(v))
                if on_blocks:on_blocks(cx,cz,v,start,blocks,written)
        timings['compose_encode_and_preview']=time.perf_counter()-stage_started
        emit('archive_roundtrip');stage_started=time.perf_counter()
        staged=output.with_suffix(output.suffix+'.partial')
        try:
            with zipfile.ZipFile(staged,'x',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
                for path in sorted(work.rglob('*')):
                    checkpoint()
                    if path.is_file():z.write(path,path.relative_to(work).as_posix())
            with tempfile.TemporaryDirectory(dir=work.parent) as tmp:
                extract(staged,tmp)
                for name in ('level.dat','levelname.txt'):
                    if (Path(tmp)/name).read_bytes()!=(work/name).read_bytes():raise ValueError('Native world metadata archive roundtrip differs')
                with Database(work/'db',create=False) as original, Database(Path(tmp)/'db',create=False) as reopened:
                    records_compared=compare_records(original.items(),reopened.items(),checkpoint)
                    timings['archive_roundtrip']=time.perf_counter()-stage_started
                    stage_started=time.perf_counter()
                    emit('full_voxel_readback');spool.rewind();checked=roof_count=wall_count=0
                    for cz in range(h//16):
                        for cx in range(w//16):
                            checkpoint();v,start=spool.read(hashes[f'{cx},{cz}']);prefix=struct.pack('<ii',cx,cz)
                            for i in range(0,v.shape[1],16):
                                expected=v[:,i:i+16,:];sy=(start+i)//16;raw=get_optional(reopened,prefix+b'\x2f'+struct.pack('b',sy))
                                actual=decoded(raw,sy) if raw is not None else np.zeros_like(expected)
                                if not np.array_equal(actual,expected):raise ValueError('Full native voxel readback differs')
                                checked+=expected.size;roof_count+=int(np.isin(expected,[ID['white_wool'],ID['white_wool_slab']]).sum());wall_count+=int((expected==ID['gray_wool']).sum())
                            top=np.max(np.where(v!=0,np.arange(v.shape[1])[None,:,None]+start,-65),axis=1)
                            if reopened.get(prefix+b'\x2b')!=(top.T+65).astype('<i2').tobytes()+BIOMES:raise ValueError('Native heightmap differs')
                    timings['full_voxel_readback']=time.perf_counter()-stage_started
            staged.replace(output)
        finally:staged.unlink(missing_ok=True)
        perf={'workers':worker_count(chunk_workers),'composed_chunks':spool.count,'expected_spool_bytes':spool.bytes,'full_readback_retained':True,'readback_cache_hits':decoded.cache_info().hits,'readback_cache_misses':decoded.cache_info().misses,'timings_s':timings,'archive_records_compared':records_compared,'streamed_archive_comparison':True}
    result={**meta,'output_sha256':sha(output),'output_bytes':output.stat().st_size,'chunks':written,'blocks':blocks,'full_volume_voxels_checked':checked,'roof_blocks_checked':roof_count,'gray_wall_blocks_checked':wall_count,'native_heightmap_columns_checked':h*w,'archive_roundtrip_passed':True,'source_park_chunks_copied':reused,'performance':perf,'incremental_chunks':{'schema':SCHEMA,'codec_identity':identity,'reuse_status':reuse_status,'content_hashes':hashes,'reused_chunks':reused,'encoded_chunks':written-reused,'full_readback_retained':True},'storage_port':'independent; game-client parity not yet certified','elapsed':time.perf_counter()-started}
    output.with_suffix('.json').write_text(json.dumps(result,indent=2));return result

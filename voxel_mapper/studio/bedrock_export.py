"""Native Bedrock 1.20.50 world folders and root-layout .mcworld archives.

Expected state digests are computed before encoding and compared after reopening a
closed LevelDB snapshot with checksums enabled. Publication is handled separately
by export_validated. No game-client compatibility claim follows from readback.
"""
import io
import json
import re
import shutil
import stat
import struct
import tempfile
import time
import zipfile
from collections import defaultdict
from pathlib import Path, PurePosixPath
import nbtlib as nbt
from .nbt_io import StrictNBTReader
from .block_store import BlockStore, fingerprint
from .exporters import Validation
from .bedrock_storage import Database, require_storage
from .bedrock_palette import translate_state, TARGET_VERSION, BLOCK_VERSION
from .bedrock_codec import encode_subchunk, decode_subchunk, height_biomes, verify_height_biomes

CHUNK_VERSION=40
STORAGE_VERSION=10
MAX_ARCHIVE_BYTES=4*1024**3


def level_bytes(name,spawn):
    x,y,z=spawn
    version=nbt.List[nbt.Int]([1,20,50,0,0])
    root=nbt.File({
        'StorageVersion':nbt.Int(STORAGE_VERSION),'NetworkVersion':nbt.Int(630),'WorldVersion':nbt.Int(1),
        'lastOpenedWithVersion':version,'MinimumCompatibleClientVersion':nbt.List[nbt.Int]([1,20,50,0,0]),
        'InventoryVersion':nbt.String(TARGET_VERSION),'baseGameVersion':nbt.String('*'),
        'LevelName':nbt.String(name[:100]),'LastPlayed':nbt.Long(int(time.time())),
        'Generator':nbt.Int(2),'FlatWorldLayers':nbt.String(json.dumps({'biome_id':1,'block_layers':[],
            'encoding_version':6,'structure_options':None,'world_version':'version.post_1_18'},separators=(',',':'))),
        'RandomSeed':nbt.Long(0),'GameType':nbt.Int(1),'Difficulty':nbt.Int(1),
        'SpawnX':nbt.Int(x),'SpawnY':nbt.Int(y),'SpawnZ':nbt.Int(z),
        'Time':nbt.Long(1000),'currentTick':nbt.Long(0),'worldStartCount':nbt.Long(0),
        'commandsEnabled':nbt.Byte(1),'hasBeenLoadedInCreative':nbt.Byte(1),
        'MultiplayerGame':nbt.Byte(0),'LANBroadcast':nbt.Byte(0),
        'dodaylightcycle':nbt.Byte(0),'doweathercycle':nbt.Byte(0),'domobspawning':nbt.Byte(0),
        'dofiretick':nbt.Byte(0),'randomtickspeed':nbt.Int(0),
        'experiments':nbt.Compound({'experiments_ever_used':nbt.Byte(0),'saved_with_toggled_experiments':nbt.Byte(0)}),
    })
    stream=io.BytesIO();root.write(stream,byteorder='little');payload=stream.getvalue()
    return struct.pack('<II',STORAGE_VERSION,len(payload))+payload


def level_readback(data,manifest):
    if not 8<=len(data)<=1024*1024:raise ValueError('Invalid Bedrock level metadata size')
    version,size=struct.unpack('<II',data[:8])
    if version!=STORAGE_VERSION or size!=len(data)-8:raise ValueError('Invalid Bedrock level.dat header')
    stream=io.BytesIO(data[8:]);root=nbt.File.parse(StrictNBTReader(stream),byteorder='little')
    if stream.tell()!=size:raise ValueError('Trailing Bedrock level metadata')
    for key,expected in {'StorageVersion':10,'NetworkVersion':630,'WorldVersion':1,'Generator':2,'GameType':1}.items():
        if type(root[key]) is not nbt.Int or int(root[key])!=expected:raise ValueError('Unexpected Bedrock level property: '+key)
    if [int(root['Spawn'+axis]) for axis in 'XYZ']!=manifest['spawn']:raise ValueError('Bedrock spawn mismatch')
    if list(map(int,root['lastOpenedWithVersion']))!=[1,20,50,0,0] or str(root['InventoryVersion'])!=TARGET_VERSION:
        raise ValueError('Unexpected Bedrock target version')
    if json.loads(str(root['FlatWorldLayers']))['block_layers']!=[]:raise ValueError('Unexpected surrounding terrain generator')
    return root


def chunk_prefix(cx,cz):return struct.pack('<ii',cx,cz)


def translated_chunk(rows):
    primary=[];secondary=[];sections=defaultdict(lambda:[[],[]])
    for x,y,z,name,properties in rows:
        for layer,value in enumerate(translate_state(name,tuple(sorted(properties.items())))):
            if value.name=='minecraft:air':continue
            row=(x,y,z,value.name,value.typed())
            (primary if layer==0 else secondary).append(row)
            sections[y//16][layer].append((x,y,z,value))
    return primary,secondary,sections


class BedrockExporter:
    def __init__(self,name='Voxel Mapper World',metadata=None,checkpoint=lambda:None,on_progress=lambda **kwargs:None,on_stage=lambda stage:None):
        self.name=name
        self.metadata=metadata if metadata is not None else {}
        self.checkpoint=checkpoint;self.on_progress=on_progress;self.on_stage=on_stage

    def write(self,blocks,destination):
        require_storage()
        destination=Path(destination)
        if destination.exists():raise FileExistsError('Export destination already exists')
        if destination.suffix.lower()=='.mcworld':
            with tempfile.TemporaryDirectory(prefix='.bedrock-world-',dir=destination.parent) as temp:
                world=Path(temp)/'world';self._write_folder(blocks,world)
                with zipfile.ZipFile(destination,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
                    for path in sorted(world.rglob('*')):
                        self.checkpoint()
                        if path.is_file():archive.write(path,path.relative_to(world).as_posix())
        elif destination.suffix.lower()=='.zip':
            raise ValueError('Use .mcworld for a Bedrock archive, or a folder without .zip')
        else:self._write_folder(blocks,destination)
        return destination

    def _write_folder(self,blocks,destination):
        destination.mkdir(parents=True)
        chunks=[];total=0
        with tempfile.TemporaryDirectory(prefix='.bedrock-compose-',dir=destination.parent) as temp:
            store=BlockStore(Path(temp)/'blocks.sqlite')
            try:
                store.insert(blocks,self.checkpoint);spawn=store.spawn()
                with Database(destination/'db',create=True) as database:
                    for cx,cz in store.chunks():
                        self.checkpoint()
                        primary,secondary,sections=translated_chunk(store.rows(cx,cz))
                        if not primary:continue
                        prefix=chunk_prefix(cx,cz)
                        records={prefix+b',':bytes([CHUNK_VERSION]),prefix+b'6':struct.pack('<i',2),
                                 prefix+b'+':height_biomes(primary),prefix+b'@':b'\x00\x05'}
                        for sy,(base,liquid) in sorted(sections.items()):
                            records[prefix+b'/'+struct.pack('b',sy)]=encode_subchunk(sy,base,liquid)
                        database.batch(records)
                        count,digest=fingerprint(primary);second_count,second_digest=fingerprint(secondary)
                        chunks.append({'x':cx,'z':cz,'blocks':count,'primary_sha256':digest,
                            'secondary_blocks':second_count,'secondary_sha256':second_digest,'sections':sorted(sections)})
                        total+=count;self.on_progress(chunks_written=len(chunks),blocks_written=total)
                    self.checkpoint();self.on_stage('Compacting native Bedrock LevelDB storage')
                    database.compact()
                manifest={'edition':'bedrock','target_version':TARGET_VERSION,'storage_version':STORAGE_VERSION,
                    'chunk_version':CHUNK_VERSION,'block_version':BLOCK_VERSION,'spawn':list(spawn),
                    'chunks':chunks,'composition':store.provenance(),'metadata':self.metadata,
                    'translation_limits':'Explicit Java-only stair corner/fence connections, snowy grass and nonpersistent leaf states are refused',
                    'validation_scope':'Archive integrity, native database checksums, all subchunks and typed block-state digests; game import not tested'}
                (destination/'level.dat').write_bytes(level_bytes(self.name,spawn))
                (destination/'levelname.txt').write_text(self.name[:100],encoding='utf-8')
                (destination/'voxel-mapper-export.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
                (destination/'README.txt').write_text('Voxel Mapper Studio — Bedrock 1.20.50 draft\n\nThis .mcworld uses native LevelDB storage. Creative mode; inferred feature-kind materials.\nSurrounding overworld generation is flat with no terrain layers. No surveyed foundation is added.\nAccuracy findings and source evidence remain in the reconstruction folder.\nReview source licensing before redistribution. OSM attribution and ODbL guidance: https://www.openstreetmap.org/copyright\nStructural/readback checks are not a Minecraft client import certification.\n',encoding='utf-8')
            finally:store.close()

    def validate(self,destination):
        require_storage()
        self.on_stage('Validating Bedrock archive, LevelDB and every block storage')
        try:return validate_bedrock(Path(destination),self.checkpoint)
        except (OSError,ValueError,KeyError,TypeError,IndexError,OverflowError,EOFError,struct.error,zipfile.BadZipFile) as exc:
            return Validation(False,0,False,('Bedrock export rejected: '+str(exc),))


def _safe_name(name):
    path=PurePosixPath(name)
    if path.is_absolute() or '..' in path.parts or '\\' in name or any(':' in p or p.endswith((' ','.')) for p in path.parts):
        raise ValueError('Unsafe Bedrock archive path')
    if name not in ('level.dat','levelname.txt','voxel-mapper-export.json','README.txt') and not re.fullmatch(r'db/[A-Za-z0-9._-]+',name):
        raise ValueError('Unexpected Bedrock world file')


def _snapshot(destination,world,checkpoint):
    """Always validate a snapshot. LevelDB open may update housekeeping files."""
    if destination.is_file():
        with zipfile.ZipFile(destination) as archive:
            infos=archive.infolist();names=[info.filename for info in infos]
            if len({n.casefold() for n in names})!=len(names):raise ValueError('Duplicate Bedrock archive paths')
            if sum(i.file_size for i in infos)>MAX_ARCHIVE_BYTES:raise ValueError('Bedrock archive exceeds validation budget')
            for info in infos:
                checkpoint();_safe_name(info.filename)
                if stat.S_ISLNK(info.external_attr>>16):raise ValueError('Symlink in Bedrock archive')
                if info.filename in ('level.dat','voxel-mapper-export.json') and info.file_size>16*1024*1024:
                    raise ValueError('Oversized Bedrock metadata')
            if archive.testzip() is not None:raise ValueError('Bedrock archive CRC failed')
            for info in infos:
                checkpoint();target=world/info.filename;target.parent.mkdir(parents=True,exist_ok=True)
                with archive.open(info) as source,target.open('wb') as output:shutil.copyfileobj(source,output,1024*1024)
    else:
        files=list(destination.rglob('*'));total=0
        for source in files:
            checkpoint()
            if source.is_symlink():raise ValueError('Symlink in Bedrock world')
            if source.is_dir():continue
            name=source.relative_to(destination).as_posix();_safe_name(name)
            total+=source.stat().st_size
            if total>MAX_ARCHIVE_BYTES:raise ValueError('Bedrock world exceeds validation budget')
            target=world/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)


def validate_bedrock(destination,checkpoint=lambda:None):
    with tempfile.TemporaryDirectory(prefix='voxel-bedrock-readback-') as temp:
        world=Path(temp);_snapshot(destination,world,checkpoint)
        manifest_file=world/'voxel-mapper-export.json'
        if manifest_file.stat().st_size>16*1024*1024:raise ValueError('Oversized export manifest')
        manifest=json.loads(manifest_file.read_text(encoding='utf-8'))
        for key,value in {'edition':'bedrock','target_version':TARGET_VERSION,'storage_version':STORAGE_VERSION,
                          'chunk_version':CHUNK_VERSION,'block_version':BLOCK_VERSION}.items():
            if manifest[key]!=value:raise ValueError('Unexpected Bedrock export version')
        level=level_readback((world/'level.dat').read_bytes(),manifest)
        if str(level['LevelName'])!=(world/'levelname.txt').read_text(encoding='utf-8'):raise ValueError('Bedrock world name mismatch')
        if not (world/'db/CURRENT').is_file():raise ValueError('Missing native LevelDB CURRENT file')
        expected={(int(c['x']),int(c['z'])):c for c in manifest['chunks']}
        if not expected or len(expected)!=len(manifest['chunks']):raise ValueError('Empty or duplicate Bedrock chunks')
        allowed=set();total=0;secondary_total=0
        for (cx,cz),chunk in expected.items():
            if not chunk['sections'] or len(set(chunk['sections']))!=len(chunk['sections']):raise ValueError('Invalid expected subchunk list')
            prefix=chunk_prefix(cx,cz)
            allowed.update(prefix+tag for tag in (b',',b'6',b'+',b'@'))
            for sy in chunk['sections']:
                if type(sy) is not int or not -4<=sy<=19:raise ValueError('Invalid expected subchunk height')
                allowed.add(prefix+b'/'+struct.pack('b',sy))
        with Database(world/'db') as database:
            actual=set()
            for key,_ in database.items():
                checkpoint()
                if key not in allowed:raise ValueError('Unexpected native database key or chunk')
                actual.add(key)
            if actual!=allowed:raise ValueError('Missing expected native chunk records')
            for (cx,cz),chunk in expected.items():
                checkpoint();prefix=chunk_prefix(cx,cz)
                if database.get(prefix+b',')!=bytes([CHUNK_VERSION]) or database.get(prefix+b'6')!=struct.pack('<i',2):
                    raise ValueError('Invalid Bedrock chunk version or generation state')
                if database.get(prefix+b'@')!=b'\x00\x05':raise ValueError('Unexpected Bedrock blending metadata')
                primary=[];secondary=[]
                for sy in chunk['sections']:
                    base,liquid=decode_subchunk(database.get(prefix+b'/'+struct.pack('b',sy)),cx,cz,sy)
                    primary.extend(base);secondary.extend(liquid)
                count,digest=fingerprint(primary);second_count,second_digest=fingerprint(secondary)
                if count!=chunk['blocks'] or digest!=chunk['primary_sha256'] or second_count!=chunk['secondary_blocks'] or second_digest!=chunk['secondary_sha256']:
                    raise ValueError('Bedrock block-state readback differs from composed input')
                verify_height_biomes(database.get(prefix+b'+'),primary)
                total+=count;secondary_total+=second_count
        if not total:raise ValueError('No non-air Bedrock blocks read back')
        return Validation(True,len(expected),True,blocks_read_back=total,secondary_blocks_read_back=secondary_total)

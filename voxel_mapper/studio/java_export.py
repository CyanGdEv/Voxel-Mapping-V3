"""Native Java 1.20.4 (DataVersion 3700) Anvil writer and strict readback validator.

NBT encoding/decoding is supplied by nbtlib. Sector allocation, state unpacking and
expected-chunk digests are checked again after serialization. No success is emitted
by this module; publication is performed by export_validated after validation.
"""
import gzip
import io
import json
import math
import struct
import shutil
from contextlib import contextmanager
import tempfile
import time
import zipfile
import zlib
from pathlib import Path, PurePosixPath
import nbtlib as nbt
from .nbt_io import StrictNBTReader
from .block_store import BlockStore, fingerprint
from .exporters import Validation
from .palette import verify_java_state

VERSION = 3700
SECTOR = 4096
MIN_SECTION, MAX_SECTION = -4, 19


def nbt_bytes(value):
    stream=io.BytesIO()
    nbt.File(value).write(stream)
    return stream.getvalue()


def padded_longs(values, bits):
    """Modern Java compact arrays never split a value across 64-bit words."""
    per_word=64//bits
    words=[]
    for start in range(0,len(values),per_word):
        word=sum(int(value) << (i*bits) for i,value in enumerate(values[start:start+per_word]))
        words.append(word if word < (1<<63) else word-(1<<64))
    return nbt.LongArray(words)


def section_tag(sy, rows):
    palette=[('minecraft:air', ())]
    lookup={palette[0]:0}
    cells=[0]*4096
    for x,y,z,name,states in rows:
        state=(name,tuple(sorted(states.items())))
        if state not in lookup:
            lookup[state]=len(palette)
            palette.append(state)
        cells[(y%16)*256+(z%16)*16+(x%16)]=lookup[state]
    entries=[]
    for name,states in palette:
        entry=nbt.Compound({'Name':nbt.String(name)})
        if states:entry['Properties']=nbt.Compound({k:nbt.String(v) for k,v in states})
        entries.append(entry)
    block_states=nbt.Compound({'palette':nbt.List[nbt.Compound](entries)})
    if len(palette)>1:
        block_states['data']=padded_longs(cells,max(4,(len(palette)-1).bit_length()))
    return nbt.Compound({'Y':nbt.Byte(sy),'block_states':block_states,
                         'biomes':nbt.Compound({'palette':nbt.List[nbt.String]([nbt.String('minecraft:plains')])})})


def chunk_tag(cx,cz,rows):
    sections={sy:[] for sy in range(MIN_SECTION,MAX_SECTION+1)}
    for row in rows:sections[row[1]//16].append(row)
    return {
        'DataVersion':nbt.Int(VERSION),'xPos':nbt.Int(cx),'zPos':nbt.Int(cz),'yPos':nbt.Int(MIN_SECTION),
        'Status':nbt.String('minecraft:full'),'LastUpdate':nbt.Long(0),'InhabitedTime':nbt.Long(0),
        'isLightOn':nbt.Byte(0), # Let the game compute lighting; no invented light data.
        'sections':nbt.List[nbt.Compound]([section_tag(sy,values) for sy,values in sections.items()]),
        'Heightmaps':nbt.Compound(), # Missing maps are primed by the game on load.
        'block_entities':nbt.List[nbt.Compound]([]), 'block_ticks':nbt.List[nbt.Compound]([]),
        'fluid_ticks':nbt.List[nbt.Compound]([]),
        'PostProcessing':nbt.List[nbt.List[nbt.Short]]([nbt.List[nbt.Short]([]) for _ in sections]),
        'structures':nbt.Compound({'starts':nbt.Compound(),'References':nbt.Compound()}),
    }


def level_tag(name,spawn):
    x,y,z=spawn
    overworld=nbt.Compound({'type':nbt.String('minecraft:overworld'), 'generator':nbt.Compound({
        'type':nbt.String('minecraft:flat'),'settings':nbt.Compound({
            'biome':nbt.String('minecraft:plains'),'layers':nbt.List[nbt.Compound]([]),
            'lakes':nbt.Byte(0),'features':nbt.Byte(0),'structure_overrides':nbt.List[nbt.String]([])})})})
    nether=nbt.Compound({'type':nbt.String('minecraft:the_nether'),'generator':nbt.Compound({
        'type':nbt.String('minecraft:noise'),'settings':nbt.String('minecraft:nether'),
        'biome_source':nbt.Compound({'type':nbt.String('minecraft:multi_noise'),'preset':nbt.String('minecraft:nether')})})})
    end=nbt.Compound({'type':nbt.String('minecraft:the_end'),'generator':nbt.Compound({
        'type':nbt.String('minecraft:noise'),'settings':nbt.String('minecraft:end'),
        'biome_source':nbt.Compound({'type':nbt.String('minecraft:the_end')})})})
    data=nbt.Compound({
        'DataVersion':nbt.Int(VERSION),'version':nbt.Int(19133),
        'Version':nbt.Compound({'Id':nbt.Int(VERSION),'Name':nbt.String('1.20.4'),'Snapshot':nbt.Byte(0),'Series':nbt.String('main')}),
        'LevelName':nbt.String(name[:100]),'GameType':nbt.Int(1),'Difficulty':nbt.Byte(1),
        'hardcore':nbt.Byte(0),'allowCommands':nbt.Byte(1),'initialized':nbt.Byte(1),'WasModded':nbt.Byte(0),
        'SpawnX':nbt.Int(x),'SpawnY':nbt.Int(y),'SpawnZ':nbt.Int(z),'SpawnAngle':nbt.Float(0),
        'Time':nbt.Long(0),'DayTime':nbt.Long(1000),'LastPlayed':nbt.Long(int(time.time()*1000)),
        'SizeOnDisk':nbt.Long(0),'raining':nbt.Byte(0),'rainTime':nbt.Int(0),'thundering':nbt.Byte(0),'thunderTime':nbt.Int(0),
        'GameRules':nbt.Compound({k:nbt.String(v) for k,v in {'doDaylightCycle':'false','doWeatherCycle':'false',
            'doMobSpawning':'false','doFireTick':'false','randomTickSpeed':'0'}.items()}),
        'DataPacks':nbt.Compound({'Enabled':nbt.List[nbt.String](['vanilla']),'Disabled':nbt.List[nbt.String]([])}),
        'enabled_features':nbt.List[nbt.String](['minecraft:vanilla']),
        'WorldGenSettings':nbt.Compound({'seed':nbt.Long(0),'generate_features':nbt.Byte(0),'bonus_chest':nbt.Byte(0),
            'dimensions':nbt.Compound({'minecraft:overworld':overworld,'minecraft:the_nether':nether,'minecraft:the_end':end})}),
    })
    return {'Data':data}


def write_region_chunk(path,cx,cz,tag):
    payload=zlib.compress(nbt_bytes(tag))
    size=len(payload)+5
    sectors=math.ceil(size/SECTOR)
    if sectors>255:raise ValueError('Chunk exceeds the Anvil sector limit')
    path.parent.mkdir(exist_ok=True)
    if not path.exists():path.write_bytes(bytes(SECTOR*2))
    with path.open('r+b') as stream:
        stream.seek(0,2)
        offset=stream.tell()//SECTOR
        if offset>=1<<24:raise ValueError('Region exceeds Anvil offset limits')
        stream.write(struct.pack('>I',len(payload)+1)+b'\x02'+payload+bytes(sectors*SECTOR-size))
        slot=(cx%32)+(cz%32)*32
        stream.seek(slot*4)
        stream.write(((offset<<8)|sectors).to_bytes(4,'big'))
        stream.seek(SECTOR+slot*4)
        stream.write(struct.pack('>I',int(time.time())))


class JavaExporter:
    def __init__(self,name='Voxel Mapper World',metadata=None,checkpoint=lambda:None,on_progress=lambda **kwargs:None,on_stage=lambda stage:None):
        self.name=name
        self.metadata=metadata if metadata is not None else {}
        self.checkpoint=checkpoint
        self.on_progress=on_progress
        self.on_stage=on_stage

    def write(self,blocks,destination):
        destination=Path(destination)
        if destination.exists():raise FileExistsError('Export destination already exists')
        if destination.suffix.lower()=='.zip':
            with tempfile.TemporaryDirectory(prefix='.java-world-',dir=destination.parent) as temp:
                world=Path(temp)/'VoxelMapperWorld'
                self._write_folder(blocks,world)
                with zipfile.ZipFile(destination,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
                    for path in sorted(world.rglob('*')):
                        self.checkpoint()
                        if path.is_file():archive.write(path,'VoxelMapperWorld/'+path.relative_to(world).as_posix())
        else:
            self._write_folder(blocks,destination)
        return destination

    def _write_folder(self,blocks,destination):
        destination.mkdir(parents=True)
        with tempfile.TemporaryDirectory(prefix='.java-compose-',dir=destination.parent) as temp:
            store=BlockStore(Path(temp)/'blocks.sqlite')
            try:
                store.insert(blocks,self.checkpoint)
                spawn=store.spawn()
                chunks=[]
                total_written=0
                for cx,cz in store.chunks():
                    self.checkpoint()
                    rows=store.rows(cx,cz)
                    if not rows:continue
                    write_region_chunk(destination/'region'/f'r.{cx//32}.{cz//32}.mca',cx,cz,chunk_tag(cx,cz,rows))
                    count,digest=fingerprint(rows)
                    chunks.append({'x':cx,'z':cz,'blocks':count,'sha256':digest})
                    total_written+=count
                    self.on_progress(chunks_written=len(chunks),blocks_written=total_written)
                with gzip.open(destination/'level.dat','wb') as stream:stream.write(nbt_bytes(level_tag(self.name,spawn)))
                manifest={'edition':'java','target_version':'1.20.4','data_version':VERSION,'spawn':list(spawn),
                          'chunks':chunks,'composition':store.provenance(),'metadata':self.metadata,
                          'validation_scope':'Archive integrity, all chunk readback, palette/state and expected block digests; game launch not tested'}
                (destination/'README.txt').write_text('Voxel Mapper Studio — Java 1.20.4 draft world\n\nCreative mode. Surrounding overworld chunks are empty.\nSource heights and geometry can contain assumptions; inspect the export manifest and original quality report.\nFeature-kind material assignments are inferred, not verified.\nLighting and missing heightmaps are computed by Minecraft on load.\nReview source licensing before redistribution. OpenStreetMap-derived worlds require appropriate attribution and review of ODbL obligations: https://www.openstreetmap.org/copyright\nStructural and block readback validation is not an in-game compatibility certification.\n',encoding='utf-8')
                (destination/'voxel-mapper-export.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
            finally:
                store.close()

    def validate(self,destination):
        self.on_stage("Validating Java archive, chunks and block states")
        try:
            return validate_java(Path(destination),self.checkpoint)
        except (OSError,ValueError,KeyError,TypeError,IndexError,OverflowError,EOFError,struct.error,zlib.error,zipfile.BadZipFile) as exc:
            return Validation(False,0,False,(f'Java export rejected: {exc}',))


def unpack_section(section,cx,cz):
    """Read path intentionally walks encoded words rather than using writer packing."""
    sy=int(section['Y'])
    if not MIN_SECTION<=sy<=MAX_SECTION:raise ValueError('Invalid section height')
    states=section['block_states']
    palette=[]
    if not 1<=len(states['palette'])<=4096:raise ValueError('Invalid palette length')
    for entry in states['palette']:
        name=str(entry['Name'])
        properties={str(k):str(v) for k,v in entry.get('Properties',{}).items()}
        verify_java_state(name,properties)
        palette.append((name,properties))
    if len({(name,tuple(sorted(p.items()))) for name,p in palette})!=len(palette):raise ValueError('Repeated palette entry')
    indices=[]
    if len(palette)==1:
        if 'data' in states:raise ValueError('Unexpected data for singleton palette')
        indices=[0]*4096
    else:
        bits=max(4,(len(palette)-1).bit_length())
        per_word=64//bits
        words=states['data']
        if len(words)!=math.ceil(4096/per_word):raise ValueError('Invalid block-state array length')
        mask=(1<<bits)-1
        for word in words:
            unsigned=int(word)&((1<<64)-1)
            for bit in range(0,per_word*bits,bits):
                if len(indices)==4096:break
                index=(unsigned>>bit)&mask
                if index>=len(palette):raise ValueError('Block palette index out of range')
                indices.append(index)
    for cell,index in enumerate(indices):
        name,properties=palette[index]
        if name=='minecraft:air':continue
        yield cx*16+(cell%16),sy*16+(cell//256),cz*16+((cell//16)%16),name,properties


def read_region(stream,rx,rz,checkpoint=lambda:None):
    stream.seek(0,2);length=stream.tell();stream.seek(0)
    if length<8192 or length%SECTOR:raise ValueError('Truncated region file')
    locations=stream.read(SECTOR)
    allocated={0,1}
    for slot in range(1024):
        location=int.from_bytes(locations[slot*4:slot*4+4],'big')
        if not location:continue
        checkpoint()
        offset,sectors=location>>8,location&255
        if offset<2 or not sectors or (offset+sectors)*SECTOR>length:raise ValueError('Invalid region sector allocation')
        claimed=set(range(offset,offset+sectors))
        if allocated.intersection(claimed):raise ValueError('Overlapping region sectors')
        allocated.update(claimed)
        stream.seek(offset*SECTOR)
        payload_size=struct.unpack('>I',stream.read(4))[0]
        if not 2<=payload_size<=sectors*SECTOR-4:raise ValueError('Invalid chunk payload size')
        if stream.read(1)!=b'\x02':raise ValueError('Unsupported chunk compression')
        compressed=stream.read(payload_size-1)
        decoder=zlib.decompressobj()
        raw=decoder.decompress(compressed,16*1024*1024)
        if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:raise ValueError('Invalid or oversized compressed chunk')
        data=io.BytesIO(raw);tag=nbt.File.parse(StrictNBTReader(data))
        if data.tell()!=len(raw):raise ValueError('Trailing chunk NBT bytes')
        cx,cz=int(tag['xPos']),int(tag['zPos'])
        if (cx,cz)!=(rx*32+slot%32,rz*32+slot//32):raise ValueError('Chunk coordinates disagree with region slot')
        if int(tag['DataVersion'])!=VERSION or str(tag['Status'])!='minecraft:full' or int(tag['yPos'])!=-4:
            raise ValueError('Unsupported chunk version or status')
        sections=tag['sections']
        if sorted(int(s['Y']) for s in sections)!=list(range(-4,20)):raise ValueError('Missing or duplicate chunk sections')
        rows=[]
        for section in sections:
            biome=section['biomes']
            if list(map(str,biome['palette']))!=['minecraft:plains'] or 'data' in biome:raise ValueError('Invalid biome palette')
            rows.extend(unpack_section(section,cx,cz))
        yield cx,cz,rows


def validate_java(destination,checkpoint=lambda:None):
    archive=None
    try:
        if destination.is_file():
            archive=zipfile.ZipFile(destination)
            infos=archive.infolist();names=[i.filename for i in infos]
            if len(names)!=len(set(names)) or sum(i.file_size for i in infos)>4*1024**3:raise ValueError('Duplicate or oversized archive contents')
            for name in names:
                path=PurePosixPath(name)
                if path.is_absolute() or '..' in path.parts or '\\' in name:raise ValueError('Unsafe archive entry')
            roots=[name[:-len('level.dat')] for name in names if name.endswith('/level.dat')]
            if len(roots)!=1:raise ValueError('Archive must contain exactly one world folder')
            root=roots[0]
            if any(not name.startswith(root) for name in names):raise ValueError('Unexpected archive entries')
            if archive.testzip() is not None:raise ValueError('Archive CRC validation failed')
            def read(name):return archive.read(root+name)
            region_names=[name[len(root):] for name in names if name.startswith(root+'region/')]
            @contextmanager
            def open_region(name):
                # ZipExtFile backwards seeks re-decompress the stream. Spool once,
                # keeping memory bounded and subsequent region seeks inexpensive.
                with tempfile.SpooledTemporaryFile(max_size=8*1024*1024) as spool:
                    with archive.open(root+name) as source:
                        shutil.copyfileobj(source,spool,1024*1024)
                    spool.seek(0)
                    yield spool
        else:
            def read(name):return (destination/name).read_bytes()
            region_names=['region/'+p.name for p in (destination/'region').glob('*')]
            def open_region(name):return (destination/name).open('rb')
        manifest_bytes=read('voxel-mapper-export.json')
        if len(manifest_bytes)>16*1024*1024:raise ValueError('Export manifest exceeds validation budget')
        manifest=json.loads(manifest_bytes)
        if manifest['edition']!='java' or manifest['data_version']!=VERSION or manifest['target_version']!='1.20.4':
            raise ValueError('Unsupported export manifest')
        with gzip.GzipFile(fileobj=io.BytesIO(read('level.dat'))) as compressed_level:
            level_bytes=compressed_level.read(1024*1024+1)
        if len(level_bytes)>1024*1024:raise ValueError('Oversized level metadata')
        metadata=io.BytesIO(level_bytes)
        level=nbt.File.parse(StrictNBTReader(metadata))['Data']
        if metadata.tell()!=len(level_bytes):raise ValueError('Trailing level metadata bytes')
        if int(level['DataVersion'])!=VERSION or int(level['Version']['Id'])!=VERSION or int(level['version'])!=19133:
            raise ValueError('Invalid level metadata version')
        if [int(level['Spawn'+axis]) for axis in 'XYZ']!=manifest['spawn']:raise ValueError('Spawn metadata mismatch')
        generator=level['WorldGenSettings']['dimensions']['minecraft:overworld']['generator']
        if str(generator['type'])!='minecraft:flat' or len(generator['settings']['layers']):raise ValueError('Unexpected surrounding terrain generator')
        expected={(int(c['x']),int(c['z'])):c for c in manifest['chunks']}
        if not expected or len(expected)!=len(manifest['chunks']):raise ValueError('Empty or repeated expected chunks')
        seen=set()
        blocks_read=0
        regions=set()
        for name in sorted(region_names):
            checkpoint()
            parts=PurePosixPath(name).name.split('.')
            if len(parts)!=4 or parts[0]!='r' or parts[-1]!='mca':raise ValueError('Unexpected region file')
            rx,rz=int(parts[1]),int(parts[2])
            if (rx,rz) in regions:raise ValueError('Duplicate region coordinates')
            regions.add((rx,rz))
            with open_region(name) as stream:
                for cx,cz,rows in read_region(stream,rx,rz,checkpoint):
                    if (cx,cz) in seen or (cx,cz) not in expected:raise ValueError('Duplicate or unexpected chunk')
                    count,digest=fingerprint(rows)
                    match=expected[(cx,cz)]
                    if count!=match['blocks'] or digest!=match['sha256']:raise ValueError('Block-state readback differs from expected chunk')
                    seen.add((cx,cz))
                    blocks_read+=count
        if seen!=set(expected):raise ValueError('Missing expected chunks')
        if not blocks_read:raise ValueError('No non-air blocks were read back')
        return Validation(True,len(seen),True,blocks_read_back=blocks_read)
    finally:
        if archive:archive.close()

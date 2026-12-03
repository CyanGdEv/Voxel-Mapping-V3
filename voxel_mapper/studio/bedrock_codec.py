"""Bedrock 1.20.50 disk subchunks: version 9, XZY cells, LE NBT palettes.

Storage uses padded 32-bit words, not Java's 64-bit arrays. The persistent flag is
zero for block palettes. A waterlogged solid occupies primary and liquid storages.
"""
import io
import math
import struct
import nbtlib as nbt
from .nbt_io import StrictNBTReader
from .bedrock_palette import BLOCK_VERSION, NativeState, verify_native

BITS=(1,2,3,4,5,6,8,16)
TAG_TYPES={'byte':nbt.Byte,'int':nbt.Int,'string':nbt.String}
AIR=NativeState('minecraft:air')


def serialize_state(value,block_version=BLOCK_VERSION):
    stream=io.BytesIO()
    tag=nbt.File({'name':nbt.String(value.name),'states':nbt.Compound({
        key:TAG_TYPES[kind](val) for key,kind,val in value.states}), 'version':nbt.Int(block_version)})
    tag.write(stream,byteorder='little')
    return stream.getvalue()


def encode_storage(cells,block_version=BLOCK_VERSION):
    if len(cells)!=4096:raise ValueError('A subchunk storage must contain 4096 cells')
    palette=[AIR];lookup={AIR:0};indices=[]
    for cell in cells:
        value=cell or AIR
        if value not in lookup:lookup[value]=len(palette);palette.append(value)
        indices.append(lookup[value])
    bits=next(n for n in BITS if n>=(len(palette)-1).bit_length())
    per_word=32//bits
    data=bytearray([bits<<1])
    for start in range(0,4096,per_word):
        word=sum(value<<(i*bits) for i,value in enumerate(indices[start:start+per_word]))
        data.extend(struct.pack('<I',word))
    data.extend(struct.pack('<I',len(palette)))
    for value in palette:data.extend(serialize_state(value,block_version))
    return bytes(data)


def encode_subchunk(sy,primary,secondary=()):
    if not -4<=sy<=19:raise ValueError('Subchunk height outside the overworld')
    layers=2 if secondary else 1
    data=bytearray(struct.pack('<BBb',9,layers,sy))
    for rows in ((primary,secondary) if secondary else (primary,)):
        cells=[None]*4096
        for x,y,z,value in rows:
            if y//16!=sy:raise ValueError('Block belongs to a different subchunk')
            cells[(x%16)*256+(z%16)*16+(y%16)]=value
        data.extend(encode_storage(cells))
    return bytes(data)


def read_exact(stream,size):
    value=stream.read(size)
    if len(value)!=size:raise ValueError('Truncated Bedrock chunk data')
    return value


def parse_state(stream,block_version=BLOCK_VERSION,validator=verify_native):
    value=nbt.File.parse(StrictNBTReader(stream),byteorder='little')
    if set(value)!= {'name','states','version'} or type(value['name']) is not nbt.String or type(value['version']) is not nbt.Int:
        raise ValueError('Malformed Bedrock block palette entry')
    if int(value['version'])!=block_version:raise ValueError('Unexpected Bedrock block version')
    if type(value['states']) is not nbt.Compound:raise ValueError('Block states must be an NBT compound')
    typed={}
    reverse={tag:kind for kind,tag in TAG_TYPES.items()}
    for key,tag in value['states'].items():
        if type(tag) not in reverse:raise ValueError('Unsupported Bedrock state tag type')
        kind=reverse[type(tag)]
        typed[key]={'type':kind,'value':str(tag) if kind=='string' else int(tag)}
    name=str(value['name']);validator(name,typed)
    return NativeState(name,tuple(sorted((k,v['type'],v['value']) for k,v in typed.items())))


def decode_storage(stream,block_version=BLOCK_VERSION,validator=verify_native):
    header=read_exact(stream,1)[0]
    if header&1:raise ValueError('Network runtime palettes are not valid disk block storage')
    bits=header>>1
    if bits not in (0,)+BITS:raise ValueError('Unsupported Bedrock packing width')
    # Independent read path consumes each word then extracts its low-order cells.
    indices=[]
    if bits:
        per_word=32//bits
        mask=(1<<bits)-1
        for _ in range(math.ceil(4096/per_word)):
            word=struct.unpack('<I',read_exact(stream,4))[0]
            for _ in range(per_word):
                if len(indices)<4096:indices.append(word&mask)
                word>>=bits
        count=struct.unpack('<I',read_exact(stream,4))[0]
    else:
        indices=[0]*4096;count=1
    if not 1<=count<=4096:raise ValueError('Invalid Bedrock palette length')
    palette=[parse_state(stream,block_version,validator) for _ in range(count)]
    if len(set(palette))!=len(palette):raise ValueError('Repeated Bedrock palette entry')
    if max(indices)>=count:raise ValueError('Bedrock palette index out of range')
    return [palette[index] for index in indices]


def decode_subchunk(data,cx,cz,expected_sy):
    if len(data)>4*1024*1024:raise ValueError('Oversized subchunk record')
    stream=io.BytesIO(data)
    version,layers,sy=struct.unpack('<BBb',read_exact(stream,3))
    if version!=9 or layers not in (1,2) or sy!=expected_sy or not -4<=sy<=19:
        raise ValueError('Unsupported subchunk version, layer count or height')
    rows=[[],[]]
    for layer in range(layers):
        for index,value in enumerate(decode_storage(stream)):
            if value.name=='minecraft:air':continue
            x=cx*16+index//256;z=cz*16+(index//16)%16;y=sy*16+index%16
            if layer and (value.name!='minecraft:water' or dict((k,v) for k,_,v in value.states).get('liquid_depth')!=0):
                raise ValueError('Only source water is supported in secondary storage')
            rows[layer].append((x,y,z,value.name,value.typed()))
    if stream.read(1):raise ValueError('Trailing bytes in Bedrock subchunk')
    primary_positions={row[:3] for row in rows[0]}
    if any(row[:3] not in primary_positions for row in rows[1]):raise ValueError('Secondary liquid without a primary block')
    return rows


def height_biomes(rows):
    heights=[0]*256
    for x,y,z,name,*_ in rows:
        if name in ('minecraft:air','minecraft:glass','minecraft:tallgrass','minecraft:oak_fence'):continue
        index=(z%16)*16+x%16
        heights[index]=max(heights[index],y+65)
    # 25 singleton biome storages, starting at overworld section -4. Plains ID 1.
    return struct.pack('<256H',*heights)+(b'\x01'+struct.pack('<I',1))*25


def verify_height_biomes(data,rows):
    if len(data)!=637:raise ValueError('Unexpected Data3D record size')
    expected=[0]*256
    for x,y,z,name,*_ in rows:
        if name in ('minecraft:air','minecraft:glass','minecraft:tallgrass','minecraft:oak_fence'):continue
        pos=(z%16)*16+x%16
        expected[pos]=max(expected[pos],y+65)
    actual=struct.unpack('<256H',data[:512])
    if tuple(expected)!=actual:raise ValueError('Bedrock heightmap differs from block readback')
    stream=io.BytesIO(data[512:])
    for _ in range(25):
        if read_exact(stream,1)!=b'\x01' or struct.unpack('<I',read_exact(stream,4))[0]!=1:
            raise ValueError('Unexpected Bedrock biome storage')

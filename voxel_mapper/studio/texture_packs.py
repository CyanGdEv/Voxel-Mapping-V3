"""Read only the small block-texture subset needed by the current export palette.
User-provided assets are returned to the local renderer, never uploaded/exported.
"""
import base64
import struct
import zipfile

TEXTURES={name:name+'.png' for name in ('stone_bricks','gray_concrete','black_concrete','orange_concrete','stone')}
TEXTURES['water']='water_still.png'

def load_pack(path):
    result={}
    with zipfile.ZipFile(path) as archive:
        names=archive.namelist()
        if len(names)!=len(set(names)):raise ValueError('Resource pack contains duplicate paths')
        for material,filename in TEXTURES.items():
            name='assets/minecraft/textures/block/'+filename
            if name not in names:continue
            info=archive.getinfo(name)
            if info.file_size>4*1024*1024:raise ValueError('A block texture exceeds the 4 MB limit')
            data=archive.read(info)
            if len(data)<33 or data[:8]!=b'\x89PNG\r\n\x1a\n' or data[12:16]!=b'IHDR':raise ValueError('Invalid block texture PNG')
            width,height=struct.unpack('>II',data[16:24])
            if not 1<=width<=1024 or not width<=height<=8192:raise ValueError('Unsupported texture dimensions')
            result[material]='data:image/png;base64,'+base64.b64encode(data).decode('ascii')
    if not result:raise ValueError('No supported Java block textures found in the resource pack')
    return result

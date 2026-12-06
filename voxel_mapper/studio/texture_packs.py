"""Local Java block textures from user-owned ZIP/JAR resource packs.

Only allowlisted palette names and known aliases; never extract archives or
redistribute assets. PNG size, decoded pixel and aggregate IPC budgets apply.
"""
import base64
import os
import re
import struct
import zipfile
from pathlib import Path
MAX_TOTAL=12*1024*1024
MAX_IMAGE=1024*1024
TEXTURES={name:name+'.png' for name in ('stone_bricks','gray_concrete','black_concrete','orange_concrete','stone')}
TEXTURES['water']='water_still.png'
ALIASES={"brick_block":"bricks","brick_slab":"bricks","dirt_with_roots":"rooted_dirt","normal_stone_slab":"stone","stone_brick_slab":"stone_bricks","mossy_stone_brick_slab":"mossy_stone_bricks","white_wool_slab":"white_wool"}
def candidates(name):
    if not re.fullmatch(r"[a-z0-9_]+",name) or name=="air":return {}
    base=ALIASES.get(name,name)
    base=re.sub(r"_log_[xyz]$","_log",base)
    if base.endswith("_slab"):base=base[:-5]
    if base.endswith("_fence"):base=base[:-6]+"_planks"
    if name=="water":base="water_still"
    if name=="grass_block":return {name+":top":"grass_block_top",name+":side":"grass_block_side",name+":bottom":"dirt"}
    if base.endswith("_log"):return {name:base,name+":top":base+"_top",name+":bottom":base+"_top"}
    return {name:base}

def load_pack(path,palette=None):
    if palette is None:
        try:
            from tools.generate_surveyed_park import NAMES
            palette=set(NAMES)|set(TEXTURES)
        except ImportError:palette=set(TEXTURES)
    wanted={}
    for material in sorted(set(palette)):
        wanted.update(candidates(material))
    result={};total=0;loaded={}
    with zipfile.ZipFile(path) as archive:
        names=archive.namelist()
        if len(names)>100000 or len(names)!=len(set(names)):raise ValueError("Resource pack has too many or duplicate paths")
        available=set(names)
        for key,filename in wanted.items():
            name="assets/minecraft/textures/block/"+filename+".png"
            if name not in available:continue
            if name not in loaded:
                info=archive.getinfo(name)
                if info.file_size>MAX_IMAGE:raise ValueError("A block texture exceeds the 1 MiB limit")
                data=archive.read(info)
                if len(data)<33 or data[:8]!=b"\x89PNG\r\n\x1a\n" or data[12:16]!=b"IHDR":raise ValueError("Invalid block texture PNG")
                width,height=struct.unpack(">II",data[16:24])
                if not 1<=width<=1024 or not width<=height<=8192 or width*height>4_194_304:raise ValueError("Unsupported texture dimensions")
                loaded[name]="data:image/png;base64,"+base64.b64encode(data).decode("ascii")
            total+=len(loaded[name])
            if total>MAX_TOTAL:raise ValueError("Resource pack exceeds the 12 MiB preview texture budget")
            result[key]=loaded[name]
    if not result:raise ValueError("No supported Java block textures found in the resource pack")
    return result

def load_default_pack():
    """Preload user-owned vanilla textures from the newest local Java install."""
    appdata=Path(os.environ.get('APPDATA',''))
    root=appdata/'.minecraft'/'versions'
    if not root.is_dir():return {}
    jars=[p for p in root.glob('*/*.jar') if p.is_file() and not p.is_symlink()]
    for jar in sorted(jars,key=lambda p:p.stat().st_mtime,reverse=True)[:8]:
        try:return load_pack(jar)
        except (OSError,ValueError,zipfile.BadZipFile):continue
    return {}

"""Untrained source visualisation primitives, deliberately separate from repairs.

Colours are display encodings, not inferred material labels. No interpolation,
footprint extrusion, canopy completion or model inference occurs here.
"""
import numpy as np


COLOURS = ('white','orange','magenta','light_blue','yellow','lime','pink','gray',
           'light_gray','cyan','purple','blue','brown','green','red','black')
# Approximate rendered concrete colours; nearest RGB is a display quantisation.
RGB = np.array([(207,213,214),(224,97,0),(169,48,159),(36,137,199),
                (241,175,21),(94,168,24),(214,101,143),(54,57,61),
                (125,125,115),(21,119,136),(100,32,156),(44,46,143),
                (96,59,31),(73,91,36),(142,32,32),(8,10,15)],np.int16)
BLOCKS = ['air']+[c+'_concrete' for c in COLOURS]+['stone','grass_block',
          'dirt','gravel','brick_block','stone_bricks']
STONE, GRASS, DIRT, GRAVEL, BRICK, PAVING = range(17,23)


def colour(code):return COLOURS.index(code)+1


def rgb_indices(rgb, known):
    if rgb.shape!=(*known.shape,3):raise ValueError('RGB/validity shape mismatch')
    result=np.full(known.shape,STONE,np.uint8)
    values=rgb[known].astype(np.int32)
    # Bound transient distance matrices for full-park imagery.
    target=np.flatnonzero(known)
    for start in range(0,len(values),100000):
        v=values[start:start+100000]
        result.flat[target[start:start+100000]]=1+np.argmin(((v[:,None,:]-RGB)**2).sum(2),axis=1)
    return result


def height_indices(values, offset):
    """Surface top is round(ODN)-offset; block index is one below that top."""
    a=np.asarray(values)
    valid=np.isfinite(a)
    result=np.full(a.shape,-32768,np.int16)
    rounded=np.rint(a[valid])-offset-1
    if np.any((rounded < -64)|(rounded >= 320)):raise ValueError('Surface outside Bedrock vertical bounds')
    result[valid]=rounded.astype(np.int16)
    return result


def unique_return_voxels(x,y,z,classes,width,height):
    """Half-open metre bins. Conflicting observed classes get a magenta marker."""
    x,y,z,classes=map(np.asarray,(x,y,z,classes))
    if not (x.shape==y.shape==z.shape==classes.shape):raise ValueError('Paired return arrays required')
    finite=np.isfinite(x)&np.isfinite(y)&np.isfinite(z)
    x,y,z,classes=x[finite],y[finite],z[finite],classes[finite]
    x=np.floor(np.round(x,8)).astype(np.int64)
    z=np.floor(np.round(z,8)).astype(np.int64)
    y=np.floor(np.round(y,8)).astype(np.int64)
    valid=(x>=0)&(x<width)&(z>=0)&(z<height)&(y>=-64)&(y<320)
    x,y,z,classes=x[valid],y[valid],z[valid],classes[valid]
    keys=((z*width+x)*384+(y+64)).astype(np.int64)
    order=np.argsort(keys,kind='stable');keys=keys[order];classes=classes[order]
    unique,first=np.unique(keys,return_index=True)
    lo=np.minimum.reduceat(classes,first);hi=np.maximum.reduceat(classes,first)
    display=np.full(len(unique),colour('yellow'),np.uint8)
    for code,name in {1:'light_gray',2:'gray',3:'lime',4:'green',5:'green',6:'white',9:'blue',17:'orange'}.items():
        display[lo==code]=colour(name)
    display[lo!=hi]=colour('magenta')
    return unique,display,int(np.count_nonzero(lo!=hi))


def merge_reviewed(target,incoming,conflict):
    if target.shape!=incoming.shape or target.shape!=conflict.shape:raise ValueError('Mask shapes differ')
    conflict |= (target!=255)&(incoming!=255)&(target!=incoming)
    take=(incoming!=255)&~conflict
    target[take]=incoming[take];target[conflict]=255


def place_surface(chunk, heights, palette, block_ids):
    """Write only the measured skin; no invented soil depth or solid extrusion."""
    yy=np.asarray(heights).T
    pp=np.asarray(palette).T
    if yy.shape!=(16,16) or pp.shape!=(16,16):raise ValueError('Full aligned chunk grids required')
    xx,zz=np.indices((16,16));valid=yy!=-32768
    for cy in np.unique(yy[valid]//16):
        section=chunk.blocks.get_sub_chunk(int(cy)).copy()
        take=valid&(yy//16==cy)
        section[xx[take],yy[take]%16,zz[take]]=block_ids[pp[take]]
        chunk.blocks.add_sub_chunk(int(cy),section)


def finalize_display_heightmap(chunk):
    """Amulet does not compute this for new chunks. Store signed absolute Y+1.

    Native Data3D uses row-major Z,X, while block sections are X,Y,Z. Empty
    columns use the world floor (-64), rather than an invented surface at Y=-1.
    """
    top=np.full((16,16),-65,np.int16)
    for cy in chunk.blocks.sub_chunks:
        section=chunk.blocks.get_sub_chunk(cy)
        occupied=section!=0  # Palette entry zero is explicitly registered as air.
        local=np.max(np.where(occupied,np.arange(16)[None,:,None]+cy*16,-65),axis=1)
        np.maximum(top,local,out=top)
    chunk.misc['height']=(top.T+1).astype(np.int16)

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


def validate_point_payload(arrays,width,height):
    """Reject malformed/duplicate overlays before a native world is created."""
    keys=('point_chunk','point_x','point_z','point_y','point_colour')
    n=len(arrays['point_y'])
    if width%16 or height%16 or n>8_000_000:raise ValueError('Bounded chunk-aligned point overlay required')
    for key in keys:
        a=np.asarray(arrays[key])
        if a.shape!=(n,) or not np.issubdtype(a.dtype,np.integer):raise ValueError('Paired integer point arrays required')
    cid=arrays['point_chunk']
    if np.any(cid<0) or np.any(cid>=(width//16)*(height//16)) or np.any(np.diff(cid.astype(np.int64))<0):raise ValueError('Sorted in-bounds point chunks required')
    if any(np.any(arrays[k]<0) or np.any(arrays[k]>15) for k in ('point_x','point_z')):raise ValueError('Native local point coordinate outside chunk')
    if np.any(arrays['point_y'] < -64) or np.any(arrays['point_y']>=320) or np.any(arrays['point_colour']<=0) or np.any(arrays['point_colour']>=len(BLOCKS)):
        raise ValueError('Point height/palette outside native bounds')
    encoded=((cid.astype(np.int64)*256+arrays['point_x'].astype(np.int64)*16+arrays['point_z'])*384+arrays['point_y']+64)
    if len(np.unique(encoded))!=n:raise ValueError('Duplicate display point voxel')


def validate_preview_identity(packed, meta, *, allow_model_preview=False):
    """Bind experimental overlays to artifacts without loading executable models.

    Model previews require an explicit opt-in on the diagnostic exporter. This
    does not change any production repair gate.
    """
    import hashlib
    def digest(path):
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    if digest(packed/'sources.npz') != meta['payload_sha256']:
        raise ValueError('Source payload identity mismatch')
    if meta.get('model_inference') is False:
        return
    if meta.get('model_inference') is not True or not allow_model_preview:
        raise ValueError('Model inference requires explicit experimental preview opt-in')
    if meta.get('production_repair') is not False or meta.get('preview_kind') != 'unaccepted_model_reconstruction':
        raise ValueError('Model overlays must be unaccepted diagnostic reconstructions')
    artifacts = meta.get('model_artifacts', {})
    if set(artifacts) != {'model','predictions'}:
        raise ValueError('Model and prediction identities required')
    for record in artifacts.values():
        name=record['file']
        if not isinstance(name,str) or name in {'.','..'} or '/' in name or '\\' in name:
            raise ValueError('Artifact must be a local filename')
        if digest(packed/name) != record['sha256']:
            raise ValueError('Model preview artifact identity mismatch')


def point_voxel_position(arrays,index,width,offset_xz):
    cid=int(arrays['point_chunk'][index]);cx=cid%(width//16);cz=cid//(width//16)
    return [offset_xz[0]+cx*16+int(arrays['point_x'][index]),int(arrays['point_y'][index]),offset_xz[1]+cz*16+int(arrays['point_z'][index])]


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
    """Amulet does not compute this for new chunks. Store Y+1 above min Y=-64.

    Native Data3D uses row-major Z,X, while block sections are X,Y,Z. Empty
    columns store zero. Minecraft-saved v9 chunks use top Y+65; treating
    this as absolute Y+1 shifts metadata down by 64 blocks.
    """
    top=np.full((16,16),-65,np.int16)
    for cy in chunk.blocks.sub_chunks:
        section=chunk.blocks.get_sub_chunk(cy)
        occupied=section!=0  # Palette entry zero is explicitly registered as air.
        local=np.max(np.where(occupied,np.arange(16)[None,:,None]+cy*16,-65),axis=1)
        np.maximum(top,local,out=top)
    chunk.misc['height']=(top.T+65).astype(np.int16)


def source_anchor_blocks(arrays,width,height,xyz):
    """Resolve measured anchor voxels against a hash-checked raw source payload.

    Source colours encode provider context, never accepted structural labels.
    This lets native previews bind mixed/unclassified anchors without silently
    assuming every measured point was classified as a building.
    """
    p=np.asarray(xyz,float)
    if p.ndim!=2 or p.shape[1]!=3 or not np.isfinite(p).all():raise ValueError('Finite source anchor XYZ required')
    voxels=np.floor(np.round(p,8)).astype(int);names=[]
    for x,y,z in voxels:
        if not 0<=x<width or not 0<=z<height or not -64<=y<320:raise ValueError('Source anchor outside source grid')
        cid=(z//16)*(width//16)+x//16
        chunks=arrays['point_chunk']
        if cid>np.iinfo(chunks.dtype).max:raise ValueError('Anchor is not one unique measured source voxel')
        typed=chunks.dtype.type(cid)  # Avoid casting the complete cloud for each scalar query.
        lo=int(np.searchsorted(chunks,typed,side='left'));hi=int(np.searchsorted(chunks,typed,side='right'))
        take=(arrays['point_x'][lo:hi]==x%16)&(arrays['point_z'][lo:hi]==z%16)&(arrays['point_y'][lo:hi]==y)
        found=np.flatnonzero(take)
        if len(found)!=1:raise ValueError('Anchor is not one unique measured source voxel')
        names.append('minecraft:'+BLOCKS[int(arrays['point_colour'][lo+found[0]])])
    return names

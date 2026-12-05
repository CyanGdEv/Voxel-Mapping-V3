"""Durable full-construction stream. Geometry is paged independently of events.

Fixed-width LE x/y/z/material records keep paused previews on disk, not in the
worker's IPC queue. Every delivered reconstruction record is retained, including
later-overridden overlaps; the viewer applies the exporter's composition policy.
"""
import base64
import json
import struct
import zlib
from pathlib import Path
from .palette import FEATURE_PALETTE

RECORD=struct.Struct('<iiii')
FORMAT='voxel-mapper-placements-v1'
SURFACE_FORMAT='voxel-mapper-surface-v2'
OVERVIEW_FORMAT='voxel-mapper-overview-v3'
MAX_TILES=65536
COMPACT=struct.Struct('<hhhH')
SAMPLE_SIDE=6
PER_CHUNK=2048
PALETTE=[{'id':i+1,'kind':kind,'name':name,'priority':priority,'confidence':'inferred'}
         for i,(kind,(name,priority)) in enumerate(FEATURE_PALETTE.items())]
IDS={entry['kind']:entry['id'] for entry in PALETTE}

class PlacementWriter:
    def __init__(self,folder,palette=None):
        self.folder=Path(folder);self.count=0
        palette=palette or PALETTE
        self.ids={entry["kind"]:entry["id"] for entry in palette}
        (self.folder/'preview.json').write_text(json.dumps({'format':FORMAT,'stride':RECORD.size,'palette':palette,
            'coordinates':'Source x=east,y=up,z=north. Native display z=-z-1.','materials':'Inferred export palette; original preview textures are not official game assets.'}),encoding='utf-8')
        self.stream=(self.folder/'placements.bin').open('wb')

    def write(self,records):
        data=bytearray()
        for record in records:
            data.extend(RECORD.pack(record['x'],record['y'],record['z'],self.ids[record['kind']]))
        self.stream.write(data);self.stream.flush()
        self.count+=len(records)

    def write_native(self,cx,cz,volume,start):
        import numpy as np
        x,y,z=np.nonzero(volume)
        cells=np.empty((len(x),4),dtype='<i4')
        cells[:,0]=cx*16+x;cells[:,1]=start+y;cells[:,2]=-(cz*16+z)-1;cells[:,3]=volume[x,y,z]+1
        self.stream.write(cells.tobytes());self.stream.flush();self.count+=len(x)

    def close(self):self.stream.close()


def surface_cells(volume,limit=PER_CHUNK):
    """Actual non-air cells, prioritising column tops, then exposed sides.
    The outer cut sides are not treated as air. This is a visual subset only.
    """
    import numpy as np
    if volume.ndim!=3 or volume.shape[0]!=16 or volume.shape[2]!=16 or not 1<=volume.shape[1]<=384:
        raise ValueError("Invalid preview volume.")
    if not 256<=limit<=PER_CHUNK:raise ValueError("Invalid preview cap.")
    solid=volume!=0
    # The highest actual block of each occupied column is always retained.
    top=np.zeros_like(solid)
    x,z=np.where(solid.any(axis=1))
    y=volume.shape[1]-1-np.argmax(solid[:,::-1,:],axis=1)[x,z]
    top[x,y,z]=True
    exposed=np.zeros_like(solid)
    exposed[1:,:,:]|=~solid[:-1,:,:]
    exposed[:-1,:,:]|=~solid[1:,:,:]
    exposed[:,:,1:]|=~solid[:,:,:-1]
    exposed[:,:,:-1]|=~solid[:,:,1:]
    exposed[:,:-1,:]|=~solid[:,1:,:]
    rest=np.argwhere(exposed&solid&~top)
    budget=limit-len(x)
    if len(rest)>budget:
        rest=rest[np.arange(budget,dtype=np.int64)*len(rest)//budget] if budget else rest[:0]
    coords=np.concatenate((np.column_stack((x,y,z)),rest),axis=0)
    # Bottom-up local reveal, deterministic within each height.
    return coords[np.lexsort((coords[:,0],coords[:,0]+coords[:,2],coords[:,1]))]

class SurfaceWriter:
    """At most 36 centre chunks and 73,728 exact sampled cells.
    Local x/z offsets use signed 16-bit records; absolute origin is retained.
    No mutation of the input volumes or export policy.
    """
    def __init__(self,folder,palette,shape):
        self.folder=Path(folder);self.count=0;self.sample_chunks=0
        h,w=shape
        if min(h,w)<16 or h%16 or w%16 or h*w>4_000_000:raise ValueError("Invalid preview extent.")
        self.nx,self.nz=min(SAMPLE_SIDE,w//16),min(SAMPLE_SIDE,h//16)
        self.cx0,self.cz0=(w//16-self.nx)//2,(h//16-self.nz)//2
        self.origin=[self.cx0*16,0,-self.cz0*16-1]
        self.palette_size=len(palette)
        self.info={"format":SURFACE_FORMAT,"stride":COMPACT.size,"palette":palette,
                   "origin":self.origin,"preview_kind":"bounded_surface_sample",
                   "sample_extent_m":[self.nx*16,self.nz*16],"sample_chunk_limit":self.nx*self.nz,
                   "total_chunks":w*h//256,"maximum_records":self.nx*self.nz*PER_CHUNK,
                   "coordinates":"Relative x/y/z plus origin; native display z=-z-1.",
                   "materials":"Exact sampled block IDs; simplified display; not complete world geometry."}
        self.stream=(self.folder/"placements.bin").open("wb")
        (self.folder/"preview.json").write_text(json.dumps(self.info),encoding="utf-8")
    def write_native(self,cx,cz,volume,start):
        import numpy as np
        if not (self.cx0<=cx<self.cx0+self.nx and self.cz0<=cz<self.cz0+self.nz):return
        if start<-64 or start+volume.shape[1]>320:raise ValueError("Invalid preview vertical range.")
        if int(volume.min())<0 or int(volume.max())>=self.palette_size:raise ValueError("Invalid preview palette.")
        xyz=surface_cells(volume)
        x,y,z=xyz.T
        cells=np.empty((len(x),4),dtype="<i2")
        cells[:,0]=(cx-self.cx0)*16+x
        cells[:,1]=start+y
        cells[:,2]=-((cz-self.cz0)*16+z)
        cells[:,3]=volume[x,y,z]+1
        if self.count+len(cells)>self.info["maximum_records"]:raise ValueError("Preview record cap exceeded.")
        self.stream.write(cells.tobytes());self.stream.flush()
        self.count+=len(cells);self.sample_chunks+=1
    def close(self):self.stream.close()

def overview_step(shape):
    h,w=shape
    if min(h,w)<16 or h%16 or w%16 or h*w>4_000_000:raise ValueError("Invalid preview extent.")
    for step in (1,2,4,8,16):
        if (h//step)*(w//step)<=MAX_TILES and max(h,w)//step<=32767:return step
    raise ValueError("Overview extent exceeds compact coordinate range.")

def overview_cells(volume,step,start):
    """One measured/composed column top per occupied tile.
    Prefer the column nearest the centre, not the highest outlier.
    The material and height come from the same actual voxel.
    """
    import numpy as np
    if volume.ndim!=3 or volume.shape[0]!=16 or volume.shape[2]!=16 or not 1<=volume.shape[1]<=384 or start<-64 or start+volume.shape[1]>320:
        raise ValueError("Invalid overview volume.")
    if step not in (1,2,4,8,16):raise ValueError("Invalid overview step.")
    solid=volume!=0
    occupied=solid.any(axis=1)
    tops=volume.shape[1]-1-np.argmax(solid[:,::-1,:],axis=1)
    n=16//step
    cells=occupied.reshape(n,step,n,step).transpose(0,2,1,3).reshape(n,n,step*step)
    axis=np.arange(step)*2-(step-1)
    distance=(axis[:,None]**2+axis[None,:]**2).ravel()
    scores=np.where(cells,distance,10000)
    choice=scores.argmin(axis=2)
    tx,tz=np.where(cells.any(axis=2))
    pick=choice[tx,tz]
    x=tx*step+pick//step;z=tz*step+pick%step
    y=tops[x,z]
    return np.column_stack((tx,y+start,tz,volume[x,y,z].astype(np.int32)+1))

class OverviewWriter:
    """Whole-extent area-adaptive surface tiles. Visual LOD only."""
    def __init__(self,folder,palette,shape):
        self.folder=Path(folder);self.count=0;self.sample_chunks=0
        h,w=shape;self.step=overview_step(shape)
        self.width=w;self.height=h;self.palette_size=len(palette)
        self.info={"format":OVERVIEW_FORMAT,"stride":COMPACT.size,"palette":palette,
                   "origin":[0,0,0],"preview_kind":"whole_area_overview",
                   "sample_extent_m":[w,h],"tile_size_m":self.step,
                   "total_chunks":w*h//256,"maximum_records":w*h//self.step**2,
                   "coordinates":"Tile indices x and reflected z; y is actual block altitude.",
                   "materials":"Representative composed column tops expanded to visual tiles; not exact geometry at coarse resolution."}
        self.stream=(self.folder/"placements.bin").open("wb")
        (self.folder/"preview.json").write_text(json.dumps(self.info),encoding="utf-8")
    def write_native(self,cx,cz,volume,start):
        import numpy as np
        if not (0<=cx<self.width//16 and 0<=cz<self.height//16):raise ValueError("Overview chunk outside extent.")
        if int(volume.min())<0 or int(volume.max())>=self.palette_size:raise ValueError("Invalid overview palette.")
        cells=overview_cells(volume,self.step,start)
        cells[:,0]+=cx*(16//self.step)
        cells[:,2]=-(cells[:,2]+cz*(16//self.step))-1
        if self.count+len(cells)>self.info["maximum_records"]:raise ValueError("Overview tile cap exceeded.")
        self.stream.write(cells.astype("<i2").tobytes());self.stream.flush()
        self.count+=len(cells);self.sample_chunks+=1
    def close(self):self.stream.close()

def metadata(folder):
    folder=Path(folder)
    result=json.loads((folder/'preview.json').read_text(encoding='utf-8'))
    stride={FORMAT:RECORD.size,SURFACE_FORMAT:COMPACT.size,OVERVIEW_FORMAT:COMPACT.size}.get(result['format'])
    if not stride or result['stride']!=stride:raise ValueError('Unsupported construction stream')
    result['records']=(folder/'placements.bin').stat().st_size//stride
    return result


def read_page(folder,offset,limit=4096,compressed=False):
    if type(offset) is not int or offset<0 or type(limit) is not int or not 1<=limit<=4096:
        raise ValueError('Invalid construction stream page')
    info=metadata(folder);stride=info['stride']
    path=Path(folder)/'placements.bin'
    available=path.stat().st_size//stride
    count=min(limit,max(0,available-offset))
    with path.open('rb') as stream:
        stream.seek(offset*stride);data=stream.read(count*stride)
    if len(data)%stride:raise ValueError('Construction stream is truncated')
    result={'offset':offset,'count':len(data)//stride,'available':available}
    if info['format'] in (SURFACE_FORMAT,OVERVIEW_FORMAT):
        result.update(encoding='i16-relative-v1',origin=info['origin'],compression='none')
        if compressed is True and data:
            packed=zlib.compress(data,1)
            if len(packed)<len(data):data=packed;result['compression']='deflate'
    result['data']=base64.b64encode(data).decode('ascii')
    return result

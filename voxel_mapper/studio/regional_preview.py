"""Bounded visual overview from verified native chunk volumes.

For tiles larger than a chunk, choose the central in-bounds chunk, then its
nearest occupied column to the chunk centre. An empty chosen chunk leaves a
hole rather than inventing a surface. Exact representative block and altitude,
not exact footprint. Region callbacks flush only after journal commit.
"""
import json
from pathlib import Path
from .preview_stream import COMPACT,OVERVIEW_FORMAT,MAX_TILES,overview_cells

MAX_AREA=25_080_064

def grid(shape):
    h,w=shape
    if any(type(v) is not int or v<16 or v%16 for v in (h,w)) or h*w>MAX_AREA:
        raise ValueError("Invalid regional preview extent.")
    for step in (1,2,4,8,16,32,64,128,256,512,1024):
        nx=(w+step-1)//step;nz=(h+step-1)//step
        if nx*nz<=MAX_TILES and max(nx,nz)<=32767:return step,nx,nz
    raise ValueError("Regional overview exceeds compact range.")

class RegionalOverview:
    def __init__(self,folder,palette,shape):
        self.folder=Path(folder);self.height,self.width=shape
        self.step,self.nx,self.nz=grid(shape)
        self.count=0;self.pending=bytearray();self.seen=set();self.palette_size=len(palette)
        self.info={"format":OVERVIEW_FORMAT,"stride":COMPACT.size,"palette":palette,"origin":[0,0,0],
                   "preview_kind":"whole_area_overview","regional_preview":True,
                   "sample_extent_m":[self.width,self.height],"tile_size_m":self.step,
                   "maximum_records":self.nx*self.nz,"total_chunks":self.width*self.height//256,
                   "coordinates":"Global native tile indices x and reflected z; actual block altitude.",
                   "materials":"Visual samples from verified chunk volumes, expanded to coarse tiles. Empty representative chunks omitted; not full geometry."}
        self.stream=(self.folder/"placements.bin").open("xb")
        try:
            (self.folder/"preview.json").write_text(json.dumps(self.info),encoding="utf-8")
        except Exception:
            self.stream.close()
            raise
    def write_native(self,cx,cz,volume,start):
        if not (0<=cx<self.width//16 and 0<=cz<self.height//16):raise ValueError("Regional preview chunk outside extent.")
        step=self.step
        if step>16:
            span=step//16;tx=cx//span;tz=cz//span
            # Midpoint of the actual clipped chunk interval at world edges.
            x0=tx*span;z0=tz*span
            x1=min(x0+span,self.width//16);z1=min(z0+span,self.height//16)
            if cx!=(x0+x1-1)//2 or cz!=(z0+z1-1)//2:return
            cells=overview_cells(volume,16,start)
            offsets=(tx,tz)
        else:
            cells=overview_cells(volume,step,start)
            offsets=(cx*(16//step),cz*(16//step))
        for x,y,z,id in cells.tolist():
            tx=x+offsets[0];tz=z+offsets[1]
            if not (0<=tx<self.nx and 0<=tz<self.nz and 1<id<=self.palette_size):raise ValueError("Regional preview sample outside grid or palette.")
            key=tx+self.nx*tz
            if key in self.seen:raise ValueError("Duplicate regional overview tile.")
            if len(self.seen)>=self.info["maximum_records"]:raise ValueError("Regional overview record cap exceeded.")
            self.seen.add(key);self.pending.extend(COMPACT.pack(tx,y,-tz-1,id))
    def commit_region(self):
        self.stream.write(self.pending);self.stream.flush()
        self.count+=len(self.pending)//COMPACT.size;self.pending.clear()
    def close(self):
        # Never flush an uncommitted region.
        self.pending.clear();self.stream.close()

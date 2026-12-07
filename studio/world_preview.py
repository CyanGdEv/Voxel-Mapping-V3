"""Bounded real block preview, derived from the same composer as the exporter."""
import hashlib
import json
from pathlib import Path

MAX_INSTANCES = 80000
MAX_CHUNK_SIDE = 6
SCHEMA = 1

def sample_blocks(arrays, meta, compose, *, max_instances=MAX_INSTANCES):
    import numpy as np
    h,w=meta["shape"]
    if min(h,w)<16 or h%16 or w%16 or h*w>4_000_000:
        raise ValueError("Invalid preview dimensions.")
    palette=meta["native_palette"]
    base=int(meta["ground_base_y"])
    # Use a contiguous centre patch. Shrink, rather than dropping arbitrary blocks,
    # when the exposed shell exceeds the display budget.
    for side in range(MAX_CHUNK_SIDE,0,-1):
        nx,nz=min(side,w//16),min(side,h//16)
        cx0,cz0=(w//16-nx)//2,(h//16-nz)//2
        chunks=[]
        for cz in range(cz0,cz0+nz):
            for cx in range(cx0,cx0+nx):
                volume,start=compose(arrays,cx,cz,base)
                if volume.ndim!=3 or volume.shape[0]!=16 or volume.shape[2]!=16 or volume.shape[1]<1 or start < -64 or start+volume.shape[1]>320:
                    raise ValueError("Invalid composed volume.")
                if volume.min()<0 or volume.max()>=len(palette):
                    raise ValueError("Unknown block in preview.")
                chunks.append((cx,cz,volume,start))
        ymin=min(c[3] for c in chunks)
        ymax=max(c[3]+c[2].shape[1] for c in chunks)
        volume=np.zeros((nx*16,ymax-ymin,nz*16),dtype=np.uint16)
        for cx,cz,v,y in chunks:
            x=(cx-cx0)*16;z=(cz-cz0)*16
            volume[x:x+16,y-ymin:y-ymin+v.shape[1],z:z+16]=v
        solid=volume!=0
        # Include cut edges of the sampled patch and exposed surfaces.
        # Do not animate the hidden backing or underside of the base.
        empty=np.pad(~solid,1,constant_values=True)
        visible=solid & (empty[:-2,1:-1,1:-1]|empty[2:,1:-1,1:-1]|
                         empty[1:-1,2:,1:-1]|
                         empty[1:-1,1:-1,:-2]|empty[1:-1,1:-1,2:])
        count=int(visible.sum())
        if count>max_instances:
            continue
        x,y,z=np.where(visible)
        # Bottom-up reveal, with a diagonal sweep within each level.
        order=np.lexsort((x,x+z,y))
        blocks=np.column_stack((x[order],y[order],z[order],volume[x[order],y[order],z[order]])).tolist()
        return {"schema":SCHEMA,"kind":"composed_surface_sample","origin":[cx0*16,ymin,cz0*16],
                "size":[nx*16,ymax-ymin,nz*16],"world_size":[w,h],
                "sample_chunks":nx*nz,"total_chunks":w*h//256,
                "sample_non_air_blocks":int(solid.sum()),"rendered_blocks":count,
                "palette":palette,"blocks":blocks}
    raise ValueError("Even one chunk exceeds preview rendering budget.")

def write_preview(packed,root):
    import numpy as np
    from tools.generate_surveyed_park import chunk_volume,NAMES
    from voxel_mapper.public_evidence import sha
    meta=json.loads((packed/"park.json").read_text())
    if meta["native_palette"]!=NAMES or sha(packed/"park.npz")!=meta["payload_sha256"]:
        raise ValueError("Packed geometry identity mismatch.")
    with np.load(packed/"park.npz",allow_pickle=False) as data:
        arrays=dict(data)
    result=sample_blocks(arrays,meta,chunk_volume)
    result["packed_sha256"]=meta["payload_sha256"]
    tmp=root/"preview.tmp"
    tmp.write_text(json.dumps(result,separators=(",",":")),encoding="utf-8")
    tmp.replace(root/"preview.json")

def optional_preview(packed,root):
    # A graphics failure is not a world-export failure.
    try:
        write_preview(packed,root)
    except Exception:
        (root/"preview-unavailable").write_text("Preview sample unavailable.",encoding="utf-8")

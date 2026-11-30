"""Native feature continuity helpers; geometry and height evidence stay separate."""
import struct
import numpy as np

class NativeBlocks:
    def __init__(self, root):
        from voxel_mapper.bedrock_patch import snapshot
        from amulet.level.formats.leveldb_world.interface.chunk.base_leveldb_interface import BaseLevelDBInterface
        self.records=snapshot(root);self.codec=BaseLevelDBInterface();self.cache={}
    def get(self,x,y,z):
        key=struct.pack('<ii',x//16,z//16)+b'\x2f'+struct.pack('b',y//16)
        if key not in self.records:return 'minecraft:air',{}
        if key not in self.cache:self.cache[key]=self.codec._load_palette_blocks(self.records[key][3:])[:2]
        values,palette=self.cache[key];entry=palette[int(values[x%16,y%16,z%16])].compound
        return entry['name'].py_str,{k:v.py_data for k,v in entry['states'].items()}

def ring_height_profile(stations, anchor_stations, anchor_heights, length, *, max_gap=8., edge_distance=2.):
    """Interpolate only bounded gaps along ONE closed ring, not across courtyards.

    Original measured anchors are the only support; generated values never feed
    another interpolation. End-of-array neighbours wrap around the ring seam.
    """
    stations=np.asarray(stations,float);s=np.asarray(anchor_stations,float);v=np.asarray(anchor_heights,float)
    if length<=0 or s.shape!=v.shape or not np.isfinite(s).all() or not np.isfinite(v).all():raise ValueError('Finite paired ring evidence required')
    result=np.full(stations.shape,np.nan)
    if not len(s):return result
    order=np.argsort(s);s=s[order];v=v[order]
    s=np.concatenate([s-length,s,s+length]);v=np.tile(v,3)
    for i,t in enumerate(stations):
        j=int(np.searchsorted(s,t));j=min(max(j,1),len(s)-1);left,right=s[j-1],s[j];dl,dr=t-left,right-t
        if min(dl,dr)<=edge_distance:result[i]=v[j-1] if dl<=dr else v[j]
        elif right-left<=max_gap and abs(v[j]-v[j-1])<=3:
            result[i]=np.interp(t,[left,right],[v[j-1],v[j]])
    return result

def bounded_roof_holes(mask, support, heights, *, max_cells=64, max_distance=4.):
    """Fill small enclosed missing components inside one footprint from original roof support.

    Exterior-reaching gaps, courtyard holes and inconsistent planes remain open.
    """
    from scipy.ndimage import label,binary_dilation
    from scipy.spatial import cKDTree
    holes,n=label(mask & ~support);out={}
    for region in range(1,n+1):
        hole=holes==region
        if hole.sum()>max_cells:continue
        if hole[0,:].any() or hole[-1,:].any() or hole[:,0].any() or hole[:,-1].any():continue
        border=binary_dilation(hole,structure=np.ones((3,3),bool))&~hole
        if np.any(border&~mask):continue
        zz,xx=np.where(border&support)
        if len(xx)<6:continue
        xyz=np.column_stack([xx,zz]);levels=heights[zz,xx];z,x=np.where(hole);query=np.column_stack([x,z])
        if np.max(cKDTree(xyz).query(query)[0])>max_distance:continue
        origin=xyz.mean(0);design=np.column_stack([xyz-origin,np.ones(len(xyz))]);fit=np.linalg.lstsq(design,levels,rcond=None)[0]
        if np.linalg.norm(fit[:2])>1.25 or np.max(np.abs(design@fit-levels))>.75:continue
        for (qx,qz),height in zip(query,np.column_stack([query-origin,np.ones(len(query))])@fit):out[(int(qx),int(qz))]=float(height)
    return out

def boundary_column_levels(x,z,cells,ground,blocked,*,max_rise=3):
    """Join mapped boundary columns across terrain steps without crossing routes."""
    if blocked[z,x]:return range(0)
    bottom=int(ground[z,x])+1
    neighbours=[int(ground[nz,nx])+1 for nx,nz in ((x-1,z),(x+1,z),(x,z-1),(x,z+1)) if (nx,nz) in cells and not blocked[nz,nx]]
    return range(bottom,min(max([bottom,*neighbours]),bottom+max_rise)+1)

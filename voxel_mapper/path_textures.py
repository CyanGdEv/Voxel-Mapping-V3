"""Texture-only world-generation pass over fixed surveyed paving geometry."""
import hashlib
import numpy as np

def apply_palette_textures(ground,labels,path_mask,height,barriers,palettes,*,origin=(0,0),seed=0):
    """Return block names and weathering flags; never change geometry/labels.

    palettes maps appearance IDs to explicit (block_name,weight) pairs. Exact
    Minecraft mixes are caller-configurable; appearance does not prove material.
    Weathering is procedural decoration on class3 beside class4, not evidence.
    """
    ground=np.asarray(ground);labels=np.asarray(labels);path=np.asarray(path_mask,dtype=bool);height=np.asarray(height);barriers=np.asarray(barriers,dtype=bool)
    if ground.ndim!=2 or any(a.shape!=ground.shape for a in (labels,path,height,barriers)):raise ValueError('Aligned grids required')
    if not np.isin(labels,[1,2,3,4,5,255]).all():raise ValueError('User appearance namespace required')
    for code,choices in palettes.items():
        if code not in (1,2,3,4,5)or not choices or any(not isinstance(n,str)or not n or not np.isfinite(w)or w<=0 for n,w in choices):raise ValueError('Explicit positive palette weights required')
    out=ground.astype(object).copy();weather=np.zeros(ground.shape,bool);h,w=ground.shape
    def number(x,z,tag):return int.from_bytes(hashlib.blake2b(f'{seed}:{x+origin[0]}:{z+origin[1]}:{tag}'.encode(),digest_size=8).digest(),'little')/2**64
    for z,x in zip(*np.where(path&~barriers&np.isin(labels,list(palettes)))):
        choices=palettes[int(labels[z,x])];total=sum(weight for _,weight in choices);target=number(x,z,'base')*total
        for name,weight in choices:
            target-=weight
            if target<0:out[z,x]=name;break
        if labels[z,x]==5:weather[z,x]=True
        if labels[z,x]!=3 or 4 not in palettes:continue
        # Contact only: no spreading across grass, barriers, holes or another level.
        contact=any(0<=nx<w and 0<=nz<h and path[nz,nx]and not barriers[nz,nx]and labels[nz,nx]==4 and abs(float(height[z,x])-float(height[nz,nx]))<=.5 for nx,nz in [(x-1,z),(x+1,z),(x,z-1),(x,z+1)])
        if contact and number(x,z,'weather')<.3:
            out[z,x]=palettes[4][0][0];weather[z,x]=True
    return {'blocks':out,'procedural_weathering':weather,'geometry_changed':False,'training_labels_changed':False}

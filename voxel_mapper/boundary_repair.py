"""Bounded continuous boundary repair; no broad dilation or filled enclosures."""
import numpy as np
from scipy.ndimage import binary_dilation
EMPTY=-32768
DIRECTIONS=((0,1),(1,0),(1,1),(1,-1))

def shift(a,dz,dx,fill=0):
    """Sample a[z+dz,x+dx], with no wraparound at grid edges."""
    h,w=a.shape
    out=np.full_like(a,fill)
    if abs(dz)>=h or abs(dx)>=w:return out
    z0,z1=max(0,-dz),min(h,h-dz);x0,x1=max(0,-dx),min(w,w-dx)
    out[z0:z1,x0:x1]=a[z0+dz:z1+dz,x0+dx:x1+dx]
    return out

def repair(top,ground,protected,*,max_gap=3,max_rise=4):
    """Fill a missing run only between aligned, supported same-type segments.

    Both endpoints must have an outward continuation, limiting accidental links
    between parallel barriers. Every intermediate cell must be free, and the
    whole run must pass the terrain-rise check before any voxel is added.
    """
    original=top!=EMPTY
    blocked=protected|original
    relative=np.where(original,np.maximum(1,top.astype(np.int32)-ground),0)
    out=top.copy();h,w=top.shape
    horizontal=np.zeros_like(original);diagonal=np.zeros_like(original)
    for dz,dx in DIRECTIONS:
        # All decisions use the original mask, so repairs cannot cascade.
        for gap in range(1,max_gap+1):
            end=gap+1
            start=original & shift(original,-dz,-dx,False) & shift(original,dz*end,dx*end,False) & shift(original,dz*(end+1),dx*(end+1),False)
            if not start.any():continue
            first_ground=ground.astype(np.int32)
            last_ground=shift(first_ground,dz*end,dx*end)
            last_height=shift(relative,dz*end,dx*end)
            start &= np.abs(first_ground-last_ground)<=max_rise
            for i in range(1,end):
                start &= ~shift(blocked,dz*i,dx*i,True)
                expected=first_ground+(last_ground-first_ground)*(i/end)
                start &= np.abs(shift(first_ground,dz*i,dx*i)-expected)<=max_rise
            zz,xx=np.where(start)
            if not len(xx):continue
            for i in range(1,end):
                z,x=zz+dz*i,xx+dx*i
                height=np.maximum(1,np.rint(relative[zz,xx]+(last_height[zz,xx]-relative[zz,xx])*(i/end))).astype(np.int32)
                levels=np.minimum(319,ground[z,x].astype(np.int32)+height)
                out[z,x]=np.maximum(out[z,x],levels)
                horizontal[z,x]=True
    # A diagonal-only contact is not a connected Minecraft fence/wall.
    # Add one orthogonal corner cell, not both, wherever neither exists.
    occupied=out!=EMPTY
    for dz,dx in ((1,1),(1,-1)):
        pair=occupied&shift(occupied,dz,dx,False)&~shift(occupied,dz,0,False)&~shift(occupied,0,dx,False)
        zz,xx=np.where(pair)
        for z,x in zip(zz,xx):
            z2,x2=z+dz,x+dx
            if abs(int(ground[z,x])-int(ground[z2,x2]))>max_rise:continue
            choices=[(z2,x),(z,x2)]
            if any(out[a,b]!=EMPTY for a,b in choices):continue
            choices=[(a,b) for a,b in choices if not protected[a,b] and abs(int(ground[a,b])-int(ground[z,x]))<=max_rise and abs(int(ground[a,b])-int(ground[z2,x2]))<=max_rise]
            if not choices:continue
            a,b=min(choices,key=lambda p:(abs(2*int(ground[p])-int(ground[z,x])-int(ground[z2,x2])),p))
            rel=max(1,int(round((int(out[z,x])-int(ground[z,x])+int(out[z2,x2])-int(ground[z2,x2]))/2)))
            out[a,b]=min(319,int(ground[a,b])+rel);diagonal[a,b]=True
    added=(out!=EMPTY)&~original
    if np.any(added&protected):raise ValueError("Boundary repair crosses protected feature")
    return out,{"aligned_gap_columns":int(horizontal.sum()),"diagonal_join_columns":int(diagonal.sum()),"added_columns":int(added.sum()),"max_gap_m":max_gap}

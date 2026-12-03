"""Bounded connected foliage recovery inside observed canopy columns.

No isolated leaf shells, new trunks, inferred canopy footprint or unsupported
bridge across missing DSM. Recovery is procedural, not verified branch geometry.
"""
from collections import deque
import numpy as np

def recover(blocks,observed,ground,surface,blocked,paths,*,seed=7310,max_distance=6,max_depth=4):
    if not 0<=max_distance<=8 or not 1<=max_depth<=5:raise ValueError("Bounded crown recovery required")
    h,w=observed.shape
    eligible=observed&~blocked&np.isfinite(surface)
    top=np.full((h,w),-32768,np.int32);top[eligible]=np.rint(surface[eligible]).astype(np.int32)-1
    clearance=ground.astype(np.int32)+np.where(paths,3,2)
    eligible&=(top>=clearance)
    cols={}
    for (x,y,z),name in blocks.items():
        if name.endswith("_leaves"):cols.setdefault((x,z),{})[y]=name
    original=set(cols);initial_missing=int(eligible.sum())-sum(bool(eligible[z,x]) for x,z in original)
    queue=deque((x,z,0) for x,z in sorted(original) if eligible[z,x])
    added=0;recovered=set()
    while queue:
        x,z,d=queue.popleft()
        if d>=max_distance:continue
        for dx,dz in ((1,0),(-1,0),(0,1),(0,-1)):
            xx,zz=x+dx,z+dz
            if not(0<=xx<w and 0<=zz<h and eligible[zz,xx]) or (xx,zz) in cols:continue
            hi=int(top[zz,xx]);lo=max(int(clearance[zz,xx]),hi-max_depth+1)
            # A neighboring leaf must actually touch a feasible voxel; merely
            # being near another canopy in plan is not sufficient.
            choices=[y for y in cols[(x,z)] if lo<=y<=hi and (xx,y,zz) not in blocks]
            if not choices:continue
            attach=max(choices)
            if any((xx,y,zz) in blocks for y in range(attach,hi+1)):continue
            # Variable underside; the measured top is always retained.
            noise=((xx*73856093)^(zz*83492791)^seed)%3
            bottom=max(lo,min(attach,hi-noise-1))
            while bottom<attach and any((xx,y,zz) in blocks for y in range(bottom,attach)):bottom+=1
            name=cols[(x,z)][attach];new={}
            for y in range(bottom,hi+1):
                blocks[(xx,y,zz)]=name;new[y]=name;added+=1
            cols[(xx,zz)]=new;recovered.add((xx,zz));queue.append((xx,zz,d+1))
    return {"eligible_missing_columns_before":initial_missing,"recovered_columns":len(recovered),
            "remaining_eligible_missing_columns":initial_missing-len(recovered),"recovered_path_overhang_columns":sum(bool(paths[z,x]) for x,z in recovered),
            "added_leaf_blocks":added,"maximum_distance_m":max_distance,"maximum_column_depth_m":max_depth,
            "inferred_connected_foliage":True}

"""Evidence-gated water/transport conflicts and bridge approach connections.

All inputs are in the existing 1m BNG raster frame. No inferred channel width,
unmapped path corridor, terrain excavation, or guessed ramp is introduced.
"""
from collections import deque
import numpy as np
from scipy.ndimage import distance_transform_edt

EMPTY=-32768
N4=((1,0),(-1,0),(0,1),(0,-1))

def channel_conflicts(core,paths,roads,buildings,wet,terrain,*,max_distance=8.,max_rise=1.):
    """Only explicit water cores connected in plan to lower-level wet evidence.

    A mapped water polygon is required. Roads/buildings are protected. The
    nearest unambiguous wet cell supplies a local elevation check; no blanket
    override of overlapping paths, and no expansion outside the water core.
    """
    core=np.asarray(core,bool)
    result=np.zeros(core.shape,bool)
    z,x=np.where(core)
    if not len(x):return result
    sl=(slice(z.min(),z.max()+1),slice(x.min(),x.max()+1))
    c=core[sl]&~roads[sl]&~buildings[sl]
    p=paths[sl];t=terrain[sl]
    seeds=c&~p&wet[sl]&np.isfinite(t)
    if not seeds.any():return result
    dist,idx=distance_transform_edt(~seeds,return_indices=True)
    near=t[idx[0],idx[1]]
    candidate=c&p&~wet[sl]&np.isfinite(t)&(dist<=max_distance)&(abs(t-near)<=max_rise)
    # A rejected raised crossing cannot be bypassed by accepting isolated
    # low points farther away: grow through mapped low-level wet cells only.
    seen=seeds.copy();q=deque(zip(*np.where(seeds)))
    while q:
        a,b=q.popleft()
        for dz,dx in N4:
            aa,bb=a+dz,b+dx
            if 0<=aa<c.shape[0] and 0<=bb<c.shape[1] and not seen[aa,bb] and (candidate[aa,bb] or (c[aa,bb] and wet[sl][aa,bb] and not p[aa,bb])):
                seen[aa,bb]=True;q.append((aa,bb))
    result[sl]=candidate&seen
    return result

def connect_approach(deck,side,centre,axis,paths,ground,surface,water,blocked,existing,*,max_distance=12):
    """Find a four-connected DSM-supported approach from a deck terminal.

    Heights are half-metre top elevations. Search only mapped path cells;
    a dry terrain-level mapped path is the terminal, not another new deck.
    No bridge footprint extension is emitted unless a real bank is reached.
    """
    h,w=ground.shape
    if not deck:return {},False
    project=lambda x,z:side*((x+.5-centre[0])*axis[0]+(z+.5-centre[1])*axis[1])
    end=max(project(x,z) for x,z in deck)
    starts=[p for p in deck if project(*p)>=end-1.5]
    q=deque((p,deck[p],0,()) for p in sorted(starts));seen=set()
    while q:
        (x,z),top,d,route=q.popleft()
        if d>=max_distance:continue
        for dx,dz in N4:
            xx,zz=x+dx,z+dz;p=(xx,zz)
            if p in deck or p in seen or not(0<=xx<w and 0<=zz<h):continue
            if not paths[zz,xx] or blocked[zz,xx] or existing[zz,xx]!=EMPTY:continue
            if project(xx,zz)<end-2 or project(xx,zz)>end+max_distance:continue
            bank=float(ground[zz,xx]+1);obs=float(surface[zz,xx])
            if not np.isfinite(obs):continue
            # Dry walkable mapped ground is a real endpoint; do not replace it.
            if not water[zz,xx] and abs(bank-top)<=.5 and abs(obs-bank)<=.75:
                return dict(route),True
            level=round(obs*2)/2
            if abs(level-top)>.5 or level<bank+.5 or level>317:continue
            if water[zz,xx] and level<bank+2.5:continue
            seen.add(p);q.append((p,level,d+1,route+((p,level),)))
    return {},False

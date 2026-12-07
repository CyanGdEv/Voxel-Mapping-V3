"""Reject pathological procedural crowns, not measured tree identities.

The visual heuristics describe Minecraft-scale morphology, not species or
survey truth. They never expand the measured footprint or increase its height.
"""
import math
import numpy as np
from scipy.ndimage import maximum_filter

def footprint_quality(valid,height):
    z,x=np.where(valid);area=len(x)
    if not area:return {"plausible":False,"equivalent_diameter_m":0.}
    diameter=2*math.sqrt(area/math.pi)
    short=int(min(np.ptp(x)+1,np.ptp(z)+1))
    # A 15m single-return spike is not sufficient evidence to create a
    # 15m pole. Allow low saplings; genuine very narrow tall trees need review.
    plausible=height<8 or (short>=2 and area>=max(5,int(math.ceil(.035*height**2))) and diameter>=.20*height)
    return {"plausible":bool(plausible),"area_m2":int(area),"minor_span_m":short,"equivalent_diameter_m":float(diameter)}

def lobe_depth(valid,dist_edge,seed):
    """Seeded interior lobes, with soft irregular transitions inside footprint."""
    rng=np.random.default_rng(seed)
    z,x=np.indices(valid.shape);score=dist_edge+rng.random(valid.shape)*.8
    peaks=valid&(score==maximum_filter(np.where(valid,score,-1),size=5))
    result=np.zeros(valid.shape,float)
    for pz,px in zip(*np.where(peaks)):
        r=max(1.4,min(4.,float(dist_edge[pz,px])+float(rng.uniform(.4,1.5))))
        result=np.maximum(result,np.exp(-((x-px)**2+(z-pz)**2)/(2*r*r)))
    return result*valid

def shape_quality(blocks,root,height):
    leaves=[p for p,b in blocks.items() if b.endswith("_leaves")]
    wood=len(blocks)-len(leaves)
    if not leaves:return {"plausible":False,"leaf_blocks":0}
    a=np.array(leaves)
    area=len({(x,z) for x,y,z in leaves});depth=int(np.ptp(a[:,1])+1)
    bare=max(0,int(a[:,1].min()-root[1]))
    minor=int(min(np.ptp(a[:,0])+1,np.ptp(a[:,2])+1))
    # Suppress stems with tiny cap or vertical leaf sheet. A mature narrow
    # conifer still has a substantial vertical crown.
    plausible=height<8 or (area>=max(4,int(math.ceil(.023*height**2))) and minor>=2 and
        depth>=max(3,int(math.ceil(.25*height))) and bare<=.72*height and len(leaves)>=wood*.9)
    return {"plausible":bool(plausible),"leaf_blocks":len(leaves),"leaf_columns":area,
            "crown_depth_blocks":depth,"bare_stem_blocks":bare,"minor_span_blocks":minor,
            "leaf_to_wood_ratio":len(leaves)/max(1,wood)}

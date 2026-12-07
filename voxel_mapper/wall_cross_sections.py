"""Directional DTM cross sections for mapped barrier lines, not wall identification."""
import numpy as np
from scipy.spatial import cKDTree
from scipy.ndimage import map_coordinates

def sections(geom,z,x,terrain,surface,transform,blocked):
    """Sample each side perpendicular to local source line, at 1.5/2.5/3.5m.

    Reject unstable banks, masked neighbours, smooth slopes, and ambiguous
    crests. Results are terrain-step evidence, not a surveyed masonry face.
    """
    n=len(x);valid=np.zeros(n,bool);low=np.full(n,np.nan);high=low.copy();crest=low.copy()
    if transform is None or not n:return valid,low,high,crest
    geom=geom.boundary if geom.geom_type in ("Polygon","MultiPolygon") else geom
    parts=list(geom.geoms) if geom.geom_type=="MultiLineString" else [geom]
    mids=[];normals=[]
    for part in parts:
        if part.geom_type not in ("LineString","LinearRing"):continue
        coords=np.asarray(part.coords)[:,:2]
        for a,b in zip(coords[:-1],coords[1:]):
            d=b-a;length=np.linalg.norm(d)
            if length<.05:continue
            k=max(1,int(np.ceil(length)))
            mids.extend(a+((np.arange(k)+.5)/k)[:,None]*d)
            normals.extend([np.array([-d[1],d[0]])/length]*k)
    if not mids:return valid,low,high,crest
    mids=np.asarray(mids);normals=np.asarray(normals)
    cx,cy=transform*(x+.5,z+.5)
    dist,idx=cKDTree(mids).query(np.c_[cx,cy])
    centre=mids[idx];normal=normals[idx]
    inverse=~transform
    samples=[];masks=[]
    for side in (-1,1):
        vals=[];bad=[]
        for d in (1.5,2.5,3.5):
            q=centre+side*d*normal;col,row=inverse*(q[:,0],q[:,1]);coords=np.vstack((row-.5,col-.5))
            vals.append(map_coordinates(terrain,coords,order=1,mode="constant",cval=np.nan))
            bad.append(map_coordinates(blocked.astype(np.uint8),coords,order=0,mode="constant",cval=1)>0)
        samples.append(np.stack(vals));masks.append(np.stack(bad))
    l,r=samples
    finite=np.isfinite(l).all(0)&np.isfinite(r).all(0)&~np.any(masks[0]|masks[1],axis=0)
    lm=np.median(l,axis=0);rm=np.median(r,axis=0)
    lo=np.minimum(lm,rm);hi=np.maximum(lm,rm);delta=hi-lo
    # Two stable terraces separated by a sharp step, not gradual hillsides.
    stable=(np.ptp(l,axis=0)<=.75)&(np.ptp(r,axis=0)<=.75)
    sharp=np.abs(l[0]-r[0])>=np.maximum(.75,.7*delta)
    central=terrain[z,x];dsm=surface[z,x]
    good=finite&stable&sharp&(dist<=1.5)&(delta>=.75)&(delta<=12)&(central>=lo-.75)&(central<=hi+.75)
    # Crest must be observed near the upper bank; tall vegetation is excluded.
    observed=np.isfinite(dsm)&(dsm>=hi-.5)&(dsm<=hi+2.)
    top=np.where(observed,np.maximum(hi,dsm),hi)
    good&=np.isfinite(top)
    low[good]=lo[good];high[good]=hi[good];crest[good]=top[good];valid=good
    return valid,low,high,crest

"""Region-invariant texture seeds. No inferred geometry or material labels."""
import numpy as np
POLICY="bng-pattern-v1"

def pattern_origin(bounds,transform,shape,crs):
    w,s,e,n=bounds
    if crs!="EPSG:27700" or list(transform)!=[1,0,w,0,-1,n] or list(shape)!=[n-s,e-w] or any(type(x) is not int or x%16 for x in bounds):
        raise ValueError("Regional pattern registration differs.")
    # Global easting and south-positive northing, independent of region extent.
    return w,-n

def global_pattern(x,z,origin):
    x=np.asarray(x,dtype=np.int64)+origin[0]
    z=np.asarray(z,dtype=np.int64)+origin[1]
    return ((x*73856093)^(z*19349663)^171)%100

def composer(meta):
    from tools.generate_surveyed_park import chunk_volume as original
    if "regional_pattern_policy" not in meta:
        if "regional_pattern_origin" in meta:raise ValueError("Unversioned regional pattern origin.")
        return original
    if meta["regional_pattern_policy"]!=POLICY:raise ValueError("Unknown regional pattern policy.")
    origin=pattern_origin(meta["bounds_bng"],meta["grid_transform"],meta["shape"],meta["crs"])
    if list(origin)!=meta.get("regional_pattern_origin"):raise ValueError("Regional pattern origin mismatch.")
    from .regional_variant import chunk_volume
    return lambda arrays,cx,cz,base:chunk_volume(arrays,cx,cz,base,origin=origin)

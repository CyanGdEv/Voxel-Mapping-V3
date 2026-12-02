"""Solid footprint marks and raised horizontal ride projections, not 3D rides."""
import numpy as np
from scipy.ndimage import label, maximum
from shapely.geometry import shape
EMPTY=-32768
RIDE_OFFSET=10
LEGEND={"blue_wool":"Building footprint, at terrain level",
        "yellow_wool":"Mapped ride route, flat Y plane at least 10 blocks above its highest terrain (not actual track height)"}

def ride_kind(p):
    tags=p.get("source_tags",{})
    term=str(p.get("DescriptiveTerm") or "").lower()
    # No generic attraction, railway, or amusement-area outline as track.
    return ("roller coaster" in term or "rollercoaster" in term or term in ("water ride track","log flume track","amusement ride track")
            or tags.get("roller_coaster")=="track" or tags.get("rollercoaster")=="track"
            or tags.get("attraction") in ("roller_coaster","log_flume","river_rafting") and tags.get("area")!="yes"
            or tags.get("waterway")=="log_flume")

def flat_ride_planes(ride,ground,*,boundary=None,bridge=None):
    """A single constant Y per connected mapped route; crossings share a plane.

    Eight-neighbour connectivity keeps diagonal lines together. Disconnected
    source routes are not joined with invented geometry. Raise the whole plane
    if necessary for structural clearance, never step individual marker cells.
    """
    labels,count=label(ride,structure=np.ones((3,3),np.uint8))
    required=ground.astype(np.int32)+RIDE_OFFSET
    if boundary is not None:required=np.maximum(required,boundary.astype(np.int32)+1)
    if bridge is not None:required=np.maximum(required,bridge.astype(np.int32)+3)
    y=np.full(ground.shape,EMPTY,np.int16)
    planes=[]
    if count:
        index=np.arange(1,count+1)
        heights=np.asarray(maximum(required,labels,index),dtype=np.int32)
        terrain_max=np.asarray(maximum(ground,labels,index),dtype=np.int32)
        sizes=np.bincount(labels.ravel(),minlength=count+1)
        lut=np.full(count+1,EMPTY,np.int16)
        valid=(heights>=-64)&(heights<=319)
        lut[index[valid]]=heights[valid]
        y=lut[labels]
        for i in range(count):
            planes.append({"component":i+1,"mapped_columns":int(sizes[i+1]),"terrain_max_y":int(terrain_max[i]),"plane_y":int(heights[i]),"status":"placed" if valid[i] else "withheld_world_height"})
    return y,planes

def build(buildings,ground,features,cells,ids,protected,*,boundary=None,bridge=None):
    b=np.zeros(ground.shape,np.uint16);b[buildings]=ids["blue_wool"]
    guide=b.copy();guide[protected]=0
    ride=np.zeros(ground.shape,bool);rows=[]
    for f in features:
        p=f["properties"]
        if not ride_kind(p):continue
        g=shape(f["geometry"])
        if not g.is_valid or g.is_empty or g.geom_type not in ("LineString","MultiLineString"):continue
        z,x=cells(g,True);ride[z,x]=True
        rows.append({"id":str(p.get("TOID","")),"source":p.get("source","OS MasterMap"),"mapped_columns":int(len(x))})
    ry,planes=flat_ride_planes(ride,ground,boundary=boundary,bridge=bridge)
    visible=ry!=EMPTY
    return {"guide_block":guide,"guide_building_block":b,"guide_ride_mask":ride,"guide_ride_y":ry}, {
        "legend":LEGEND,"building_footprint_columns":int(buildings.sum()),
        "roof_profiles_enabled":False,"ride_marker_offset_blocks":RIDE_OFFSET,
        "ride_plane_mode":"flat_connected_routes","ride_planes":planes,
        "ride_route_columns":int(ride.sum()),"ride_features":rows,
        "visible_ride_columns":int(visible.sum()),
        "ride_columns_hidden_by_protection":0,
        "ride_columns_outside_world_height":int((ride&~visible).sum()),
        "building_columns_hidden_by_protection":int((buildings&protected).sum()),
        "ride_building_overlap_columns":int((ride&buildings).sum()),
        "visible_guide_columns":int((guide!=0).sum()+visible.sum()),
        "visible_by_block":{"blue_wool":int((guide!=0).sum()),"yellow_wool":int(visible.sum())},
        "limitations":["Blue markings are full mapped building footprints; no building shells or roof profiles.","Yellow lines are flat horizontal projections, at least ten blocks above the highest terrain of each connected route; intersecting routes share a plane. Not surveyed track elevations.","Paving and water do not hide raised ride markings. Structural clearance raises the entire plane; an out-of-range plane is withheld and recorded. No unmapped segments inferred."]}

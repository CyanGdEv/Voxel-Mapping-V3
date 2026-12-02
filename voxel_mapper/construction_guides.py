"""Solid footprint marks and raised horizontal ride projections, not 3D rides."""
import numpy as np
from shapely.geometry import shape
EMPTY=-32768
RIDE_OFFSET=10
LEGEND={"blue_wool":"Building footprint, at terrain level",
        "yellow_wool":"Mapped ride route, 10 blocks above local terrain (not actual track height)"}

def ride_kind(p):
    tags=p.get("source_tags",{})
    term=str(p.get("DescriptiveTerm") or "").lower()
    # No generic attraction, railway, or amusement-area outline as track.
    return ("roller coaster" in term or "rollercoaster" in term or term in ("water ride track","log flume track","amusement ride track")
            or tags.get("roller_coaster")=="track" or tags.get("rollercoaster")=="track"
            or tags.get("attraction") in ("roller_coaster","log_flume","river_rafting") and tags.get("area")!="yes"
            or tags.get("waterway")=="log_flume")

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
    target=ground.astype(np.int32)+RIDE_OFFSET
    collision=np.zeros_like(ride)
    if boundary is not None:collision|=boundary>=target
    # Do not replace a deck or obstruct its two blocks of walking headroom.
    if bridge is not None:collision|=(bridge!=EMPTY)&(bridge+2>=target)
    range_conflict=(target<-64)|(target>319)
    visible=ride&~collision&~range_conflict
    ry=np.full(ground.shape,EMPTY,np.int16);ry[visible]=target[visible]
    return {"guide_block":guide,"guide_building_block":b,"guide_ride_mask":ride,"guide_ride_y":ry}, {
        "legend":LEGEND,"building_footprint_columns":int(buildings.sum()),
        "roof_profiles_enabled":False,"ride_marker_offset_blocks":RIDE_OFFSET,
        "ride_route_columns":int(ride.sum()),"ride_features":rows,
        "visible_ride_columns":int(visible.sum()),
        "ride_columns_hidden_by_protection":int((ride&collision).sum()),
        "ride_columns_outside_world_height":int((ride&range_conflict&~collision).sum()),
        "building_columns_hidden_by_protection":int((buildings&protected).sum()),
        "ride_building_overlap_columns":int((ride&buildings).sum()),
        "visible_guide_columns":int((guide!=0).sum()+visible.sum()),
        "visible_by_block":{"blue_wool":int((guide!=0).sum()),"yellow_wool":int(visible.sum())},
        "limitations":["Blue markings are full mapped building footprints; no building shells or roof profiles.","Yellow lines are horizontal ride layout projections at an artificial terrain-relative offset, not surveyed track elevations.","Paving and water do not hide raised ride markings. Structural conflicts and out-of-range heights are withheld and recorded; no unmapped segments inferred."]}

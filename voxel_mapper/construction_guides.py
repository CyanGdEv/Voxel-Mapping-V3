"""Ground-level construction guides, not reconstructed buildings or rides."""
from collections import Counter
import numpy as np
from scipy.ndimage import binary_erosion
from shapely.geometry import shape
EMPTY=-32768
LEGEND={"blue_wool":"Building footprint outline or unknown roof height",
        "cyan_wool":"Roof height above local ground: under 5m",
        "light_blue_wool":"Roof height above local ground: 5 to under 10m",
        "purple_wool":"Roof height above local ground: 10 to under 20m",
        "magenta_wool":"Roof height above local ground: 20m or higher",
        "yellow_wool":"Mapped ride route (horizontal projection only)"}

def ride_kind(p):
    tags=p.get("source_tags",{})
    term=str(p.get("DescriptiveTerm") or "").lower()
    # No generic attraction, railway, or amusement-area outline as track.
    return ("roller coaster" in term or "rollercoaster" in term or term in ("water ride track","log flume track","amusement ride track")
            or tags.get("roller_coaster")=="track" or tags.get("rollercoaster")=="track"
            or tags.get("attraction") in ("roller_coaster","log_flume","river_rafting") and tags.get("area")!="yes"
            or tags.get("waterway")=="log_flume")

def build(buildings,roof,half,ground,features,cells,ids,protected):
    # Keep complete separate masks, including overlaps; only the world-facing
    # raster omits water, paving and bridge decks.
    roof_height=np.full(ground.shape,-32768,np.int16)
    known=buildings&(roof!=EMPTY)
    roof_height[known]=(2*(roof[known].astype(np.int32)-ground[known])-half[known].astype(np.int32)).astype(np.int16)
    # roof top is roof+1 or roof+.5, ground top is ground+1.
    outline=buildings&~binary_erosion(buildings,structure=np.array([[0,1,0],[1,1,1],[0,1,0]],bool),border_value=0)
    b=np.zeros(ground.shape,np.uint16);b[buildings]=ids["blue_wool"]
    for low,high,name in ((0,10,"cyan_wool"),(10,20,"light_blue_wool"),(20,40,"purple_wool"),(40,200,"magenta_wool")):
        b[known&(roof_height>=low)&(roof_height<high)]=ids[name]
    b[outline]=ids["blue_wool"]
    ride=np.zeros(ground.shape,bool);rows=[]
    for f in features:
        p=f["properties"]
        if not ride_kind(p):continue
        g=shape(f["geometry"])
        if not g.is_valid or g.is_empty or g.geom_type not in ("LineString","MultiLineString"):continue
        z,x=cells(g,True);ride[z,x]=True
        rows.append({"id":str(p.get("TOID","")),"source":p.get("source","OS MasterMap"),"mapped_columns":int(len(x))})
    guide=b.copy();guide[ride]=ids["yellow_wool"];guide[protected]=0
    return {"guide_block":guide,"guide_building_block":b,"guide_roof_height_half_m":roof_height,"guide_ride_mask":ride}, {
        "legend":LEGEND,"building_footprint_columns":int(buildings.sum()),"roof_height_columns":int(known.sum()),
        "ride_route_columns":int(ride.sum()),"ride_features":rows,"ride_columns_hidden_by_protection":int((ride&protected).sum()),
        "building_columns_hidden_by_protection":int((buildings&protected).sum()),"ride_building_overlap_columns":int((ride&buildings).sum()),
        "visible_guide_columns":int((guide!=0).sum()),"visible_by_block":{n:int((guide==ids[n]).sum()) for n in LEGEND},
        "roof_height_units":"0.5m above local ground top; -32768 unknown",
        "limitations":["Roof bands derive from DSM and existing same-building height proxies, not a verified roof plan.","Ride markings are mapped 2D routes only; no track elevation, banking, supports or missing segments inferred.","Protected paths, water and bridge decks take priority in the world. Separate masks retain overlaps."]}

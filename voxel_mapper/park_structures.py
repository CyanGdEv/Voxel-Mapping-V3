"""Typed structural layers: source raster, height estimate, and conflict ledger."""
from collections import Counter
import numpy as np
from scipy.ndimage import maximum_filter,minimum_filter
from shapely.geometry import shape

EMPTY=-32768
N4=((1,0),(-1,0),(0,1),(0,-1))
def is_water(p):
    term=str(p.get("DescriptiveTerm") or "").lower()
    group=str(p.get("DescriptiveGroup") or "").lower()
    return "bridge" not in term and ("inland water" in group or term in ("static water","watercourse","lake","pond","reservoir","pool","waterfall","water channel"))
def kind(p,layer):
    term=str(p.get("DescriptiveTerm") or "").lower()
    group=str(p.get("DescriptiveGroup") or "").lower()
    text=term+" "+group
    if "bridge" in term:return "bridge"
    if is_water(p) or any(k in text for k in ("building","closing","division")):return None
    if any(k in text for k in ("fence","railing")):return "fence"
    if any(k in text for k in ("rock","boulder","cliff","scree")):return "rock"
    if "wall" in text:return "wall"
    if layer=="line" and str(p.get("PhysicalPresence")).lower()=="obstructing":return "unknown"
    return None

def components(points):
    todo=set(points);n=0
    while todo:
        n+=1;q=[todo.pop()]
        for x,z in q:
            for dx,dz in N4:
                v=(x+dx,z+dz)
                if v in todo:todo.remove(v);q.append(v)
    return n

def build(areas,lines,cells,ground,terrain,surface,offset,paths,buildings,water,wall,*,approach_paths=None,points=(),transform=None):
    from tools.thorpe_bridge_profile_trial import longitudinal_profile
    from voxel_mapper.tiger_channel import connect_approach
    from voxel_mapper.boundary_repair import repair
    from voxel_mapper.wall_cross_sections import sections
    from scipy.ndimage import binary_dilation
    h,w=ground.shape
    approach_paths=paths if approach_paths is None else approach_paths
    layers={k:np.full((h,w),EMPTY,np.int16) for k in ("fence_top","rock_top","retaining_top","unknown_boundary_top","bridge_y")}
    layers["bridge_half"]=np.zeros((h,w),bool)
    masonry=("rock_top","retaining_top","unknown_boundary_top")
    # Track sub-metre evidence separately from integer occupancy bounds.
    height_evidence={k:np.full((h,w),np.nan,np.float32) for k in masonry}
    bridge_mask=np.zeros((h,w),bool);rows=[]
    retaining_base=np.full((h,w),EMPTY,np.int16)
    cross_mask=np.zeros((h,w),bool)
    unknown_candidates=np.zeros((h,w),bool)
    features=[("area",f) for f in areas]+[("line",f) for f in lines]
    for layer,f in features:
        if layer=="area" and kind(f["properties"],layer)=="bridge":
            g=shape(f["geometry"])
            if g.is_valid and not g.is_empty:
                z,x=cells(g,True);bridge_mask[z,x]=True
    protected=buildings|water|(wall!=EMPTY)
    openings=np.zeros((h,w),bool)
    for f in list(points)+lines+areas:
        p=f["properties"];term=str(p.get("DescriptiveTerm") or "").lower();tags=p.get("source_tags",{})
        if not (any(k in term for k in ("gate","entrance","opening","stile")) or tags.get("barrier") in ("gate","lift_gate","stile","entrance")):continue
        if not f.get("geometry"):continue
        g=shape(f["geometry"])
        if not g.is_empty and g.is_valid:
            z,x=cells(g,True);openings[z,x]=True
    # One metre around explicitly mapped openings is reserved for access.
    openings=binary_dilation(openings,iterations=1)
    repair_protected=protected|paths|bridge_mask|openings
    relief=maximum_filter(ground,size=3,mode="nearest")-minimum_filter(ground,size=3,mode="nearest")
    for layer,f in features:
        p=f["properties"];k=kind(p,layer)
        if k is None or k=="bridge":continue
        row={"id":str(p.get("TOID","")),"kind":k,"layer":layer};rows.append(row)
        g=shape(f["geometry"])
        if not g.is_valid or g.is_empty:row["status"]="invalid_geometry";continue
        # Walls and rockwork are solid mapped footprints. Broad fence rings
        # remain perimeters, not solid filled enclosures. Narrow fence area
        # footprints are filled, retaining any source polygon holes.
        geom=g
        if layer=="area" and k in ("fence","unknown") and g.geom_type in ("Polygon","MultiPolygon") and g.area/max(g.length,1e-6)>1.5:
            geom=g.boundary
        row["geometry_mode"]="full_footprint" if layer=="area" and geom is g else "boundary_line"
        z,x=cells(geom,True)
        row["source_cells"]=int(len(x))
        if not len(x):row["status"]="no_grid_cells";continue
        # All touched polygon/line cells retained unless they conflict with
        # actual mapped paving, buildings, water, or bridge footprints.
        allowed=~(protected[z,x]|paths[z,x]|bridge_mask[z,x]|openings[z,x])
        row["conflict_cells"]=int((~allowed).sum())
        z,x=z[allowed],x[allowed]
        if not len(x):row["status"]="withheld_overlap";continue
        hag=surface[z,x]-terrain[z,x]
        high={"fence":2.5,"rock":8.,"wall":6.,"unknown":3.}[k]
        good=np.isfinite(hag)&(hag>=(.5 if k=="fence" else .25))&(hag<=high)
        med=float(np.median(hag[good])) if good.any() else 1.
        supported=good&(abs(hag-med)<=1.25)
        levels=np.where(supported,hag,med)
        if k=="rock":levels=np.maximum(levels,np.minimum(relief[z,x],high))
        top=ground[z,x]+np.maximum(1,np.rint(levels).astype(np.int16))
        name={"fence":"fence_top","rock":"rock_top","wall":"retaining_top","unknown":"unknown_boundary_top"}[k]
        if k in ("wall","unknown"):
            valid,lo,hi,crest=sections(geom,z,x,terrain,surface,transform,buildings|water|bridge_mask|openings)
            row["cross_section_supported_cells"]=int(valid.sum())
            if valid.any():
                row["terrain_step_range_m"]=[float(np.min((hi-lo)[valid])),float(np.max((hi-lo)[valid]))]
                if k=="wall":
                    vz,vx=z[valid],x[valid]
                    # Wall occupies the mapped column only. Reface its existing
                    # terrain where exposed; never excavate or move a path.
                    base=np.clip(np.rint(lo[valid])-offset,-64,319).astype(np.int16)
                    target=np.clip(np.rint(crest[valid])-offset-1,-64,319).astype(np.int16)
                    top[valid]=np.maximum(ground[vz,vx],target)
                    retaining_base[vz,vx]=np.minimum(ground[vz,vx]+1,base)
                    cross_mask[vz,vx]=True
                else:
                    unknown_candidates[z[valid],x[valid]]=True
        layers[name][z,x]=np.maximum(layers[name][z,x],top)
        if name in masonry:
            # Conservative maximum for overlapping features; proxy values
            # never masquerade as measured sub-metre evidence.
            observed=np.where(supported,levels,np.maximum(1.,levels))
            if k=="wall":observed=np.where(cross_mask[z,x],np.maximum(1.,observed),observed)
            height_evidence[name][z,x]=np.fmax(height_evidence[name][z,x],observed)
        row.update(status="placed_inferred_height",placed_cells=int(len(x)),height_supported_cells=int(supported.sum()),height_proxy_cells=int((~supported).sum()),height_range_m=[int((top-ground[z,x]).min()),int((top-ground[z,x]).max())],raster_components=components(zip(map(int,x),map(int,z))))
    repair_report={}
    names=("rock_top","retaining_top","fence_top","unknown_boundary_top")
    for name in names:
        # Never bridge into another structural type, except that originally
        # overlapping features remain eligible for the existing stack rule.
        other=np.zeros((h,w),bool)
        for key in names:
            if key!=name:other|=layers[key]!=EMPTY
        layers[name],repair_report[name]=repair(layers[name],ground,repair_protected|other)
    for higher,lower in (("rock_top","retaining_top"),("rock_top","unknown_boundary_top"),("retaining_top","unknown_boundary_top"),("fence_top","unknown_boundary_top")):
        layers[lower][layers[higher]!=EMPTY]=EMPTY
    # Close vertical seams along repaired masonry, preserving access.
    for name in ("rock_top","retaining_top","unknown_boundary_top"):
        a=layers[name];before=a.copy()
        for dz,dx in N4:
            src=np.roll(before,(dz,dx),(0,1));ng=np.roll(ground,(dz,dx),(0,1))
            use=(before!=EMPTY)&(src!=EMPTY)
            if dz==1:use[0,:]=False
            if dz==-1:use[-1,:]=False
            if dx==1:use[:,0]=False
            if dx==-1:use[:,-1]=False
            a[use]=np.maximum(a[use],np.minimum(ng[use]+1,ground[use]+8))
    before=layers["fence_top"].copy()
    for dz,dx in N4:
        other=np.roll(before,(dz,dx),(0,1));ng=np.roll(ground,(dz,dx),(0,1))
        use=(before!=EMPTY)&(other!=EMPTY)&(abs(ng.astype(np.int32)-ground)<=3)
        if dz==1:use[0,:]=False
        if dz==-1:use[-1,:]=False
        if dx==1:use[:,0]=False
        if dx==-1:use[:,-1]=False
        layers["fence_top"][use]=np.maximum(layers["fence_top"][use],ng[use]+1)
    foundation=np.maximum(layers["rock_top"],layers["retaining_top"])
    over=(layers["fence_top"]!=EMPTY)&(foundation!=EMPTY)
    layers["fence_top"][over]=foundation[over]+np.maximum(1,layers["fence_top"][over]-ground[over])
    cross_mask &= layers["retaining_top"]!=EMPTY
    retaining_base[~cross_mask]=EMPTY
    slab_counts={}
    for name in masonry:
        top=layers[name];height=height_evidence[name]
        # Slab only when supported by sub-metre data and when vertical seam
        # repair has not required a taller column. A fence needs a full base.
        use=(top!=EMPTY)&(top==ground+1)&np.isfinite(height)&(height>=.25)&(height<1.)&(layers["fence_top"]==EMPTY)
        layers[name+"_half"]=use
        slab_counts[name]=int(use.sum())
    # Extra arrays are not occupancy layers; keep audit counts separate.
    approach_blocked=buildings|(wall!=EMPTY)|bridge_mask
    for key in ("rock_top","retaining_top","unknown_boundary_top","fence_top"):approach_blocked|=layers[key]!=EMPTY
    for layer,f in features:
        p=f["properties"]
        if kind(p,layer)!="bridge":continue
        row={"id":str(p.get("TOID","")),"kind":"bridge","layer":layer};rows.append(row)
        if layer!="area":row["status"]="withheld_line_only_no_deck_width";continue
        g=shape(f["geometry"])
        if not g.is_valid or g.is_empty:row["status"]="invalid_geometry";continue
        z,x=cells(g,True);cz,cx=cells(g,False);row["source_cells"]=int(len(x))
        if len(cx)<3 or len(x)<3:row["status"]="withheld_insufficient_profile";continue
        xy=np.c_[cx+.5,cz+.5];centre=xy.mean(0);_,_,v=np.linalg.svd(xy-centre,full_matrices=False)
        along=(xy-centre)@v[0];central=abs((xy-centre)@v[1])<=2.5
        if central.sum()<3:central=np.ones(len(cx),bool)
        d=(np.c_[x+.5,z+.5]-centre)@v[0];method="longitudinal_DSM_profile"
        try:
            chain,profile,raw=longitudinal_profile(along[central],surface[cz,cx][central])
            levels=np.interp(d,chain,profile)-offset
        except ValueError:
            # Reuse the documented Tiger Rock stable upper-surface candidate
            # only for that specific mapped footbridge, not other features.
            values=surface[cz,cx];values=values[np.isfinite(values)]
            if p.get("TOID")!="osgb5000005334195941" or len(values)<12:row["status"]="withheld_unstable_DSM_profile";continue
            keys,counts=np.unique(np.rint(values*4),return_counts=True);mode=keys[counts.argmax()]/4
            stable=values[abs(values-mode)<=.2]
            if len(stable)<12 or np.percentile(stable,90)-np.percentile(stable,10)>.25:row["status"]="withheld_unstable_DSM_profile";continue
            levels=np.full(len(x),float(np.median(stable))-offset);method="Tiger_Rock_stable_upper_surface_candidate"
        tops=np.rint(levels*2)/2;ys=np.ceil(tops).astype(np.int32)-1;half=(tops%1)!=0
        bad=~np.isfinite(levels)|(ys<ground[z,x])|(half&(ys==ground[z,x]))|(water[z,x]&(ys==ground[z,x]))|buildings[z,x]|(wall[z,x]!=EMPTY)|(ys>316)
        if bad.any():row.update(status="withheld_terrain_or_structure_conflict",conflict_cells=int(bad.sum()));continue
        if float(np.median(tops-(ground[z,x]+1)))<.25:row["status"]="withheld_no_elevated_deck_evidence";continue
        pts={(int(a),int(b)):float(y) for a,b,y in zip(x,z,tops)}
        if components(pts)!=1:row["status"]="withheld_disconnected_footprint";continue
        step=max([abs(y-pts[q]) for (a,b),y in pts.items() for q in ((a+1,b),(a,b+1)) if q in pts] or [0.])
        if step>.5:row["status"]="withheld_excessive_deck_step";continue
        anchors=[set(),set()]
        for (a,b),y in pts.items():
            t=float((np.array([a+.5,b+.5])-centre)@v[0])
            for dx,dz in N4:
                xx,zz=a+dx,b+dz
                if 0<=xx<w and 0<=zz<h and (xx,zz) not in pts and paths[zz,xx] and abs(y-(ground[zz,xx]+1))<=.5:
                    if t<=float(d.min())+2:anchors[0].add((xx,zz))
                    if t>=float(d.max())-2:anchors[1].add((xx,zz))
        existing=layers["bridge_y"][z,x]!=EMPTY
        if np.any(existing&((layers["bridge_y"][z,x]!=ys)|(layers["bridge_half"][z,x]!=half))):row["status"]="withheld_overlapping_deck_conflict";continue
        layers["bridge_y"][z,x]=ys;layers["bridge_half"][z,x]=half
        approach_counts=[0,0];connected=[bool(v) for v in anchors]
        # Repair missing banks using existing mapped pedestrian surfaces and
        # DSM-supported heights. No extension if the search cannot reach a bank.
        for i,side in enumerate((-1,1)):
            if connected[i]:continue
            extension,ok=connect_approach(pts,side,centre,v[0],approach_paths,ground,surface-offset,water,approach_blocked,layers["bridge_y"])
            if not ok:continue
            connected[i]=True;approach_counts[i]=len(extension)
            for (ax,az),top in extension.items():
                layers["bridge_y"][az,ax]=int(np.ceil(top))-1
                layers["bridge_half"][az,ax]=bool(top%1)
        row.update(status="placed_DSM_deck_candidate",placed_cells=int(len(x)),height_method=method,deck_top_range=[float(tops.min()),float(tops.max())],max_adjacent_step_m=float(step),approach_anchor_counts=[len(v) for v in anchors],approach_extension_cells=approach_counts,both_approaches_connected=bool(all(connected)))
    layer_counts={k:int((a!=EMPTY).sum()) for k,a in layers.items() if not k.endswith("_half")}
    layers["retaining_base"]=retaining_base
    layers["retaining_cross_supported"]=cross_mask
    layers["unknown_terrain_step_candidate"]=unknown_candidates
    return layers,{"wall_cross_sections":{"explicit_wall_supported_columns":int(cross_mask.sum()),"unknown_step_candidate_columns":int(unknown_candidates.sum()),"actual_retaining_classification_verified":False,"method":"paired stable perpendicular DTM banks; no independent ground truth"},"features":rows,"boundary_repair":repair_report,"submetre_boundary_slabs":slab_counts,"protected_opening_columns":int(openings.sum()),"counts_by_kind":dict(Counter(r["kind"] for r in rows)),"statuses":dict(Counter(r["status"] for r in rows)),"layer_columns":layer_counts,"bridge_footprint_columns":int(bridge_mask.sum()),"bridges_with_both_approaches":sum(r.get("both_approaches_connected",False) for r in rows),"limitations":["Unclassified obstructing lines are not assumed to be fences.","Heights are bounded DSM/DTM or explicit proxy estimates; short aligned gaps and diagonal joins are inferred and audited; mapped entrances, paths, water and bridges stay protected. Supported masonry heights from 0.25 to under 1m use bottom slabs unless continuity or a fence foundation needs full blocks. Unmeasured repair cells retain full blocks.","Bridge decks are placed only from supported DSM upper-surface evidence; exact engineered shape and material remain unverified."]}

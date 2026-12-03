"""Diagnostic vertical vegetation reconstruction from dated provider returns.

No field labels or true optical visibility are asserted. Never infer empty
space from absent returns. Raw candidate overlays are not production edits.
"""
import numpy as np
from scipy.ndimage import binary_dilation,label
from voxel_mapper.metric_forest import canopy_targets,fit_tree
from voxel_mapper.raw_preview import height_indices

def strata(xyz,cls,hag,bounds,*,offset=0):
    x0,y0,x1,y1=bounds;h,w=y1-y0,x1-x0
    if h*w>100000 or min(h,w)<1:raise ValueError("Bounded native crop required")
    xyz=np.asarray(xyz,float);cls=np.asarray(cls);hag=np.asarray(hag,float)
    if xyz.shape!=(len(cls),3) or len(hag)!=len(cls):raise ValueError("Paired original returns required")
    good=np.isfinite(xyz).all(axis=1)&np.isfinite(hag)
    xyz,cls,hag=xyz[good],cls[good],hag[good]
    q=np.floor(np.column_stack([xyz[:,0]-x0,xyz[:,2]-offset,y1-xyz[:,1]])).astype(np.int32)
    inside=(q[:,0]>=0)&(q[:,0]<w)&(q[:,2]>=0)&(q[:,2]<h)
    xyz,cls,hag,q=xyz[inside],cls[inside],hag[inside],q[inside]
    veg=np.isin(cls,[3,4,5])&(hag>=1)&(hag<=65)
    # Exact duplicate XYZ do not strengthen evidence.
    _,unique=np.unique(xyz[veg],axis=0,return_index=True)
    cells,counts=np.unique(q[veg][unique],axis=0,return_counts=True)
    candidates=cells[counts>=2]
    # Preserve known conflicting non-vegetation returns in the same voxel.
    # Class 1 is unknown, not a non-vegetation label; nearby classified
    # buildings are conservatively withheld as contextual conflicts.
    nonveg=set(map(tuple,q[np.isin(cls,[2,6,9,17])]))
    conflict=np.array([tuple(p) in nonveg for p in candidates],bool)
    buildings=np.zeros((h,w),bool)
    b=q[np.isin(cls,[6,17])];buildings[b[:,2],b[:,0]]=True
    nearby=binary_dilation(buildings,iterations=1)
    near=nearby[candidates[:,2],candidates[:,0]] if len(candidates) else np.zeros(0,bool)
    review=candidates[~conflict&~near]
    ground=np.zeros((h,w),bool);g=q[cls==2];ground[g[:,2],g[:,0]]=True
    return {"candidates":candidates,"review":review,"conflicting":candidates[conflict|near],"building_context":nearby,"ground_returns":ground,
            "report":{"vegetation_returns":int(veg.sum()),"supported_candidate_voxels":len(candidates),
            "same_voxel_class_conflict":int(conflict.sum()),"near_classified_structure":int(near.sum()),
            "context_filtered_review_voxels":len(review),"single_return_voxels":int((counts<2).sum())}}

def render_comparison(terrain,cells,blocked,*,offset=0,seed=7310):
    """Compare inferred top-only foliage against all supported vertical returns."""
    h,w=terrain.shape;ground=height_indices(terrain,offset)
    surface=np.full((h,w),np.nan)
    top=np.full((h,w),-32768,np.int32);bottom=np.full((h,w),32767,np.int32)
    if len(cells):
        x,y,z=cells.T;np.maximum.at(top,(z,x),y);np.minimum.at(bottom,(z,x),y)
    observed=(top!=-32768)&np.isfinite(terrain)&~blocked
    surface[observed]=top[observed]+1+offset
    # Low bushes are recorded in the evidence comparison even when the tree
    # model cannot yet construct them. No artificial surface extension.
    targets,zones=canopy_targets(terrain,surface,observed,minimum_height=3.)
    from scipy.ndimage import find_objects
    boxes=find_objects(zones);generated={};rows=[]
    for t in targets:
        box=boxes[t["zone_id"]-1];oz,ox=box[0].start,box[1].start
        local={**t,"x":t["x"]-ox,"z":t["z"]-oz}
        tree,r=fit_tree(local,zones[box]==t["zone_id"],ground[box],surface[box]-offset,seed=seed+t["zone_id"],blocked=blocked[box])
        generated.update({(x+ox,y,z+oz):name for (x,y,z),name in tree.items()});rows.append(r)
    # Explicit diagnostic overlay only: supported classified return cells are
    # retained without inventing connecting voxels or asserting semantic truth.
    candidates={tuple(p) for p in cells if not blocked[p[2],p[0]] and ground[p[2],p[0]]<p[1]}
    base=set(generated);guided=base|candidates
    return base,guided,candidates,ground,{"detected_tree_targets":len(targets),"generated_tree_targets":sum(r["status"]=="procedural_tree_in_observed_envelope" for r in rows),
        "top_only_voxels":len(base),"diagnostic_guided_voxels":len(guided),"raw_candidates_retained_by_top_only":len(base&candidates),
        "raw_candidates_missing_from_top_only":len(candidates-base),"direct_overlay_voxels":len(candidates-base),
        "candidate_columns":int(observed.sum()),"low_vegetation_columns_not_in_tree_zones":int((observed&(zones==0)).sum()),
        "production_blocks_changed":0}

def height_profile(cells,ground):
    q=np.asarray(list(cells),np.int32).reshape(-1,3)
    hag=q[:,1]+.5-(ground[q[:,2],q[:,0]]+1) if len(q) else np.empty(0)
    bands=[(0,1),(1,3),(3,6),(6,12),(12,20),(20,66)]
    return {f"{a}_to_{b}m":int(np.sum((hag>=a)&(hag<b))) for a,b in bands}

def ray_cells(start,end):
    """Exact 3D grid traversal; simultaneous axis crossings advance together."""
    start=np.array(start,float);end=np.array(end,float);direction=end-start
    cur=np.floor(start).astype(int);last=np.floor(end).astype(int)
    step=np.sign(direction).astype(int)
    delta=np.full(3,np.inf);cross=np.full(3,np.inf)
    active=direction!=0
    delta[active]=1/np.abs(direction[active])
    boundary=cur+(step>0)
    cross[active]=(boundary[active]-start[active])/direction[active]
    cells=[tuple(cur)]
    for _ in range(1024):
        if np.array_equal(cur,last):return cells
        nxt=float(cross.min())
        if nxt>1+1e-10:break
        axes=np.isclose(cross,nxt,rtol=0,atol=1e-10);cur[axes]+=step[axes];cross[axes]+=delta[axes]
        cells.append(tuple(cur))
    raise ValueError("Ray outside bounded traversal budget")

def sightline_proxy(ground,ground_returns,candidates,base,guided,*,max_observers=48):
    """Fixed synthetic eye-height rays; report evidence hits, not visibility truth."""
    if not candidates:return {"rays":0,"candidate_hit_rays":0,"top_only_missed_candidate_hit_rays":0,"guided_missed_candidate_hit_rays":0,"real_visibility_validated":False}
    h,w=ground.shape;cols={ (x,z) for x,y,z in candidates}
    # Class-2 ground observations, not mapped guest paths. Keep observers off
    # columns containing candidate vegetation; no claim of accessible position.
    anchors=[(int(x),int(z)) for z,x in zip(*np.where(ground_returns)) if (int(x),int(z)) not in cols and ground[z,x]!=-32768]
    anchors=anchors[::max(1,len(anchors)//max_observers)][:max_observers]
    rays=hits=miss=guidedmiss=extra=0
    for x,z in anchors:
        start=(x+.5,float(ground[z,x])+2.65,z+.5)
        for angle in np.linspace(0,2*np.pi,16,endpoint=False):
            for rise in (0.,5.,12.):
                end=(start[0]+25*np.cos(angle),start[1]+rise,start[2]+25*np.sin(angle))
                if not(0<=end[0]<w and 0<=end[2]<h):continue
                path=ray_cells(start,end)
                # Reject any ray entering ground; no visibility through terrain.
                if any(y<=ground[pz,px] for px,y,pz in path):continue
                a=any(p in candidates for p in path);b=any(p in base for p in path);c=any(p in guided for p in path)
                rays+=1;hits+=a;miss+=a and not b;guidedmiss+=a and not c;extra+=b and not a
    return {"rays":rays,"candidate_hit_rays":hits,"top_only_missed_candidate_hit_rays":miss,
            "guided_missed_candidate_hit_rays":guidedmiss,"top_only_hits_without_candidate_return":extra,
            "observer_height_above_ground_m":1.65,"ray_length_horizontal_m":25,
            "real_visibility_validated":False,"interpretation":"absence of candidate returns is unknown, never evidence of a clear view; guided hit agreement is by construction"}

def run(terrain,xyz,classes,hag,bounds):
    evidence=strata(xyz,classes,hag,bounds)
    base,guided,candidates,ground,report=render_comparison(terrain,evidence["review"],evidence["building_context"])
    report.update(evidence["report"])
    report["height_profiles"]={"raw_review":height_profile(candidates,ground),"top_only":height_profile(base,ground),"diagnostic_overlay":height_profile(guided,ground)}
    report["sightline_proxy"]=sightline_proxy(ground,evidence["ground_returns"],candidates,base,guided)
    report["limitations"]=["Provider vegetation classes may be misclassified rides, even after structure context filtering.",
        "Only bounded dated public survey crops; no OS ground-use context or verified guest camera positions.",
        "Diagnostic overlay retains candidate returns without establishing semantic identity or physical leaf volume.",
        "Missing return is not free space. Ray intersections are evidence comparison, not validated optical visibility."]
    arrays={"raw_review_xyz":np.array(sorted(candidates),np.int32).reshape(-1,3),
            "top_only_xyz":np.array(sorted(base),np.int32).reshape(-1,3),
            "diagnostic_overlay_xyz":np.array(sorted(guided),np.int32).reshape(-1,3),
            "conflicting_xyz":evidence["conflicting"]}
    return arrays,report

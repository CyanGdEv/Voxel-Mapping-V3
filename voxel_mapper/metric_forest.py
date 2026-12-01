"""Canopy-first, measured-envelope tree generation (1 metre voxels).

DSM provides upper returns, not observed branch geometry or individual stems.
The renderer makes explicit procedural foliage/wood inside that envelope.
"""
import hashlib,heapq,math
from collections import deque
import numpy as np
from scipy.ndimage import maximum_filter,label,find_objects,gaussian_filter,distance_transform_edt

NEIGHBOURS=((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1))
SIX=((1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1))

def canopy_targets(ground,surface,mask,*,minimum_height=3.,spacing_m=7):
    chm=surface-ground
    valid=mask&np.isfinite(chm)&(chm>=minimum_height)
    # Normalized smoothing avoids pulling edge peaks toward surrounding ground.
    weights=gaussian_filter(valid.astype(float),.65)
    smooth=gaussian_filter(np.where(valid,chm,0.),.65)/np.maximum(weights,1e-8)
    peaks=valid&(smooth==maximum_filter(np.where(valid,smooth,-np.inf),size=spacing_m))
    groups,n=label(peaks,np.ones((3,3)));seeds=[]
    for i,box in enumerate(find_objects(groups),1):
        z,x=np.where(groups[box]==i);z+=box[0].start;x+=box[1].start
        order=np.lexsort((x,z,(x-x.mean())**2+(z-z.mean())**2,-chm[z,x]))
        seeds.append((int(z[order[0]]),int(x[order[0]])))
    # Every connected observed patch gets a seed, including short/narrow trees.
    components,n=label(valid,np.ones((3,3)));covered={components[z,x] for z,x in seeds}
    for i,box in enumerate(find_objects(components),1):
        if i in covered:continue
        z,x=np.where(components[box]==i);z+=box[0].start;x+=box[1].start
        j=np.argmax(chm[z,x]);seeds.append((int(z[j]),int(x[j])))
    seeds.sort()
    zones=np.zeros(valid.shape,np.int32);dist=np.full(valid.shape,np.inf,np.float32);queue=[]
    for i,(z,x) in enumerate(seeds,1):
        zones[z,x]=i;dist[z,x]=0;heapq.heappush(queue,(0.,i,z,x))
    h,w=valid.shape
    # Multi-source shortest paths: accumulated distance matters, unlike the
    # old highest-first flood. Crossing a canopy saddle has a modest penalty.
    while queue:
        cost,i,z,x=heapq.heappop(queue)
        if i!=zones[z,x] or cost>float(dist[z,x])+1e-4:continue
        for dz,dx in NEIGHBOURS:
            nz,nx=z+dz,x+dx
            if not(0<=nz<h and 0<=nx<w and valid[nz,nx]):continue
            step=(1.41421356 if dx and dz else 1.)*(1.+.18*max(0.,float(smooth[z,x]-smooth[nz,nx])))
            nxt=cost+step
            if nxt+1e-4<float(dist[nz,nx]):
                dist[nz,nx]=nxt;zones[nz,nx]=i;heapq.heappush(queue,(float(dist[nz,nx]),i,nz,nx))
    targets=[]
    for i,box in enumerate(find_objects(zones),1):
        zz,xx=np.where(zones[box]==i);zz+=box[0].start;xx+=box[1].start
        if not len(xx):continue
        # Peak is measured upper return; stem placement is separately inferred.
        peak_order=np.lexsort((xx,zz,(xx-xx.mean())**2+(zz-zz.mean())**2,-chm[zz,xx]))
        j=peak_order[0];x,z=int(xx[j]),int(zz[j])
        targets.append({"zone_id":i,"x":x,"z":z,"height_m":float(chm[z,x]),
                        "width_m":int(max(np.ptp(xx)+1,np.ptp(zz)+1)),"canopy_cells":len(xx),
                        "position_basis":"inferred crown; stem selected separately","species_basis":"unverified visual archetype"})
    return targets,zones

def connected_to_root(blocks,root):
    if root not in blocks:return {}
    seen={root};queue=deque([root])
    while queue:
        x,y,z=queue.popleft()
        for dx,dy,dz in SIX:
            q=(x+dx,y+dy,z+dz)
            if q in blocks and q not in seen:seen.add(q);queue.append(q)
    return {p:blocks[p] for p in seen}

def _noise(x,y,z,seed):
    return ((x*73856093 ^ y*19349663 ^ z*83492791 ^ seed)&0xffffffff)%1000/1000.

def _route(start,end,allowed):
    """Face-connected, monotonic voxel limb; never route through blocked cells."""
    p=start;out=[p]
    while p!=end:
        choices=[]
        for axis in range(3):
            if p[axis]==end[axis]:continue
            q=list(p);q[axis]+=1 if end[axis]>p[axis] else -1;q=tuple(q)
            if allowed(q):
                choices.append((abs(end[axis]-p[axis]),axis,q))
        if not choices:return []
        p=max(choices)[2];out.append(p)
    return out

def fit_tree(target,zone,ground_y,surface_local,*,species='oak',seed=7310,blocked=None,headroom=None,observed_bottom=None):
    zone=np.asarray(zone,bool);h,w=zone.shape
    blocked=np.zeros(zone.shape,bool) if blocked is None else np.asarray(blocked,bool)
    headroom=np.zeros(zone.shape,bool) if headroom is None else np.asarray(headroom,bool)
    valid=zone&~blocked&np.isfinite(surface_local)
    tops=np.full(zone.shape,-32768,np.int32)
    # A block at y has a top at y+1. Round observed upper returns to nearest
    # metre; never permit any foliage above the quantized surface.
    tops[valid]=np.rint(surface_local[valid]).astype(np.int32)-1
    valid &= (tops>=ground_y+2)
    stems=valid&~headroom
    zz,xx=np.where(stems)
    if not len(xx):return {},{"status":"withheld_no_safe_stem"}
    rng=np.random.default_rng(seed)
    x0,z0=target['x'],target['z'];width=max(1,int(target['width_m']))
    centre_z,centre_x=np.mean(np.where(valid),axis=1)
    dist_edge=distance_transform_edt(np.pad(valid,1))[1:-1,1:-1]
    # Prefer a high interior safe stem close to peak, not a trunk on paving.
    # Prefer the interior of the actual footprint over an eccentric DSM spike.
    score=.25*((xx-x0)**2+(zz-z0)**2)+.8*((xx-centre_x)**2+(zz-centre_z)**2)-1.5*dist_edge[zz,xx]**2
    j=int(np.argmin(score));x,z=int(xx[j]),int(zz[j]);base=int(ground_y[z,x])+1
    peak=float(np.max(surface_local[valid]));height=int(round(peak))-base
    if not 2<=height<=64:return {},{"status":"withheld_size_outside_algorithm_range","target_height_blocks":height}
    root=(x,base,z)
    from voxel_mapper.crown_quality import footprint_quality,lobe_depth
    quality=footprint_quality(valid,height)
    if not quality["plausible"]:
        return {},{"status":"withheld_implausible_narrow_crown","target_height_blocks":height,"footprint_quality":quality}
    aspect=quality["equivalent_diameter_m"]/max(height,1)
    # No species assertion: shape family follows observed crown proportions.
    narrow=aspect<.55 and height>=9
    archetype="narrow_tapered" if narrow else "rounded_broadleaf" if aspect<1.05 else "spreading_broadleaf"
    bark="spruce" if narrow else ("birch" if aspect<.78 and rng.random()<.25 else "oak")
    leaf=bark+"_leaves";alternate="birch_leaves" if bark=="oak" else leaf
    def allowed(p):
        px,py,pz=p
        return 0<=px<w and 0<=pz<h and valid[pz,px] and int(ground_y[pz,px])+1<=py<=int(tops[pz,px]) and (not headroom[pz,px] or py>=int(ground_y[pz,px])+3)
    # Column thickness follows interior distance and local height. Correlated
    # noise gives crown lobes and a scalloped underside, not a flat leaf roof.
    noise=gaussian_filter(rng.random(zone.shape),1.0)
    lobes=lobe_depth(valid,dist_edge,seed)
    max_edge=max(1.,float(dist_edge[valid].max()))
    foliage={};bottoms=np.full(zone.shape,32767,np.int32)
    for pz,px in zip(*np.where(valid)):
        pz,px=int(pz),int(px);top=int(tops[pz,px]);local=int(ground_y[pz,px])
        depth_fraction=(.43 if narrow else .36)+.17*float(dist_edge[pz,px]/max_edge)+.22*(float(noise[pz,px])-.5)
        depth_fraction+=.18*float(lobes[pz,px])
        depth=max(1,int(round(height*depth_fraction)))
        # Thin fringe, denser internal masses. Local high returns are retained.
        depth=min(depth,max(2,int(round(1.8+2.1*dist_edge[pz,px]+1.6*lobes[pz,px]))))
        bottom=max(local+2,base+max(1,int(height*(.16 if narrow else .28))),top-depth+1)
        if observed_bottom is not None and observed_bottom[pz,px]!=32767:
            # A corroborated low return can deepen an existing crown. Do not
            # claim every voxel between the low and high returns is measured.
            bottom=min(bottom,max(local+1,int(observed_bottom[pz,px])))
        if headroom[pz,px]:bottom=max(bottom,local+3)
        if bottom>top:continue
        bottoms[pz,px]=bottom
        for py in range(bottom,top+1):
            # Leave occasional internal cavities and irregular bottom edges;
            # keep upper returns and the core connected.
            v=_noise(px,py,pz,seed)
            if py!=top and ((py==bottom and v<.13) or (bottom<py<top and v<.045)):continue
            foliage[(px,py,pz)]=alternate if bark=="oak" and _noise(px//2,py//2,pz//2,seed+17)<.19 else leaf
    if not foliage:return {},{"status":"withheld_empty_crown"}
    # Give narrow, tall crowns a tapered leader with staggered foliage tiers,
    # not a long empty fence ending in a single leaf. Only use observed
    # columns and never descend below supported path clearance.
    if narrow:
        for pz,px in zip(*np.where(valid)):
            px,pz=int(px),int(pz);top=int(tops[pz,px])
            radial=math.hypot(px-x,pz-z)
            local=int(ground_y[pz,px])
            floor=max(local+2,base+int(height*.25),top-int(height*.62))
            if observed_bottom is not None and observed_bottom[pz,px]!=32767:
                floor=max(local+1,min(floor,int(observed_bottom[pz,px])))
            if headroom[pz,px]:floor=max(floor,local+3)
            # Rounded tiers with irregular phase, clipped to each measured top.
            for py in range(floor,top):
                t=(py-base)/max(height-1,1)
                radius=max(.7,quality["equivalent_diameter_m"]*.59*(1.-.63*t))
                tier=.72+.28*math.cos((py-base)*1.7+seed%7)
                if radial<=radius*tier+.45 and _noise(px,py,pz,seed)<.87:
                    foliage.setdefault((px,py,pz),leaf)
                    bottoms[pz,px]=min(bottoms[pz,px],py)
    wood={}
    stem_top=min(int(tops[z,x])-1,max(base,int(bottoms[z,x])+1 if bottoms[z,x]<32767 else base+height//2))
    for y in range(base,stem_top+1):
        p=(x,y,z)
        if allowed(p):wood[p]=bark+"_log" if y-base<max(1,int(min(height*.24,quality["equivalent_diameter_m"]*.65))) else ("spruce_fence" if narrow else "oak_fence")
        else:break
    if root not in wood:return {},{"status":"withheld_no_connected_root"}
    # Select spaced lower-crown targets across angular sectors. A limited
    # limb skeleton supports foliage, not a solid lattice or full log blob.
    candidates=[]
    for pz,px in zip(*np.where(bottoms<32767)):
        if (px,pz)==(x,z):continue
        radius=math.hypot(int(px)-x,int(pz)-z)
        if radius<1.5:continue
        angle=math.atan2(int(pz)-z,int(px)-x)
        candidates.append((angle,radius,int(px),int(bottoms[pz,px]),int(pz)))
    limbs=0;count=max(3,min(10,2+width//2))
    phase=float(rng.uniform(-math.pi,math.pi))
    for i in range(count):
        angle=phase+2*math.pi*i/count
        sector=[v for v in candidates if abs(math.atan2(math.sin(v[0]-angle),math.cos(v[0]-angle)))<=math.pi/count]
        if not sector:continue
        _,_,px,py,pz=max(sector,key=lambda v:v[1]*(.8+.2*_noise(v[2],v[3],v[4],seed)))
        sy=max(base,min(stem_top,py-2))
        route=_route((x,sy,z),(px,py,pz),allowed)
        if not route:continue
        # Do not leave long naked horizontal beams extending toward thin
        # clipped crowns. Route through existing crown where possible.
        exposed=sum(p not in foliage and p not in wood for p in route)
        if exposed>max(3,int(len(route)*.55)):continue
        # Cap branch wood so the broad crown remains foliage-dominant.
        if len(wood)+len(route)>max(height,int(len(foliage)*.23)):continue
        for p,q in zip(route,route[1:]):
            axis=next(j for j in range(3) if p[j]!=q[j])
            if q[1]==int(tops[q[2],q[0]]):continue
            wood.setdefault(q,bark+"_log_"+("x" if axis==0 else "z") if axis!=1 and len(route)>5 and q[1]<py-1 else ("spruce_fence" if narrow else "oak_fence"))
        limbs+=1
    result=dict(foliage);result.update(wood)
    result=connected_to_root(result,root)
    if not result:return {},{"status":"withheld_no_connected_root"}
    xyz=np.array(list(result));actual_height=int(xyz[:,1].max()-base+1)
    actual_width=int(max(np.ptp(xyz[:,0])+1,np.ptp(xyz[:,2])+1))
    crown={(p[0],p[2]) for p,b in result.items() if b.endswith("_leaves")}
    leaf_count=sum(b.endswith("_leaves") for b in result.values());wood_count=len(result)-leaf_count
    eligible_count=int(np.count_nonzero(bottoms<32767))
    coverage=len(crown)/max(1,eligible_count)
    from voxel_mapper.crown_quality import shape_quality
    appearance=shape_quality(result,root,actual_height)
    if not appearance["plausible"]:
        return {},{"status":"withheld_pole_or_sheet_shape","target_height_blocks":height,"shape_quality":appearance,"footprint_quality":quality}
    if not leaf_count or coverage<.50 or abs(base+actual_height-peak)>1.5:
        return {},{"status":"withheld_poor_crown_fit","crown_coverage":coverage,"observed_peak_top_difference_m":float(base+actual_height-peak)}
    return result,{"status":"procedural_tree_in_observed_envelope","origin_xyz":list(root),
        "target_height_blocks":height,"achieved_height_blocks":actual_height,"height_target_difference_m":actual_height-height,
        "observed_peak_top_difference_m":float(base+actual_height-peak),"target_crown_width_m":width,"achieved_width_m":actual_width,
        "blocks":len(result),"leaf_blocks":leaf_count,"wood_blocks":wood_count,"leaf_to_wood_ratio":leaf_count/max(1,wood_count),
        "crown_coverage":coverage,"observed_eligible_crown_columns":eligible_count,"generated_leaf_columns":len(crown),
        "branch_nodes":limbs,"species_archetype":archetype,"style":"canopy_first_v4","shape_quality":appearance,"footprint_quality":quality,"seed":seed,
        "stem_verified":False,"species_verified":False,"branches_measured":False}

def integrate(a,terrain,surface,*,vertical_offset,block_ids,max_trees=None,seed=7310,protected_mask=None,observed_bottom=None,renderer="canopy_first_v4"):
    # Reconstruct the eligible observed mask even when replacing a previous
    # packed forest: persist it explicitly instead of using the consumed shell.
    observed=a.get("forest_observed_mask",a["canopy_y"]!=-32768).copy()
    a["forest_observed_mask"]=observed
    targets,zones=canopy_targets(terrain,surface,observed)
    boxes=find_objects(zones);targets.sort(key=lambda t:(-t["canopy_cells"],t["z"],t["x"]))
    blocked=(a["roof_y"]!=-32768)|(a["wall_top"]!=-32768)|(a["boundary_top"]!=-32768)|(a["surface_classes"]==5)
    paths=np.isin(a["surface_classes"],[3,4])
    if protected_mask is not None:blocked|=protected_mask
    if renderer=="hybrid":
        from voxel_mapper.hybrid_measured import fit_measured
        fitter=fit_measured
    elif renderer=="canopy_first_v4":fitter=fit_tree
    else:raise ValueError("Unknown forest renderer")
    blocks={};rows=[];selected=np.zeros(observed.shape,bool)
    for t in targets[:max_trees]:
        box=boxes[t["zone_id"]-1];oz,ox=box[0].start,box[1].start
        zone=zones[box]==t["zone_id"];local={**t,"x":t["x"]-ox,"z":t["z"]-oz}
        identity=f"{seed}:{t['x']}:{t['z']}";tree_seed=int.from_bytes(hashlib.blake2s(identity.encode(),digest_size=4).digest(),"little")
        tree,report=fitter(local,zone,a["ground_y"][box],surface[box]-vertical_offset,seed=tree_seed,blocked=blocked[box],headroom=paths[box],observed_bottom=observed_bottom[box] if observed_bottom is not None else None)
        if "origin_xyz" in report:
            report["origin_xyz"][0]+=ox;report["origin_xyz"][2]+=oz
        rows.append({**t,**report})
        if tree:
            blocks.update({(x+ox,y,z+oz):b for (x,y,z),b in tree.items()})
            selected[box]|=zone
        if len(rows)%128==0:print("Canopy-first targets processed",len(rows),flush=True)
    # No legacy flat shell in an attempted zone, even when its stem/fit was
    # withheld. Record this explicitly; preserve unattempted zones in previews.
    attempted=np.isin(zones,[t["zone_id"] for t in targets[:max_trees]]) & observed
    a["canopy_y"][attempted]=-32768;a["trunk_top"][attempted]=-32768
    from voxel_mapper.canopy_recovery import recover
    recovery=recover(blocks,attempted,a["ground_y"],surface-vertical_offset,blocked,paths,seed=seed,max_distance=3 if renderer=="hybrid" else 6,max_depth=3 if renderer=="hybrid" else 4)
    h,w=observed.shape;cw=w//16
    xyz=np.array(list(blocks),np.int32).reshape(-1,3)
    ids=np.array([block_ids[blocks[tuple(p)]] for p in xyz],np.uint16)
    chunk=xyz[:,2]//16*cw+xyz[:,0]//16 if len(xyz) else np.array([],int)
    order=np.argsort(chunk,kind="stable");counts=np.bincount(chunk,minlength=(h//16)*cw)
    a["forest_xyz"]=xyz[order];a["forest_block"]=ids[order];a["forest_chunk_offsets"]=np.r_[0,np.cumsum(counts)].astype(np.int64)
    achieved=[r for r in rows if r["status"]=="procedural_tree_in_observed_envelope"]
    from voxel_mapper.canopy_evidence import coverage_audit
    top=np.full(observed.shape,-32768,np.int32)
    known=observed&np.isfinite(surface)
    top[known]=np.rint(surface[known]-vertical_offset).astype(np.int32)
    audit=coverage_audit(observed,a["ground_y"],top,a["forest_xyz"],a["forest_block"],[v for k,v in block_ids.items() if k.endswith("_leaves")],paths)
    return {"algorithm":"hybrid_measured_v1" if renderer=="hybrid" else "canopy_first_lobed_quality_v4","units":"1 Minecraft block = 1 metre",
            "canopy_coverage_audit":audit,"connected_crown_recovery":recovery,"tree_style":{"active_style":"hybrid_measured_v1" if renderer=="hybrid" else "canopy_first_v4"},"detected_canopy_targets":len(targets),"attempted_targets":len(rows),
            "generated_trees":len(achieved),"hybrid_trees":sum(r.get("style")=="hybrid_measured_v1" for r in achieved),"forest_blocks":len(xyz),
            "log_blocks":sum("_log" in b for b in blocks.values()),"fence_blocks":sum(b.endswith("_fence") for b in blocks.values()),"slab_blocks":sum(b.endswith("_slab") for b in blocks.values()),"tree_limit":max_trees,"targets":rows,
            "observed_canopy_columns":int(observed.sum()),"attempted_canopy_columns":int(attempted.sum()),
            "accepted_zone_columns":int(selected.sum()),"generated_leaf_columns":audit["rendered_observed_columns"],
            "withheld_attempted_zone_columns":int((attempted&~selected).sum()),
            "shape_rejections":sum(r["status"] in ("withheld_implausible_narrow_crown","withheld_pole_or_sheet_shape") for r in rows),
            "leaf_blocks":sum(b.endswith("_leaves") for b in blocks.values()),"wood_blocks":sum(not b.endswith("_leaves") for b in blocks.values()),
            "mean_crown_coverage":float(np.mean([r["crown_coverage"] for r in achieved])) if achieved else 0.,
            "maximum_observed_top_difference_m":max([abs(r["observed_peak_top_difference_m"]) for r in achieved] or [0.]),
            "limitations":["Crown segmentation and stems inferred from DSM/DTM and vegetation mask, not surveyed individual trees.","Foliage depth, wood and palette are procedural; no real species identification.","Missing columns may be recovered from connected rooted crowns within a bounded distance; unconnected or conflicting returns remain withheld.","Protected structures/water/bridges and two blocks of path headroom enforced."]}

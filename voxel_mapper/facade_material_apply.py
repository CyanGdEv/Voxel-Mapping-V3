"""Apply explicitly reviewed material proposals only to uniquely owned inferred walls."""
from collections import Counter
import math
import numpy as np
from voxel_mapper.facade_materials import PALETTE
from voxel_mapper.facade_openings import digest

def wall_ownership(features, transform, grid, accepted):
    """Rasterize original source footprints and boundaries exactly as the shell generator."""
    from affine import Affine
    from rasterio.features import rasterize
    from shapely.geometry import shape, mapping
    h,w=grid
    tf=Affine(*transform)
    if (tf.a,tf.b,tf.d,tf.e)!=(1,0,0,-1):raise ValueError("Expected metre grid")
    owners=np.zeros(grid,np.int32)
    count=np.zeros(grid,np.uint32)
    names={}
    def cells(g,touched):
        l,b,r,t=g.bounds
        x0=max(0,int(np.floor(l-tf.c))-1);z0=max(0,int(np.floor(tf.f-t))-1)
        x1=min(w,int(np.ceil(r-tf.c))+1);z1=min(h,int(np.ceil(tf.f-b))+1)
        if x1<=x0 or z1<=z0:return np.empty(0,np.int64)
        mask=rasterize([(mapping(g),1)],out_shape=(z1-z0,x1-x0),
            transform=tf*Affine.translation(x0,z0),all_touched=touched,dtype="uint8")
        z,x=np.where(mask);return (z+z0)*w+x+x0
    for f in features:
        p=f["properties"];g=shape(f["geometry"])
        if "Building" not in str(p.get("DescriptiveGroup")) or "bridge" in str(p.get("DescriptiveTerm")).lower() or g.is_empty or not g.is_valid:continue
        ident=str(p["TOID"])
        if ident in names.values():raise ValueError("Duplicate building feature")
        i=len(names)+1;names[i]=ident
        interior=cells(g,False);boundary=cells(g.boundary,True)
        if not len(interior):continue
        count.ravel()[np.union1d(interior,boundary)]+=1
        tags=p.get("source_tags") or {}
        if ident in accepted and tags.get("historic") in (None,"no") and tags.get("building") not in ("roof","carport","canopy","ruins") and tags.get("amenity")!="shelter":
            owners.ravel()[boundary]=i
    owners[count!=1]=0
    return owners,names

def plan_material_edits(arrays, rows, approved, owners, names, block_ids, block_at):
    """Fail closed on stale IDs, ambiguous ownership, explicit source tags and openings."""
    h,w=arrays["ground_y"].shape
    if h%16 or w%16 or owners.shape!=(h,w):raise ValueError("Aligned chunk grid required")
    ids={}
    by_pos={}
    for r in rows:
        if r["id"]!=digest({k:v for k,v in r.items() if k!="id"}) or r["id"] in ids:
            raise ValueError("Invalid or duplicate candidate identity")
        ids[r["id"]]=r
        p=tuple(r["xyz"])
        if len(p)!=3 or any(type(v) is not int for v in p):raise ValueError("Integer voxel required")
        by_pos.setdefault(p,[]).append(r)
    if len(approved)!=len(set(approved)) or not set(approved)<=set(ids):
        raise ValueError("Unknown or duplicate approval")
    prior={tuple(p) for p in arrays.get("opening_xyz",[])}
    edits={};decisions=[]
    for ident in sorted(approved):
        r=ids[ident];p=tuple(r["xyz"]);x,y,z=p
        status=None
        score=float(r["confidence"])
        if r["status"]!="candidate_review_required" or not math.isfinite(score) or not .85<=score<=1 or PALETTE.get(r["material"])!=r["block"]:
            status="invalid_prediction"
        elif len({q["material"] for q in by_pos[p]})!=1:
            status="conflicting_observations"
        elif not (1<=x<w-1 and 1<=z<h-1 and -64<=y<=319):
            status="outside_grid"
        elif names.get(int(owners[z,x]))!=str(r["feature_id"]):
            status="unowned_or_ambiguous"
        elif p in prior or arrays["boundary_top"][z,x]!=-32768 or arrays["step_slabs"][z,x]:
            status="protected_geometry"
        elif "style_wall" in arrays and arrays["style_wall"][z,x]!=0:
            status="explicit_material_protected"
        elif not int(arrays["ground_y"][z,x])<y<int(arrays["wall_top"][z,x]) or (arrays["roof_y"][z,x]!=-32768 and y>=arrays["seam_low"][z,x]):
            status="outside_wall"
        elif block_at(*p)!=block_ids["gray_wool"]:
            status="baseline_mismatch"
        elif not any(block_at(x+dx,y,z+dz)==0 for dx,dz in ((1,0),(-1,0),(0,1),(0,-1))):
            status="not_exposed"
        elif p in edits:
            status="duplicate_observation"
        else:
            edits[p]=(block_ids["gray_wool"],block_ids[r["block"]]);status="applied_reviewed"
        decisions.append({"id":ident,"xyz":list(p),"status":status})
    chunk=lambda p:p[2]//16*(w//16)+p[0]//16
    ordered=sorted(edits,key=lambda p:(chunk(p),p))
    offsets=np.zeros(h//16*(w//16)+1,np.int64)
    for p in ordered:offsets[chunk(p)+1]+=1
    np.cumsum(offsets,out=offsets)
    return {"material_xyz":np.asarray(ordered,np.int32).reshape(-1,3),
            "material_before":np.asarray([edits[p][0] for p in ordered],np.uint16),
            "material_after":np.asarray([edits[p][1] for p in ordered],np.uint16),
            "material_chunk_offsets":offsets},{"counts":dict(Counter(d["status"] for d in decisions)),
            "unreviewed_candidates":len(rows)-len(approved),"changed_voxels":len(ordered),"decisions":decisions}

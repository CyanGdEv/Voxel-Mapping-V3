"""Review-gated openings from registered, metre-resolution facade masks.

Input semantic masks are already registered to a cardinal face of an inferred
building shell. No raw photo inference or measured-structure carving is implied.
"""
from collections import Counter
import hashlib
import json
import math
import numpy as np

def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def components(mask):
    """4-connected components, separately by class; ignore 0 and 255."""
    a=np.asarray(mask)
    if a.ndim!=2 or not a.size or a.size>100_000 or a.dtype.kind not in "iu" or not np.isin(a,[0,1,2,255]).all():
        raise ValueError("Expected bounded integer facade mask: 0 background, 1 window, 2 door, 255 unknown")
    seen=set()
    for v,u in np.argwhere((a==1)|(a==2)):
        root=(int(v),int(u))
        if root in seen:continue
        value=int(a[root]);stack=[root];seen.add(root);part=[]
        while stack:
            r,c=stack.pop();part.append((r,c))
            for p in ((r-1,c),(r+1,c),(r,c-1),(r,c+1)):
                if 0<=p[0]<a.shape[0] and 0<=p[1]<a.shape[1] and p not in seen and a[p]==value:
                    seen.add(p);stack.append(p)
        yield value,sorted(part)

def candidate_openings(faces):
    """Extract complete rectangles; unknown/mixed/fragmented openings are withheld."""
    candidates=[];seen=set()
    for face in sorted(faces,key=lambda f:f["id"]):
        if face["id"] in seen:raise ValueError("Duplicate face id")
        seen.add(face["id"])
        origin=face["origin_xyz"];axis=face["tangent_xz"]
        if len(origin)!=3 or any(type(v) is not int for v in origin) or tuple(axis) not in ((1,0),(-1,0),(0,1),(0,-1)):
            raise ValueError("Integer origin and cardinal tangent required")
        err=float(face["registration_rmse_m"])
        if not math.isfinite(err) or not 0<=err<=.5:raise ValueError("Registration residual exceeds .5m")
        for kind,part in components(face["mask_bottom_up"]):
            rows,cols=zip(*part);height=max(rows)-min(rows)+1;width=max(cols)-min(cols)+1
            xyz=[[origin[0]+u*axis[0],origin[1]+v,origin[2]+u*axis[1]] for v,u in part]
            record={"face_id":face["id"],"feature_id":face["feature_id"],"kind":"window" if kind==1 else "door",
                    "xyz":xyz,"width":width,"height":height,"normal_xz":[-axis[1],axis[0]],
                    "registration_rmse_m":err,"source_sha256":face["source_sha256"]}
            record["id"]=digest(record)
            valid=height*width==len(part) and (1<=width<=8 and 1<=height<=5 if kind==1 else 1<=width<=3 and 2<=height<=4)
            record["status"]="candidate" if valid else "withheld_shape"
            candidates.append(record)
    return candidates

def plan_openings(arrays,candidates,approved,block_ids,block_at):
    """All-or-nothing per reviewed opening with exact material preconditions."""
    known={r["id"] for r in candidates if r["status"]=="candidate"}
    if len(approved)!=len(set(approved)) or not set(approved)<=known:
        raise ValueError("Unknown, duplicate or noncandidate approval")
    h,w=arrays["ground_y"].shape
    edits={};records=[]
    for r in candidates:
        item=dict(r);records.append(item)
        if r["status"]!="candidate":continue
        if r["id"] not in approved:item["status"]="unreviewed";continue
        kind=r["kind"];nx,nz=r["normal_xz"];proposed={};reason=None
        cells={tuple(p) for p in r["xyz"]}
        for x,y,z in sorted(cells):
            if not (1<=x<w-1 and 1<=z<h-1 and -63<=y<=318):
                reason="outside_grid";break
            g=int(arrays["ground_y"][z,x]);roof=int(arrays["roof_y"][z,x]);wall=int(arrays["wall_top"][z,x]);seam=int(arrays["seam_low"][z,x])
            if wall==-32768 or y>=wall or y<=g or (roof!=-32768 and y>=seam) or arrays["boundary_top"][z,x]!=-32768 or arrays["step_slabs"][z,x]:
                reason="protected_geometry";break
            if kind=="window" and y<g+2:
                reason="window_too_low";break
            if kind=="door" and (x,y-1,z) not in cells and y!=g+1:
                reason="door_not_at_floor";break
            expected=int(arrays.get("style_wall",np.zeros((1,1),dtype=np.uint16))[z,x]) if "style_wall" in arrays else 0
            expected=expected or block_ids["gray_wool"]
            if expected==block_ids["glass"] or block_at(x,y,z)!=expected:
                reason="baseline_material_mismatch";break
            # Do not cut into a thick wall, another structure or vegetation.
            # Both sides must already be clear, and a door has a supported floor.
            for dx,dz in ((nx,nz),(-nx,-nz)):
                if block_at(x+dx,y,z+dz)!=0 or (kind=="door" and int(arrays["ground_y"][z+dz,x+dx])!=g):
                    reason="blocked_access";break
            if reason:break
            if (x,y,z) in edits:
                reason="overlapping_opening";break
            proposed[x,y,z]=(expected,block_ids["glass"] if kind=="window" else 0)
        if reason:item["status"]=reason;continue
        edits.update(proposed);item["status"]="applied_reviewed";item["cells"]=len(proposed)
    chunk=lambda p:p[2]//16*(w//16)+p[0]//16
    ordered=sorted(edits,key=lambda p:(chunk(p),p))
    offsets=np.zeros((h//16)*(w//16)+1,np.int64)
    for p in ordered:offsets[chunk(p)+1]+=1
    np.cumsum(offsets,out=offsets)
    payload={"opening_xyz":np.asarray(ordered,np.int32).reshape(-1,3),
             "opening_before":np.asarray([edits[p][0] for p in ordered],np.uint16),
             "opening_after":np.asarray([edits[p][1] for p in ordered],np.uint16),
             "opening_chunk_offsets":offsets}
    return payload,{"counts":dict(Counter(r["status"] for r in records)),"features":records,"changed_voxels":len(ordered)}

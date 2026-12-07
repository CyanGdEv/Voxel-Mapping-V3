"""Evidence-aware canopy extent and height-stratum audits.

DSM extension is a contextual candidate, not a measured vegetation label.
Provider-classified raw returns are observations, not reviewed tree identities.
"""
import json
from pathlib import Path
import numpy as np
from scipy.ndimage import distance_transform_edt
from voxel_mapper.public_evidence import sha

def canopy_extent(woods,ground,surface,paths,protected,*,max_overhang=4):
    """Retain continuous high DSM returns over mapped paving near woodland.

    No invented canopy in unobserved columns. A bridge/roof/other protected
    structure always wins. Extra columns must be connected by height continuity.
    """
    if not 0<=max_overhang<=8:raise ValueError("Bounded overhang distance required")
    hag=surface-ground
    eligible=np.isfinite(hag)&(hag>=3)&~protected
    core=woods&eligible
    if not core.any():return core,core.copy()
    near=distance_transform_edt(~core)<=max_overhang
    allowed=eligible&paths&near
    reached=core.copy()
    h,w=core.shape
    for _ in range(max_overhang):
        grow=np.zeros(core.shape,bool)
        for dz,dx in ((1,0),(-1,0),(0,1),(0,-1)):
            src=(slice(max(0,-dz),min(h,h-dz)),slice(max(0,-dx),min(w,w-dx)))
            dst=(slice(max(0,dz),min(h,h+dz)),slice(max(0,dx),min(w,w+dx)))
            grow[dst]|=reached[src]&allowed[dst]&(np.abs(surface[src]-surface[dst])<=2.5)
        reached|=grow
    return reached,reached&~core

def raw_return_cells(source,bounds,vertical_offset=0):
    """Replay exact dated LAS and DTM; retain only quality vegetation returns.

    Returns from multiple pulses in one voxel are stronger than isolated
    returns but still not independent semantic confirmation.
    """
    from voxel_mapper.ride_scene_intake import select_scene
    source=Path(source)
    receipt=json.loads((source/"lidar-evidence.json").read_text())
    data,report=select_scene(source/"ea-point-cloud.las",source/"ea-national-dtm.tif",receipt,bounds,max_points=250000)
    xyz=data["xyz_bng_odn"];cls=data["provider_class"];hag=data["height_above_ground_m"]
    good=np.isin(cls,[3,4,5])&np.isfinite(hag)&(hag>=1)&(hag<=65)
    # Deduplicate exact XYZ before counting within the metre cell.
    points=np.unique(xyz[good],axis=0)
    x0,y0,x1,y1=bounds
    cells=np.column_stack([np.floor(points[:,0]-x0),np.floor(points[:,2]-vertical_offset),np.floor(y1-points[:,1])]).astype(np.int32)
    cells,counts=np.unique(cells,axis=0,return_counts=True)
    take=(counts>=2)&(cells[:,0]>=0)&(cells[:,0]<x1-x0)&(cells[:,2]>=0)&(cells[:,2]<y1-y0)
    return cells[take],counts[take],{"source_sha256":report["source_sha256"],"dtm_sha256":report["dtm_sha256"],"survey":report["survey"],
        "bounds_bng":list(bounds),"vertical_offset_m":vertical_offset,"vegetation_class_returns":int(good.sum()),
        "unique_xyz":len(points),"supported_voxel_candidates":int(take.sum()),"single_return_voxels_withheld":int((counts<2).sum()),
        "role":"provider-classified vegetation evidence; may include misclassified rides or structures","native_blocks_changed":0}

def coverage_audit(observed,ground,top,xyz,ids,leaf_ids,paths,*,offset=0):
    """Compare the observed crown projection and top heights with generated leaves.

    Reports sightline-relevant height bands, not true optical occlusion.
    """
    h,w=observed.shape
    leaf=np.isin(ids,list(leaf_ids));q=xyz[leaf]
    covered=np.zeros((h,w),bool);actual=np.full((h,w),-32768,np.int32)
    if len(q):
        x,y,z=q.T;covered[z,x]=True;np.maximum.at(actual,(z,x),y+1)
        hag=y-ground[z,x]
        bands={name:int(np.sum((hag>=lo)&(hag<hi))) for name,lo,hi in [("eye_level_1_to_3m",1,3),("low_crown_3_to_6m",3,6),("mid_crown_6_to_12m",6,12),("upper_crown_12m_plus",12,100)]}
    else:bands={k:0 for k in ("eye_level_1_to_3m","low_crown_3_to_6m","mid_crown_6_to_12m","upper_crown_12m_plus")}
    overlap=observed&covered;overhang=observed&paths
    errors=actual[overlap]-top[overlap] if overlap.any() else np.array([])
    return {"observed_columns":int(observed.sum()),"rendered_observed_columns":int(overlap.sum()),
        "missing_observed_columns":int((observed&~covered).sum()),"outside_observed_columns":int((covered&~observed).sum()),
        "observed_path_overhang_columns":int(overhang.sum()),"rendered_path_overhang_columns":int((overhang&covered).sum()),
        "crown_projection_coverage":float(overlap.sum()/max(1,observed.sum())),
        "mean_absolute_top_error_m":float(np.abs(errors).mean()) if len(errors) else None,
        "leaf_voxels_by_height_band":bands,"true_sightline_validation":False}

def raw_coverage(cells,generated_xyz):
    """Direct voxel agreement; absence of a return never establishes free space."""
    observed=set(map(tuple,cells));rendered=set(map(tuple,generated_xyz))
    return {"candidate_voxels":len(observed),"matching_voxels":len(observed&rendered),
            "unmatched_candidate_voxels":len(observed-rendered),"actual_visibility_validated":False}

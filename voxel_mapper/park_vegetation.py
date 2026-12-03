"""Park-scale provider vegetation evidence, aligned to one dated DTM.

Not a semantic classification or a measured foliage volume. No production
placement is performed here. Unknown columns remain unknown.
"""
import json
from pathlib import Path
import numpy as np
from voxel_mapper.public_evidence import sha

def scan(cloud,dtm,receipt,*,max_points=15_000_000):
    import laspy,rasterio
    from voxel_mapper.point_cloud import is_bng
    if sha(cloud)!=receipt["classified_cloud"]["sha256"] or sha(dtm)!=receipt["dtm_sha256"] or receipt["horizontal_crs"]!="EPSG:27700" or receipt["vertical_datum"]!="ODN":
        raise ValueError("Dated source identity mismatch")
    bounds=receipt["bounds_bng"];x0,y0,x1,y1=bounds;h,w=y1-y0,x1-x0
    if h*w>4_000_000:raise ValueError("Park grid budget exceeded")
    veg=[];other=[];scanned=0;structure=np.zeros((h,w),bool)
    with rasterio.open(dtm) as ds,laspy.open(cloud) as reader:
        if tuple(ds.bounds)!=tuple(bounds) or ds.res!=(1,1) or ds.crs.to_epsg()!=27700 or not is_bng(reader.header.parse_crs()) or reader.header.point_count>max_points:raise ValueError("Native survey crop mismatch")
        ground=ds.read(1,masked=True).astype(np.float32).filled(np.nan)
        for p in reader.chunk_iterator(250000):
            scanned+=len(p)
            e,n,y=map(np.asarray,(p.x,p.y,p.z));cls=np.asarray(p.classification)
            ok=np.isfinite(e)&np.isfinite(n)&np.isfinite(y)&(e>=x0)&(e<x1)&(n>y0)&(n<=y1)&~np.asarray(p.withheld,bool)&~np.asarray(p.synthetic,bool)
            ok&=(np.asarray(p.return_number)>=1)&(np.asarray(p.return_number)<=np.asarray(p.number_of_returns))
            e,n,y,cls=e[ok],n[ok],y[ok],cls[ok];x=np.floor(e-x0).astype(np.int32);z=np.floor(y1-n).astype(np.int32)
            hag=y-ground[z,x];v=np.isin(cls,[3,4,5])&np.isfinite(hag)&(hag>=1)&(hag<=65)
            veg.append(np.column_stack([e[v],y[v],n[v]]))
            b=np.isin(cls,[6,17]);structure[z[b],x[b]]=True
            c=np.isin(cls,[2,6,9,17])&(hag>=1)&(hag<=65)
            other.append(np.column_stack([x[c],np.floor(y[c]).astype(np.int32),z[c]]))
        if scanned!=reader.header.point_count:raise ValueError("Truncated cloud")
    raw=np.unique(np.concatenate(veg),axis=0)
    q=np.floor(np.column_stack([raw[:,0]-x0,raw[:,1],y1-raw[:,2]])).astype(np.int32)
    del raw,veg
    q,counts=np.unique(q,axis=0,return_counts=True);q=q[counts>=2]
    # Exact voxel conflicts and nearby classified structures are excluded.
    from scipy.ndimage import binary_dilation
    near=binary_dilation(structure,iterations=1)
    blocked=near[q[:,2],q[:,0]]
    def packed(a):return (a[:,2].astype(np.int64)*w+a[:,0])*2048+a[:,1]+512
    conflicting=np.isin(packed(q),np.unique(packed(np.concatenate(other))))|blocked
    review=q[~conflicting]
    low=np.full((h,w),32767,np.int16);high=np.full((h,w),-32768,np.int16);depth=np.zeros((h,w),np.uint16)
    if len(review):
        x,y,z=review.T
        np.minimum.at(low,(z,x),y);np.maximum.at(high,(z,x),y);np.add.at(depth,(z,x),1)
    arrays={"dated_ground_odn":ground,"vegetation_low_odn":low,"vegetation_high_odn":high,"supported_vertical_cells":depth,"structure_context":near}
    report={"bounds_bng":bounds,"survey":receipt["survey"],"source_sha256":receipt["classified_cloud"]["sha256"],"dtm_sha256":receipt["dtm_sha256"],"scanned_points":scanned,
        "candidate_voxels":len(q),"conflict_filtered_voxels":int(conflicting.sum()),"review_voxels":len(review),"review_columns":int((depth>0).sum()),
        "multilevel_columns":int((depth>=2).sum()),"finite_dated_ground_fraction":float(np.isfinite(ground).mean()),"native_blocks_changed":0,
        "limitations":["Provider vegetation class is not verified semantic truth; ride misclassification remains possible.","No-return columns are unknown.","Heights use dated native ODN DTM."]}
    return arrays,report

def guide(arrays,terrain,surface,context,protected,paths,offset):
    """Use corroborated lower-crown evidence only in mapped vegetation context."""
    low=arrays["vegetation_low_odn"];high=arrays["vegetation_high_odn"];n=arrays["supported_vertical_cells"];dated=arrays["dated_ground_odn"]
    if any(a.shape!=terrain.shape for a in arrays.values()):raise ValueError("Vegetation evidence grid mismatch")
    registered=np.isfinite(dated)&(np.abs(dated-terrain)<=.5)
    top_agreement=np.isfinite(surface)&(np.abs(high+1-surface)<=2)
    supported=(n>=2)&registered&top_agreement&~protected&~arrays["structure_context"]
    accepted=supported&context
    # Low point supports a lower crown, not solid occupancy between returns.
    bottom=np.full(terrain.shape,32767,np.int32)
    bottom[accepted]=low[accepted].astype(np.int32)-offset
    return bottom,{"supported_multilevel_columns":int(supported.sum()),"accepted_context_columns":int(accepted.sum()),
        "accepted_overhang_columns":int((accepted&paths).sum()),"outside_context_review_columns":int((supported&~context).sum()),
        "terrain_mismatch_columns":int(((n>=2)&~registered).sum()),"surface_mismatch_columns":int(((n>=2)&~top_agreement).sum()),
        "actual_species_or_visibility_validated":False}

def load(root,bounds):
    root=Path(root);r=json.loads((root/"report.json").read_text());p=root/"vegetation-profiles.npz"
    if r["bounds_bng"]!=list(bounds) or r["payload_sha256"]!=sha(p) or not r["survey"]["survey_start"]:raise ValueError("Vegetation source identity mismatch")
    with np.load(p,allow_pickle=False) as f:a=dict(f)
    if set(a)!={"dated_ground_odn","vegetation_low_odn","vegetation_high_odn","supported_vertical_cells","structure_context"}:raise ValueError("Unexpected vegetation evidence payload")
    return a,r

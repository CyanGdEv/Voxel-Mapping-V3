"""Prepare bounded review scenes from actual dated EA LiDAR, without pseudo-labels."""
import json
from pathlib import Path
from collections import Counter
import numpy as np
from voxel_mapper.public_evidence import sha

def select_scene(cloud,dtm,receipt,bounds,*,max_points=250000,max_scan=15000000):
    import laspy,rasterio
    from voxel_mapper.point_cloud import is_bng
    cloud_hash=sha(cloud)
    if cloud_hash!=receipt["classified_cloud"]["sha256"] or receipt["horizontal_crs"]!="EPSG:27700" or receipt["vertical_datum"]!="ODN":
        raise ValueError("Original cropped survey identity required")
    if receipt.get("dtm_sha256") and sha(dtm)!=receipt["dtm_sha256"]:raise ValueError("DTM identity mismatch")
    if not receipt.get("survey",{}).get("survey_start"):raise ValueError("Dated survey required")
    x0,y0,x1,y1=bounds
    if not x0<x1 or not y0<y1 or (x1-x0)*(y1-y0)>100000:raise ValueError("Bounded review crop required")
    a,b,c,d=receipt["bounds_bng"]
    if not a<=x0<x1<=c or not b<=y0<y1<=d:raise ValueError("Crop outside receipt")
    pieces=[];scanned=0;retained=0;excluded=0
    with rasterio.open(dtm) as terrain,laspy.open(cloud) as reader:
        if not is_bng(reader.header.parse_crs()) or reader.header.point_count>max_scan:
            raise ValueError("Bounded BNG cloud required")
        if terrain.crs.to_epsg()!=27700 or terrain.res!=(1,1) or tuple(terrain.bounds)!=tuple(receipt["bounds_bng"]):
            raise ValueError("Exact dated native terrain crop required")
        data=terrain.read(1,masked=True).astype(float).filled(np.nan);inv=~terrain.transform
        for chunk in reader.chunk_iterator(250000):
            start=scanned;scanned+=len(chunk)
            e,n,z=map(np.asarray,(chunk.x,chunk.y,chunk.z))
            cls=np.asarray(chunk.classification)
            inside=(e>=x0)&(e<x1)&(n>y0)&(n<=y1)&np.isfinite(e)&np.isfinite(n)&np.isfinite(z)
            quality=~np.asarray(chunk.withheld,bool)&~np.asarray(chunk.synthetic,bool)&~np.isin(cls,[7,18])
            quality&=(np.asarray(chunk.return_number)>=1)&(np.asarray(chunk.return_number)<=np.asarray(chunk.number_of_returns))
            excluded+=int(np.sum(inside&~quality));ids=np.flatnonzero(inside&quality)
            if not len(ids):continue
            col,row=inv*(e[ids],n[ids]);col=np.floor(col).astype(int);row=np.floor(row).astype(int)
            valid=(col>=0)&(col<terrain.width)&(row>=0)&(row<terrain.height)
            hag=np.full(len(ids),np.nan);hag[valid]=z[ids[valid]]-data[row[valid],col[valid]]
            retained+=len(ids)
            if retained>max_points:raise ValueError("Point budget exceeded; choose a smaller crop rather than thinning geometry")
            pieces.append((np.column_stack([e[ids],n[ids],z[ids]]),ids.astype(np.int64)+start,cls[ids],hag))
        if scanned!=reader.header.point_count:raise ValueError("Truncated cloud")
    if not pieces:raise ValueError("No usable observations")
    xyz,ordinal,provider,hag=(np.concatenate([p[i] for p in pieces]) for i in range(4))
    payload={"xyz_bng_odn":xyz,"original_source_index":ordinal,"provider_class":provider,"height_above_ground_m":hag}
    report={"source_sha256":cloud_hash,"dtm_sha256":sha(dtm),"survey":receipt["survey"],
            "survey_lineage":receipt["lineage_family"],"bounds_bng":list(bounds),"scanned_points":scanned,
            "retained_points":retained,"excluded_quality_points":excluded,
            "provider_classes":{str(k):int(v) for k,v in Counter(provider).items()},
            "reviewed_labels":0,"training_ready":False,"inferred_points":0,"native_blocks_changed":0,
            "ordinal_scope":"Exact record index in the hash-bound cropped LAS, not the upstream full tile.",
            "limitations":["Provider classes preserved as metadata, not training labels.","DTM height is contextual; no points or missing geometry inferred."]}
    return payload,report

def prepare(source,output,park,bounds):
    source=Path(source);output=Path(output)
    if output.exists():raise ValueError("Fresh scene directory required")
    receipt=json.loads((source/"lidar-evidence.json").read_text())
    data,report=select_scene(source/"ea-point-cloud.las",source/"ea-national-dtm.tif",receipt,bounds)
    output.mkdir(parents=True);path=output/"scene.npz";np.savez_compressed(path,**data)
    scene={"park":park,"file":path.name,"sha256":sha(path),"source_sha256":report["source_sha256"],
           "crs":"EPSG:27700","vertical_datum":"ODN","review_file":"review.json"}
    (output/"scene.json").write_text(json.dumps(scene,indent=2))
    (output/"review.json").write_text(json.dumps({"scene_sha256":scene["sha256"],"source_sha256":scene["source_sha256"],"returns":[]},indent=2))
    (output/"report.json").write_text(json.dumps({**report,"scene_sha256":scene["sha256"],"receipt_sha256":sha(source/"lidar-evidence.json")},indent=2))
    return report

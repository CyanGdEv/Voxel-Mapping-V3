"""Reconcile old voxel-level ride labels with original point records, without relabelling."""
from collections import Counter
import numpy as np
from voxel_mapper.public_evidence import sha

CLASSES=("ride_track","ride_support","ride_theming","ride_platform","queue_structure","building","vegetation","other","unknown")

def legacy_summary(report):
    classes={int(k):int(v) for k,v in report["source_class_counts_within_selected_voxels"]["1"].items()}
    n=sum(classes.values());conflict=sum(v for k,v in classes.items() if k in (3,4,5))
    return {"reviewed_track_voxels":report["extraction"]["reviewed_measured_track_voxels"],
            "returns_in_track_voxels":n,"provider_vegetation_class_returns":conflict,
            "source_class_counts":classes,"possible_point_roles":list(CLASSES),
            "point_labels_accepted":0,"native_blocks_changed":0,
            "scope":"Historical aggregate only; no original point replay."}

def reconcile(cloud,sidecar,report,*,expected_sidecar_sha256,max_points=15000000):
    import laspy
    from voxel_mapper.point_cloud import is_bng
    source=report["extraction"]["source_hashes"]["cloud"]
    if sha(cloud)!=source or sha(sidecar)!=expected_sidecar_sha256:
        raise ValueError("Source identity mismatch")
    with np.load(sidecar,allow_pickle=False) as a:
        ordinal=a["original_source_index"];p=a["xyz_BNG_ODN"];state=a["review_state"]
    if ordinal.ndim!=1 or ordinal.dtype.kind not in "iu" or p.shape!=(len(ordinal),3) or state.shape!=ordinal.shape or len(ordinal)>500000 or len(np.unique(ordinal))!=len(ordinal) or not np.isfinite(p).all() or not np.isin(state,[1,2,3,4]).all():
        raise ValueError("Invalid sidecar")
    if len(ordinal) and ordinal.min()<0:raise ValueError("Negative ordinal")
    order=np.argsort(ordinal);ordinal=ordinal[order].astype(np.int64);p=p[order][:,[0,2,1]];state=state[order]
    frame=report["extraction"]["source_frame"]
    a,b,c,d,e,f=frame["grid_transform"]
    if frame["horizontal_crs"]!="EPSG:27700" or (a,b,d,e)!=(1,0,0,-1):
        raise ValueError("Original metre BNG grid required")
    offset=frame["vertical_offset_m"]
    rows=[];classes=Counter();scanned=0
    with laspy.open(cloud) as reader:
        if not is_bng(reader.header.parse_crs()) or reader.header.point_count>max_points:
            raise ValueError("Bounded original BNG cloud required")
        if len(ordinal) and ordinal[-1]>=reader.header.point_count:raise ValueError("Ordinal outside cloud")
        for chunk in reader.chunk_iterator(500000):
            start=scanned;scanned+=len(chunk);lo,hi=np.searchsorted(ordinal,[start,scanned])
            if lo==hi:continue
            sub=chunk[ordinal[lo:hi]-start]
            actual=np.column_stack([np.asarray(sub.x),np.asarray(sub.y),np.asarray(sub.z)])
            if not np.allclose(actual,p[lo:hi],rtol=0,atol=1e-7):
                raise ValueError("Coordinates differ from original LAS")
            for j,i in enumerate(range(lo,hi)):
                cls=int(sub.classification[j]);prior=int(state[i])
                if prior==1:classes[cls]+=1
                east,north,height=actual[j]
                cell=[int(np.floor(east-c)),int(np.floor(height-offset)),int(np.floor(f-north))]
                invalid=bool(sub.withheld[j]) or bool(sub.synthetic[j]) or cls in (7,18) or not 1<=int(sub.return_number[j])<=int(sub.number_of_returns[j])
                status="excluded_quality" if invalid else "provider_semantic_conflict" if prior==1 and cls in (2,3,4,5) else "point_review_required"
                rows.append({"source_index":int(ordinal[i]),"xyz_bng_odn":actual[j].tolist(),"xyz":cell,
                    "provider_class":cls,"legacy_voxel_state":prior,"status":status,
                    "point_role":"unknown","reviewed":False,"native_placement_eligible":False})
        if scanned!=reader.header.point_count:raise ValueError("Truncated LAS")
    expected={int(k):int(v) for k,v in report["source_class_counts_within_selected_voxels"]["1"].items()}
    if dict(classes)!=expected:raise ValueError("Legacy class counts differ from campaign")
    return {"cloud_sha256":source,"sidecar_sha256":expected_sidecar_sha256,"scanned_returns":scanned,
            "point_review_queue":rows,"counts":dict(Counter(r["status"] for r in rows)),
            "possible_point_roles":list(CLASSES),"point_labels_accepted":0,"inferred_voxels":0,"native_blocks_changed":0}

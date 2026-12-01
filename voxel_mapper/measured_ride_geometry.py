"""Strict measured ride extraction: original point ordinals, no gap filling."""
from collections import Counter,defaultdict
import math
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.geometry_evidence_gate import audit_geometry

ROLES=frozenset(("ride_track","ride_support","ride_platform","ride_structure","queue_structure"))
def extract_reviewed(cloud,source,review,grid,*,protected=(),max_points=15000000):
    import laspy
    from voxel_mapper.point_cloud import is_bng
    identity=sha(cloud)
    if identity!=source["sha256"] or identity!=review["cloud_sha256"]:
        raise ValueError("Original LAS and review identities differ")
    if source.get("crs")!="EPSG:27700" or source.get("vertical_datum")!="ODN" or not source.get("observation_date"):
        raise ValueError("Dated BNG/ODN source required")
    err=float(source["registration_rmse_m"])
    if not math.isfinite(err) or not 0<=err<=.5:raise ValueError("Registration exceeds tolerance")
    a,b,c,d,e,f=map(float,grid["transform"])
    if (a,b,d,e)!=(1,0,0,-1) or not all(map(math.isfinite,(c,f))):
        raise ValueError("North-up one metre grid required")
    h,w=grid["shape"];offset=float(grid["vertical_offset_m"])
    if not all(type(x) is int and x>0 for x in (h,w)) or not math.isfinite(offset):raise ValueError("Invalid grid")
    if review.get("grid")!=grid:raise ValueError("Review grid identity differs")
    requested={}
    for row in review["returns"]:
        i=row["source_index"]
        if type(i) is not int or i<0 or i in requested:raise ValueError("Duplicate or invalid LAS ordinal")
        if row["role"] not in ROLES or not row.get("feature_id") or row.get("reviewed") is not True:
            raise ValueError("Only explicit reviewed ride identities permitted")
        expected=np.asarray(row["xyz_bng_odn"],float)
        if expected.shape!=(3,) or not np.isfinite(expected).all():raise ValueError("Invalid reviewed XYZ")
        requested[i]=row
    if len(requested)>500000:raise ValueError("Review budget exceeded")
    ordered=np.asarray(sorted(requested),np.int64);points=[];rejected=[];scanned=0
    with laspy.open(cloud) as reader:
        if not is_bng(reader.header.parse_crs()) or reader.header.point_count>max_points:
            raise ValueError("Bounded native BNG point cloud required")
        if len(ordered) and ordered[-1]>=reader.header.point_count:raise ValueError("Review ordinal outside source")
        scales=np.asarray(reader.header.scales)
        if not np.isfinite(scales).all() or not (scales>0).all():raise ValueError("Invalid LAS scale")
        for chunk in reader.chunk_iterator(500000):
            start=scanned;scanned+=len(chunk)
            lo,hi=np.searchsorted(ordered,[start,scanned])
            take=ordered[lo:hi]-start
            if not len(take):continue
            sub=chunk[take]
            positions=np.column_stack([np.asarray(sub.x),np.asarray(sub.y),np.asarray(sub.z)])
            for j,i in enumerate(ordered[lo:hi]):
                row=requested[int(i)];pos=positions[j]
                if not np.allclose(pos,row["xyz_bng_odn"],atol=1e-7,rtol=0):
                    raise ValueError("Reviewed coordinates do not match original LAS ordinal")
                x,z=math.floor(pos[0]-c),math.floor(f-pos[1]);y=math.floor(pos[2]-offset)
                reason=None
                if bool(sub.withheld[j]) or bool(sub.synthetic[j]) or int(sub.classification[j]) in (2,3,4,5,7,18):
                    reason="excluded_las_flags_or_class"
                elif not 1<=int(sub.return_number[j])<=int(sub.number_of_returns[j]):
                    reason="invalid_return_number"
                elif not (0<=x<w and 0<=z<h and -64<=y<=319):
                    reason="outside_grid"
                if reason:
                    rejected.append({"source_index":int(i),"status":reason});continue
                points.append({"source_index":int(i),"xyz_bng_odn":pos.tolist(),"xyz":[x,y,z],
                    "feature_id":row["feature_id"],"role":row["role"],"LAS_class":int(sub.classification[j]),
                    "return_number":int(sub.return_number[j]),"number_of_returns":int(sub.number_of_returns[j])})
        if scanned!=reader.header.point_count:raise ValueError("Truncated LAS source")
    groups=defaultdict(list)
    for p in points:groups[tuple(p["xyz"])].append(p)
    proposals=[];observations=[];by_id={}
    for cell,rows in sorted(groups.items()):
        identities={(r["feature_id"],r["role"]) for r in rows}
        if len(identities)!=1:
            rejected.append({"xyz":list(cell),"status":"ambiguous_feature_or_role","source_indices":[r["source_index"] for r in rows]})
            continue
        feature,role=next(iter(identities));ident=":".join(map(str,cell))
        # Each selected cell has at least one original return; multiple returns
        # from this survey do not count as independent survey sources.
        proposal={"id":ident,"xyz":list(cell),"feature_id":feature,"geometry_kind":"lidar_return"}
        proposals.append(proposal);by_id[ident]=rows
        observations.append({"xyz":list(cell),"feature_id":feature,"source_id":"cloud",
            "state":"occupied","kind":"lidar_return","reviewed":True})
    audit=audit_geometry(proposals,observations,{"cloud":source},protected=protected)
    eligible=[]
    for row in audit["proposals"]:
        original=by_id[row["id"]]
        if row["status"]=="directly_supported_review_candidate":
            eligible.append({**row,"role":original[0]["role"],
                "source_indices":[p["source_index"] for p in original],"original_returns":original})
        else:rejected.append(row)
    return {"cloud_sha256":identity,"grid":grid,"scanned_returns":scanned,
            "reviewed_return_count":len(requested),"eligible_voxels":eligible,
            "eligible_by_role":dict(Counter(p["role"] for p in eligible)),
            "rejections":rejected,"rejection_counts":dict(Counter(p["status"] for p in rejected)),
            "inferred_voxels":0,"native_placement_performed":False,"complete_ride_reconstructed":False,
            "limitations":["Review labels and registration are supplied; original coordinates are independently replayed.",
                "LAS classification is a conservative exclusion filter, not verified ride semantics.",
                "Missing points, tunnels, gaps, banking and hidden structure are not reconstructed."]}

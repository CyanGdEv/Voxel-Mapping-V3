"""Register documented sections and compare them with original measured points.

Section drawing axes are chainage along an explicitly reviewed plan cut and
ODN elevation. An elevation projection is not a 3D surface.
"""
import math
import numpy as np
from voxel_mapper.planning_vectors import register_plan
from voxel_mapper.ride_segmentation import ROLES

def section_axis(plan,vector_id,reverse=False):
    """Use an existing registered straight plan line; never infer viewing direction."""
    matches=[f for f in plan["features"] if f["properties"]["vector_id"]==vector_id]
    if len(matches)!=1:raise ValueError("Unique registered section-cut line required")
    row=matches[0]
    if row["geometry"]["type"]!="LineString" or row["properties"].get("geometry_role")!="registered_document_line":
        raise ValueError("Registered plan line required")
    p=np.asarray(row["geometry"]["coordinates"],float)
    if p.shape!=(2,2) or not np.isfinite(p).all():raise ValueError("Straight finite plan cut required")
    if reverse:p=p[::-1].copy()
    length=float(np.linalg.norm(p[1]-p[0]))
    if not .5<=length<=2000:raise ValueError("Invalid cut extent")
    return p[0],(p[1]-p[0])/length,length

def register_section(page,spec,plan):
    """Register a true section with explicit independently checked levels."""
    if spec["view_type"]!="cross_section":
        raise ValueError("Only true cross-sections may be assigned a section plane; elevations retain unknown depth")
    if spec.get("vertical_datum")!="ODN" or spec.get("cut_verified") is not True:
        raise ValueError("Reviewed cut identity and ODN levels required")
    origin,axis,length=section_axis(plan,spec["cut_vector_id"],spec["reverse_cut"])
    bounds=page["unrotated_bounds_pt"];region=spec["region_pt"]
    if not bounds[0]<=region[0]<region[2]<=bounds[2] or not bounds[1]<=region[1]<region[3]<=bounds[3]:
        raise ValueError("Section viewport outside drawing")
    reg=register_plan(spec["fit_controls"],spec["check_controls"],region,spec["scale_denominator"])
    # Orthogonal drawing axes must actually represent chainage and elevation.
    mat=np.asarray(reg["matrix"]);s=reg["metres_per_point"]
    if abs(mat[0,1]/s)>.02 or abs(mat[1,0]/s)>.02 or mat[0,0]<=0 or mat[1,1]>=0:
        raise ValueError("Section axes not aligned with chainage and elevation")
    from shapely.geometry import Polygon,LineString
    hull=Polygon(reg["control_hull_pt"]);known={v["id"]:v for v in page["vectors"]}
    labels=spec["reviewed_vectors"]
    ids=[r["vector_id"] for r in labels]
    if len(ids)!=len(set(ids)) or not set(ids)<=set(known):raise ValueError("Unknown or duplicate vector identity")
    result=[];withheld=[]
    for row in labels:
        v=known[row["vector_id"]]
        if row["role"] not in ROLES or not row.get("feature_id"):raise ValueError("Explicit structural role and feature required")
        if v["primitive"]!="l":withheld.append({"id":v["id"],"reason":"nonlinear_primitive"});continue
        xy=np.asarray(v["coordinates_pt"],float)
        if not hull.covers(LineString(xy)) or np.linalg.norm(xy[1]-xy[0])==0:
            withheld.append({"id":v["id"],"reason":"outside_control_hull_or_degenerate"});continue
        sh=xy@mat+np.asarray(reg["offset"])
        if np.any(sh[:,0]<-1e-7) or np.any(sh[:,0]>length+1e-7):
            withheld.append({"id":v["id"],"reason":"outside_reviewed_cut_extent"});continue
        horizontal=origin+sh[:,0,None]*axis
        points=np.column_stack([horizontal,sh[:,1]])
        result.append({"vector_id":v["id"],"feature_id":row["feature_id"],"role":row["role"],
                       "coordinates_bng_odn":points.tolist(),"status":"document_section_candidate",
                       "source_sha256":v["source_sha256"],"as_built_verified":False})
    return {"registration":reg,"cut_origin_bng":origin.tolist(),"cut_direction":axis.tolist(),"cut_length_m":length,
            "lines":result,"withheld":withheld,"vertical_datum":"ODN","native_blocks_changed":0}

def compare_points(section,xyz,ordinals,*,distance_m=.5):
    """Point-to-segment comparison of actual returns, not section rasterisation.

    Retain all competing document identities within threshold. Proximity alone
    does not prove that a return belongs to the proposed object.
    """
    xyz=np.asarray(xyz,np.float64);ids=np.asarray(ordinals)
    if xyz.ndim!=2 or xyz.shape[1]!=3 or len(xyz)>250000 or not np.isfinite(xyz).all() or ids.shape!=(len(xyz),) or ids.dtype.kind not in "iu" or len(np.unique(ids))!=len(ids) or np.any(ids<0):
        raise ValueError("Bounded measured point records required")
    if not 0<distance_m<=.5 or len(section["lines"])>5000:raise ValueError("Bounded comparison required")
    if len(xyz)*len(section["lines"])>150000000:raise ValueError("Comparison budget exceeded")
    candidates={};summaries=[]
    for line in section["lines"]:
        p=np.asarray(line["coordinates_bng_odn"],float)
        if p.shape!=(2,3) or not np.isfinite(p).all():raise ValueError("Finite section line required")
        d=p[1]-p[0];den=float(d@d)
        if den<=0:raise ValueError("Degenerate section line")
        # Bounding-box prefilter before exact segment distances.
        eligible=np.flatnonzero(np.all((xyz>=p.min(0)-distance_m)&(xyz<=p.max(0)+distance_m),axis=1))
        diff=xyz[eligible]-p[0];t=np.clip(diff@d/den,0,1)
        dist=np.linalg.norm(diff-t[:,None]*d,axis=1)
        hit=eligible[dist<=distance_m];scores=dist[dist<=distance_m]
        for i,err in zip(hit,scores):
            candidates.setdefault(int(i),[]).append({"vector_id":line["vector_id"],"feature_id":line["feature_id"],
                "role":line["role"],"distance_m":float(err)})
        summaries.append({"vector_id":line["vector_id"],"nearby_original_returns":len(hit),
            "minimum_distance_m":float(scores.min()) if len(scores) else None,
            "status":"nearby_observation_only" if len(hit) else "no_nearby_observation"})
    records=[]
    for i,matches in sorted(candidates.items()):
        roles={(m["feature_id"],m["role"]) for m in matches}
        records.append({"source_index":int(ids[i]),"xyz_bng_odn":xyz[i].tolist(),"document_matches":sorted(matches,key=lambda m:(m["distance_m"],m["vector_id"])),
            "status":"ambiguous_document_roles" if len(roles)>1 else "spatial_agreement_review_required",
            "reviewed":False,"placement_eligible":False})
    return {"distance_threshold_m":distance_m,"input_returns":len(xyz),"candidate_returns":len(records),
            "ambiguous_returns":sum(r["status"]=="ambiguous_document_roles" for r in records),
            "point_candidates":records,"document_line_coverage":summaries,
            "inferred_points":0,"accepted_labels":0,"native_blocks_changed":0,
            "limitations":["Nearness to a document line does not establish semantic identity or as-built status.",
                           "No nearby returns means unresolved evidence, not confirmed empty space.",
                           "No extruded section, completed solid, surface mesh or inferred height."]}

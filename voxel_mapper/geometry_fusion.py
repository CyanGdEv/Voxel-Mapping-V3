"""Exact-point evidence ledger: separate measured occupancy from semantic/context evidence."""
from collections import Counter,defaultdict
from datetime import date
import math
import numpy as np
from voxel_mapper.ride_segmentation import ROLES
from voxel_mapper.geometry_evidence_gate import audit_geometry

CONTEXT_KINDS={"planning_section","planning_plan","os_footprint","aerial_outline","osm_route","model_prediction"}
def fuse(xyz,ordinals,grid,source,contexts=(),reviews=(),protected=()):
    p=np.asarray(xyz,dtype=float);ids=np.asarray(ordinals)
    if p.ndim!=2 or p.shape[1]!=3 or len(p)>250000 or not np.isfinite(p).all() or ids.shape!=(len(p),) or ids.dtype.kind not in "iu" or len(np.unique(ids))!=len(ids) or np.any(ids<0):
        raise ValueError("Unique bounded measured point records required")
    if source["crs"]!="EPSG:27700" or source["vertical_datum"]!="ODN" or not source["sha256"] or not source["lineage"]:
        raise ValueError("Dated native survey identity required")
    epoch=date.fromisoformat(source["date"])
    if type(grid["shape"][0]) is not int or type(grid["shape"][1]) is not int:raise ValueError("Integer shape required")
    h,w=grid["shape"];a,b,c,d,e,f=grid["transform"];offset=float(grid["vertical_offset_m"])
    if (a,b,d,e)!=(1,0,0,-1) or min(h,w)<=0 or not np.isfinite([c,f,offset]).all():raise ValueError("Native metre grid required")
    lookup={int(i):j for j,i in enumerate(ids)}
    def match(r):
        i=r["source_index"]
        if type(i) is not int or i not in lookup or not np.array_equal(np.asarray(r["xyz_bng_odn"],float),p[lookup[i]]):
            raise ValueError("Context or review does not match exact measured point")
        return lookup[i]
    context_by=defaultdict(list)
    for row in contexts:
        j=match(row)
        if row["kind"] not in CONTEXT_KINDS or row["role"] not in ROLES or not row["feature_id"] or not row["source_sha256"] or not row["lineage"]:
            raise ValueError("Invalid context identity")
        context_date=date.fromisoformat(row["date"])
        context_by[j].append({**row,"same_survey_lineage":row["lineage"]==source["lineage"],
            "days_from_survey":(context_date-epoch).days,"geometry_authority":False})
    reviewed={}
    for row in reviews:
        j=match(row)
        if j in reviewed or row.get("reviewed") is not True or row["role"] not in ROLES or not row["feature_id"]:
            raise ValueError("Invalid or duplicate point review")
        reviewed[j]=row
    cells=np.floor(np.column_stack([p[:,0]-c,p[:,2]-offset,f-p[:,1]]))
    inside=(cells[:,0]>=0)&(cells[:,0]<w)&(cells[:,2]>=0)&(cells[:,2]<h)&(cells[:,1]>=-64)&(cells[:,1]<=319)
    grouped=defaultdict(list)
    for j in np.flatnonzero(inside):grouped[tuple(map(int,cells[j]))].append(int(j))
    protected={tuple(v) for v in protected}
    proposals=[];observations=[];records=[]
    for cell,indices in sorted(grouped.items()):
        labels={(reviewed[j]["feature_id"],reviewed[j]["role"]) for j in indices if j in reviewed}
        hints={(r["feature_id"],r["role"]) for j in indices for r in context_by[j]}
        pending=sum(j not in reviewed for j in indices)
        if cell in protected:status="protected"
        elif len(labels)>1:status="mixed_reviewed_roles"
        elif not labels:status="unreviewed_measurement"
        elif pending:status="mixed_review_status"
        elif hints-labels:status="context_conflict_review_required"
        else:
            status="direct_review_candidate"
            feature,role=next(iter(labels));ident=":".join(map(str,cell))
            proposals.append({"id":ident,"xyz":list(cell),"feature_id":feature,"geometry_kind":"lidar_return"})
            observations.append({"xyz":list(cell),"feature_id":feature,"source_id":"survey","state":"occupied","kind":"lidar_return","reviewed":True})
        records.append({"xyz":list(cell),"status":status,"original_source_indices":[int(ids[j]) for j in indices],
                        "reviewed_roles":[list(v) for v in sorted(labels)],"context_roles":[list(v) for v in sorted(hints)],
                        "unknown_returns":pending,"context_lineages":sorted({r["lineage"] for j in indices for r in context_by[j]}),
                        "context_observations":[r for j in indices for r in context_by[j]]})
    audit=audit_geometry(proposals,observations,{"survey":source},protected=[list(v) for v in protected])
    return {"input_returns":len(p),"outside_grid_returns":int((~inside).sum()),"observed_voxels":len(records),
            "counts":dict(Counter(r["status"] for r in records)),"records":records,"strict_gate":audit,
            "source":source,"grid":grid,"inferred_points":0,"accepted_production_voxels":0,"native_blocks_changed":0,
            "limitations":["All occupied cells contain actual original returns; occupancy alone does not prove a semantic role.",
                           "Contextual evidence never creates cells or votes a point into a reviewed role.",
                           "Different epochs and shared lineage are reported, not treated as independent confirmations.",
                           "No free space inferred from missing returns. Current as-built status requires external validation."]}

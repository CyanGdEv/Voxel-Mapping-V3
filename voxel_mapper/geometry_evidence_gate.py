"""Conservative per-voxel evidence gate for new physical reconstruction.

The caller supplies independently registered, reviewed source observations.
This module checks support, not the truth of the supplied survey or its labels.
"""
from collections import Counter,defaultdict
import math
from pathlib import Path
from voxel_mapper.public_evidence import sha

DIRECT_KINDS=frozenset(("lidar_return","surveyed_surface","registered_mesh_surface","registered_multiview_surface"))
def xyz(value):
    if len(value)!=3 or any(type(v) is not int for v in value):
        raise ValueError("Expected integer world voxel")
    if not -64<=value[1]<=319:raise ValueError("Voxel outside Bedrock vertical range")
    return tuple(value)

def verified_sources(sources,root):
    """Require exact bytes, dated source identity and bounded registration error."""
    result={}
    for s in sources:
        ident=s["id"]
        if ident in result or not ident:raise ValueError("Duplicate or empty source identity")
        err=float(s["registration_rmse_m"])
        if not math.isfinite(err) or not 0<=err<=.5:raise ValueError("Source registration outside tolerance")
        if not s.get("observation_date") or not s.get("crs") or not s.get("vertical_datum"):
            raise ValueError("Missing source date or coordinate reference")
        path=(Path(root)/s["file"]).resolve()
        if not path.is_relative_to(Path(root).resolve()) or not path.is_file() or sha(path)!=s["sha256"]:
            raise ValueError("Source identity mismatch")
        result[ident]=s
    return result

def audit_geometry(proposals,observations,sources,*,protected=()):
    """Allow exact direct support only. Never bridge gaps or invent occupied cells.

    A source that observes free space contradicts an occupied observation.
    One observation cannot be reassigned to another feature.
    Accepted output is eligible for downstream review, not a native patch.
    """
    evidence=defaultdict(list)
    for row in observations:
        p=xyz(row["xyz"])
        if row["source_id"] not in sources:raise ValueError("Unknown source")
        if row["state"] not in ("occupied","free"):raise ValueError("Unknown observation state")
        evidence[p].append(row)
    seen=set();protected={xyz(p) for p in protected};results=[]
    for row in proposals:
        ident=row["id"];p=xyz(row["xyz"])
        if ident in seen:raise ValueError("Duplicate proposal")
        seen.add(ident)
        feature=row["feature_id"]
        matching=[o for o in evidence[p] if o["feature_id"]==feature and o["state"]=="occupied" and o["kind"] in DIRECT_KINDS and o.get("reviewed") is True]
        conflicts=[o for o in evidence[p] if o.get("reviewed") is True and (o["state"]=="free" or (o["state"]=="occupied" and o["feature_id"]!=feature))]
        if p in protected:status="protected"
        elif row.get("geometry_kind") not in DIRECT_KINDS:status="inferred_geometry_withheld"
        elif conflicts:status="conflicting_evidence"
        elif not matching:status="missing_direct_evidence"
        else:status="directly_supported_review_candidate"
        results.append({"id":ident,"feature_id":feature,"xyz":list(p),"status":status,
                        "supporting_source_ids":sorted({o["source_id"] for o in matching})})
    return {"counts":dict(Counter(r["status"] for r in results)),"proposals":results,
            "native_placement_performed":False,
            "limitations":["Source observations and registration metrics are supplied by the upstream evidence process.",
                           "Exact voxel support is necessary but does not establish full object or survey accuracy.",
                           "No unsupported interpolation, procedural template, or missing geometry is placed."]}

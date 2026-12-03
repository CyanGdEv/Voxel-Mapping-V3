"""Reapply existing explicit user area corrections without extending their scope."""
import json
from pathlib import Path
import numpy as np
from shapely.geometry import shape,box
from voxel_mapper.public_evidence import sha
from voxel_mapper.material_training_policy import active_policy

def correction_mask(areas,cells,paths,polygons,settings,correction):
    mask=np.zeros_like(paths)
    if settings.get("park")!="alton-towers":return mask,{"status":"not_applicable"}
    envelope=box(*correction["gardens_envelope_bng"]);route_ids=set(correction["weathered_route_toids"])
    count=0;routes=0;excluded=0
    for i,f in enumerate(areas,1):
        p=f["properties"];term=str(p.get("DescriptiveTerm","")).lower()
        if any(t in term for t in ("bridge","tunnel","steps","stair","roofed")):continue
        g=shape(f["geometry"])
        if not g.is_valid or g.is_empty or g.geom_type not in ("Polygon","MultiPolygon"):continue
        route=p.get("TOID") in route_ids
        is_path="path" in str(p.get("DescriptiveGroup","")).lower()
        # Envelope is an operational limit, not a surveyed Gardens boundary.
        # Only wholly enclosed mapped path polygons qualify; no roads/plazas,
        # no partially intersecting polygons, no extrapolation beyond the area.
        garden=is_path and envelope.covers(g)
        if not (route or garden):
            if is_path and envelope.intersects(g):excluded+=1
            continue
        z,x=cells(g,False);use=paths[z,x]&(polygons[z,x]==i);mask[z[use],x[use]]=True
        count+=int(garden);routes+=int(route)
    return mask,{"status":"evaluated","garden_path_polygons":count,"explicit_route_polygons":routes,"partially_intersecting_paths_excluded":excluded,"scope":"user-designated weathered asphalt; Gardens operational envelope, wholly contained paths and exact reviewed route only"}

def apply(areas,cells,paths,polygons,settings,labels,provenance,distance,blocked):
    policy=active_policy();entry=policy["explicit_material_area_overrides"]
    path=Path(__file__).resolve().parents[1]/entry["config"]
    if sha(path)!=entry["sha256"]:raise ValueError("Explicit material area correction checksum mismatch")
    correction=json.loads(path.read_text())
    if correction["schema"]!="explicit-material-area-overrides-v1" or correction["material"]!="weathered_asphalt":raise ValueError("Unknown explicit correction")
    mask,report=correction_mask(areas,cells,paths,polygons,settings,correction)
    mask&=~blocked
    report.update(newly_assigned_cells=int((mask&(labels==0)).sum()),changed_material_cells=int((mask&(labels!=0)&(labels!=5)).sum()),total_scope_cells=int(mask.sum()),source_sha256=sha(path),independent_material_accuracy_verified=False)
    labels[mask]=5;provenance[mask]=8;distance[mask]=0
    return report

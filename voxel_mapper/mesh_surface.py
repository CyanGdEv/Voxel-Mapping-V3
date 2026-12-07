"""Strict native-coordinate triangular mesh ingestion; surface cells only."""
from collections import Counter,defaultdict
from datetime import date
import math
import numpy as np
from voxel_mapper.ride_segmentation import ROLES

def read_obj(path,*,max_vertices=250000,max_faces=250000):
    """Preserve original XYZ and triangle indices; reject implicit triangulation."""
    if path.stat().st_size>100000000:raise ValueError("Mesh byte budget exceeded")
    vertices=[];faces=[]
    with path.open(encoding="utf-8") as f:
        for line in f:
            fields=line.split("#",1)[0].split()
            if not fields:continue
            kind=fields[0]
            if kind=="v":
                if len(fields)!=4:raise ValueError("Exactly three coordinates required per vertex")
                vertices.append([float(x) for x in fields[1:]])
                if len(vertices)>max_vertices:raise ValueError("Vertex budget exceeded")
            elif kind=="f":
                if len(fields)!=4:raise ValueError("Triangular source faces required; no automatic triangulation")
                ids=[int(x.split("/")[0])-1 for x in fields[1:]]
                if min(ids)<0 or max(ids)>=len(vertices) or len(set(ids))!=3:
                    raise ValueError("Invalid or forward source vertex index")
                faces.append(ids)
                if len(faces)>max_faces:raise ValueError("Face budget exceeded")
            elif kind not in ("vt","vn","o","g","s","mtllib","usemtl"):
                raise ValueError("Unsupported OBJ geometry statement: "+kind)
    v=np.asarray(vertices,float);t=np.asarray(faces,np.int64)
    if not len(v) or not len(t) or not np.isfinite(v).all():raise ValueError("Finite triangular mesh required")
    return v,t

def check_registration(vertices,controls,*,tolerance=.5):
    """Replay independently supplied BNG/ODN vertex checks without moving mesh."""
    if not 0<tolerance<=.5 or not 4<=len(controls)<=10000:raise ValueError("At least four bounded checkpoints required")
    ids=[];targets=[]
    for r in controls:
        i=r["vertex_index"]
        if type(i) is not int or not 0<=i<len(vertices) or i in ids:raise ValueError("Distinct source vertex checkpoints required")
        ids.append(i);targets.append(r["xyz_bng_odn"])
    q=np.asarray(targets,float);p=vertices[ids]
    if q.shape!=p.shape or not np.isfinite(q).all() or len(np.unique(q,axis=0))!=len(q):
        raise ValueError("Distinct finite survey checkpoints required")
    extent=np.ptp(vertices,axis=0);spread=np.ptp(p,axis=0)
    meaningful=extent>1
    if np.linalg.matrix_rank(p-p.mean(0),tol=1e-5)<2 or (meaningful.any() and np.any(spread[meaningful]<.5*extent[meaningful])):
        raise ValueError("Insufficient checkpoint extent")
    errors=np.linalg.norm(p-q,axis=1);rmse=float(np.sqrt(np.mean(errors**2)))
    if errors.max()>tolerance or rmse>tolerance/2:raise ValueError("Mesh registration checkpoints failed")
    return {"checkpoint_count":len(ids),"rmse_m":rmse,"max_error_m":float(errors.max()),"transform_applied":False}

def clip(poly,axis,limit,keep_above):
    """Clip one polygon to one closed half-space without constructing new surfaces."""
    if len(poly)==0:return poly
    out=[]
    def inside(p):return p[axis]>=limit if keep_above else p[axis]<=limit
    for a,b in zip(poly,np.roll(poly,-1,axis=0)):
        ia,ib=inside(a),inside(b)
        if ia:out.append(a)
        if ia!=ib:
            t=(limit-a[axis])/(b[axis]-a[axis]);p=a+t*(b-a);p[axis]=limit;out.append(p)
    return np.asarray(out,float).reshape(-1,3)

def surface_area(poly):
    if len(poly)<3:return 0.
    return float(np.linalg.norm(np.cross(poly[1:-1]-poly[0],poly[2:]-poly[0]),axis=1).sum()/2)

def voxelize(vertices,faces,grid,*,max_tests=3000000,max_cells=500000):
    """Positive-area triangle/cell overlap, never fill enclosed volumes.

    A face exactly on an integer coordinate plane belongs to the floor-index
    side of that plane. Mere edge/vertex contact does not add a neighbouring cell.
    """
    v=np.asarray(vertices,float);faces=np.asarray(faces)
    if v.ndim!=2 or v.shape[1]!=3 or not np.isfinite(v).all() or faces.ndim!=2 or faces.shape[1]!=3 or faces.dtype.kind not in "iu" or not len(faces) or faces.min()<0 or faces.max()>=len(v):
        raise ValueError("Valid triangle mesh required")
    h,w=grid["shape"];a,b,c,d,e,f=grid["transform"];off=float(grid["vertical_offset_m"])
    if type(h) is not int or type(w) is not int or min(h,w)<=0 or (a,b,d,e)!=(1,0,0,-1) or not np.isfinite([c,f,off]).all():
        raise ValueError("Native one-metre grid required")
    local=np.column_stack([v[:,0]-c,v[:,2]-off,f-v[:,1]])
    if not np.isfinite(local).all() or np.max(np.abs(local))>1000000:raise ValueError("Mesh outside bounded local frame")
    cells=defaultdict(list);degenerate=0;outside=0;tests=0;partial=0
    for i,idx in enumerate(faces):
        tri=local[idx]
        if surface_area(tri)<=1e-10:degenerate+=1;continue
        lower=np.floor(tri.min(0)).astype(int);upper=np.floor(tri.max(0)).astype(int)
        lo=np.maximum(lower,[0,-64,0]);hi=np.minimum(upper,[w-1,319,h-1])
        if np.any(lo>hi):outside+=1;continue
        if np.any(lo!=lower) or np.any(hi!=upper):partial+=1
        tests+=math.prod(int(x) for x in hi-lo+1)
        if tests>max_tests:raise ValueError("Triangle-cell intersection budget exceeded; tile source mesh")
        for x in range(lo[0],hi[0]+1):
            for y in range(lo[1],hi[1]+1):
                for z in range(lo[2],hi[2]+1):
                    cell=(int(x),int(y),int(z));poly=tri
                    for axis,value in enumerate(cell):
                        poly=clip(poly,axis,value,True);poly=clip(poly,axis,value+1,False)
                        if len(poly)<3:break
                    if surface_area(poly)>1e-10:
                        cells[cell].append(i)
                        if len(cells)>max_cells:raise ValueError("Surface cell budget exceeded")
    return cells,{"triangle_count":len(faces),"degenerate_triangles":degenerate,"outside_triangles":outside,
                  "partially_clipped_triangles":partial,"triangle_cell_tests":tests,"surface_voxels":len(cells),
                  "solid_fill_voxels":0,"inferred_faces":0}

def audit_surface(vertices,faces,grid,source,checks,review=(),*,measured_cells=(),protected=()):
    if source.get("crs")!="EPSG:27700" or source.get("vertical_datum")!="ODN" or source.get("axis_order")!=["easting","northing","ODN_height"] or source.get("units")!="m" or source.get("geometry_kind") not in ("surveyed_mesh","photogrammetry_mesh"):
        raise ValueError("Explicit native metric surveyed mesh source required")
    date.fromisoformat(source["observation_date"])
    if not source.get("lineage") or not source.get("sha256"):raise ValueError("Source lineage required")
    reg=check_registration(vertices,checks)
    cells,stats=voxelize(vertices,faces,grid)
    labels={}
    for r in review:
        i=r["face_index"]
        if type(i) is not int or not 0<=i<len(faces) or i in labels or r.get("reviewed") is not True or r.get("role") not in ROLES or not r.get("feature_id"):
            raise ValueError("Distinct reviewed face identities required")
        labels[i]=(r["feature_id"],r["role"])
    measured={tuple(p) for p in measured_cells};protected={tuple(p) for p in protected}
    rows=[]
    for p,ids in sorted(cells.items()):
        known={labels[i] for i in ids if i in labels}
        if p in protected:status="protected"
        elif len(known)>1:status="mixed_reviewed_faces"
        elif any(i not in labels for i in ids):status="unreviewed_surface"
        elif p not in measured:status="documented_surface_without_measured_overlap"
        else:status="reviewed_surface_with_measured_overlap"
        rows.append({"xyz":list(p),"original_face_indices":ids,"reviewed_roles":[list(k) for k in sorted(known)],
                     "measured_cell_overlap":p in measured,"status":status,"placement_eligible":False})
    return {"registration":reg,"source":source,"grid":grid,"statistics":stats,
            "counts":dict(Counter(r["status"] for r in rows)),"records":rows,
            "native_blocks_changed":0,"accepted_production_voxels":0,
            "limitations":["A source triangle may itself be interpolated or inaccurate; checkpoint fit does not certify every face.",
                           "Voxelisation intersects supplied surfaces only; no automatic triangulation, hole repair or interior filling.",
                           "Measured-cell overlap is spatial context, not independent semantic or epoch confirmation."]}

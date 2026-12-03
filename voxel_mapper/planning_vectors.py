"""Extract original planning drawing vectors and register reviewed plan regions.

Drawing vectors and text are documentary evidence, never as-built geometry.
PDF page coordinates use points, top-left origin, unrotated page coordinates.
"""
import hashlib
import json
import math
import re
import numpy as np

SCALE=re.compile(r"(?<![\d:])1\s*:\s*(\d{1,5})(?![\d:])")
DIMENSION=re.compile(r"(?<![\w.])([0-9]+(?:[.,][0-9]+)?)\s*(mm|cm|m)\b",re.I)
def digest(record):
    return hashlib.sha256(json.dumps(record,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def inventory(path,*,max_pages=80,max_vectors=300000):
    import pymupdf
    from voxel_mapper.public_evidence import sha
    source=sha(path);pages=[];total=0
    with pymupdf.open(path) as pdf:
        if not pdf.is_pdf or pdf.needs_pass or not 1<=len(pdf)<=max_pages:raise ValueError("Bounded readable PDF required")
        for page in pdf:
            # PyMuPDF extraction methods use unrotated coordinates.
            box=page.rect*page.derotation_matrix
            text=page.get_text("words")
            words=[{"text":w[4],"bbox_pt":[float(v) for v in w[:4]],"block":w[5],"line":w[6]} for w in text]
            if len(words)>100000:raise ValueError("Page text budget exceeded")
            lines={}
            for word in words:lines.setdefault((word["block"],word["line"]),[]).append(word["text"])
            hints=[]
            for line,parts in sorted(lines.items()):
                value=" ".join(parts)
                for m in SCALE.finditer(value):
                    den=int(m.group(1))
                    if 1<=den<=10000:hints.append({"kind":"scale_ratio","denominator":den,"text":value,"block":line[0],"line":line[1]})
                for m in DIMENSION.finditer(value):
                    factor={"mm":.001,"cm":.01,"m":1}[m.group(2).lower()]
                    number=float(m.group(1).replace(",","."))
                    hints.append({"kind":"explicit_unit_dimension","metres":number*factor,"text":value,"block":line[0],"line":line[1]})
            vectors=[]
            for drawing in page.get_drawings():
                total+=len(drawing["items"])
                if total>max_vectors:raise ValueError("Drawing vector budget exceeded")
                # Preserve straight line endpoints exactly. Curves, rectangles
                # and quadrilaterals are kept as original primitives, not
                # silently converted into inferred structural polygons.
                for item in drawing["items"]:
                    kind=item[0]
                    if kind=="l":coords=[[float(p.x),float(p.y)] for p in item[1:]]
                    elif kind=="c":coords=[[float(p.x),float(p.y)] for p in item[1:]]
                    elif kind=="re":coords=[list(map(float,item[1])),int(item[2])]
                    elif kind=="qu":
                        q=item[1];coords=[[float(p.x),float(p.y)] for p in (q.ul,q.ur,q.ll,q.lr)]
                    else:continue
                    record={"source_sha256":source,"page":page.number,"ordinal":len(vectors),"primitive":kind,"coordinates_pt":coords,
                            "stroke_rgb":list(drawing["color"]) if drawing.get("color") is not None else None,
                            "stroke_width_pt":drawing.get("width"),"drawing_sequence":drawing.get("seqno"),
                            "status":"unclassified_document_vector"}
                    record["id"]=digest(record);vectors.append(record)
            pages.append({"page":page.number,"rotation_deg":page.rotation,"unrotated_bounds_pt":list(map(float,box)),
                          "vector_count":len(vectors),"vectors":vectors,"words":words,"dimension_and_scale_hints":hints,
                          "raster_images":len(page.get_images(full=True)),"requires_visual_review":True})
    return {"source_sha256":source,"page_count":len(pages),"pages":pages,"vector_count":sum(p["vector_count"] for p in pages),
            "training_eligible":False,"native_blocks_changed":0,
            "limitations":["Vectors may be labels, dimensions, hatching, borders, proposed or existing features.",
                           "Text hints are unverified and may refer to different viewports.",
                           "No OCR, raster tracing, inferred curves or as-built geometry."]}

def register_plan(fit,check,region,scale_denominator,*,tolerance=.5):
    """Fit orientation-preserving similarity after flipping PDF Y to north-up.

    Controls are [page_x_pt,page_y_pt,easting,northing]. All independent
    check controls must pass; no RANSAC rejection of difficult checkpoints.
    """
    if not 0<tolerance<=.5 or type(scale_denominator) is not int or not 1<=scale_denominator<=10000:
        raise ValueError("Bounded tolerance and explicitly selected scale required")
    x0,y0,x1,y1=map(float,region)
    if not all(map(math.isfinite,(x0,y0,x1,y1))) or not x0<x1 or not y0<y1:raise ValueError("Invalid drawing region")
    def read(rows,minimum):
        a=np.asarray(rows,float)
        if a.ndim!=2 or a.shape[1]!=4 or len(a)<minimum or len(a)>1000 or not np.isfinite(a).all():
            raise ValueError("Distinct finite controls required")
        if len(np.unique(a[:,:2],axis=0))!=len(a) or len(np.unique(a[:,2:],axis=0))!=len(a):raise ValueError("Duplicate controls")
        if np.any((a[:,0]<x0)|(a[:,0]>x1)|(a[:,1]<y0)|(a[:,1]>y1)):raise ValueError("Control outside region")
        return a
    a=read(fit,4);b=read(check,3)
    if np.min(np.linalg.norm(a[:,None,:2]-b[None,:,:2],axis=2))<1 or np.min(np.linalg.norm(a[:,None,2:]-b[None,:,2:],axis=2))<.25:
        raise ValueError("Independent checkpoint locations required")
    from shapely.geometry import MultiPoint
    hull=MultiPoint(a[:,:2]).convex_hull
    if hull.area<.30*(x1-x0)*(y1-y0):raise ValueError("Insufficient spatial control extent")
    p=a[:,:2]*[1,-1];q=a[:,2:];pc=p-p.mean(0);qc=q-q.mean(0)
    u,s,v=np.linalg.svd(pc.T@qc)
    r=u@v
    if np.linalg.det(r)<=0:raise ValueError("Reflected drawing")
    scale=float(s.sum()/np.sum(pc*pc))
    expected=scale_denominator*.0254/72
    if abs(scale/expected-1)>.02:raise ValueError("Fitted scale differs from reviewed printed scale")
    offset=q.mean(0)-scale*p.mean(0)@r
    matrix=np.diag([1,-1])@r*scale
    def errors(a):return np.linalg.norm(a[:,:2]@matrix+offset-a[:,2:],axis=1)
    fe,ce=errors(a),errors(b)
    if fe.max()>tolerance or ce.max()>tolerance or np.sqrt(np.mean(ce**2))>tolerance/2:
        raise ValueError("Independent registration checkpoints failed")
    return {"matrix":matrix.tolist(),"offset":offset.tolist(),"fit_rmse_m":float(np.sqrt(np.mean(fe**2))),
            "check_rmse_m":float(np.sqrt(np.mean(ce**2))),"check_max_m":float(ce.max()),
            "metres_per_point":scale,"region_pt":list(region),"control_hull_pt":list(map(list,hull.exterior.coords)),
            "status":"registered_document_candidate","crs":"EPSG:27700"}

def register_lines(page,registration,reviewed_ids):
    """Only explicitly identified lines entirely inside fitted control hull."""
    from shapely.geometry import Polygon,LineString
    known={v["id"]:v for v in page["vectors"]}
    if len(reviewed_ids)!=len(set(reviewed_ids)) or not set(reviewed_ids)<=set(known):raise ValueError("Unknown or duplicate reviewed vector")
    matrix=np.asarray(registration["matrix"]);offset=np.asarray(registration["offset"]);hull=Polygon(registration["control_hull_pt"])
    output=[]
    for ident in sorted(reviewed_ids):
        row=known[ident]
        if row["primitive"]!="l":continue
        line=LineString(row["coordinates_pt"])
        if line.length==0 or not hull.covers(line):continue
        xy=np.asarray(row["coordinates_pt"])@matrix+offset
        output.append({"type":"Feature","geometry":{"type":"LineString","coordinates":xy.tolist()},
                       "properties":{"vector_id":ident,"page":page["page"],"source_sha256":row["source_sha256"],
                                     "geometry_role":"registered_document_line","as_built_verified":False,"placement_eligible":False}})
    return output

"""Evidence-scoped road paint and parking layout, without changing surface geometry."""
import json,math
from collections import Counter
import numpy as np
from shapely.geometry import LineString,Polygon,Point,box,shape,mapping
from shapely.ops import polygonize,unary_union
from shapely.strtree import STRtree
from voxel_mapper.public_evidence import sha
ROAD_CLASSES={"motorway","trunk","primary","secondary","tertiary","unclassified","residential","living_street","road","service","motorway_link","trunk_link","primary_link","secondary_link","tertiary_link"}
MAJOR={"motorway","trunk","primary","secondary","tertiary"}
MARKS={1:"inferred_lane_divider",2:"mapped_zebra_candidate",3:"mapped_bay_outline",4:"inferred_parking_bay",5:"mapped_stop_candidate",6:"mapped_give_way_candidate",7:"reviewed_white_paint",8:"reviewed_yellow_paint"}
UNSEALED={"grass","ground","dirt","gravel","fine_gravel","sand","mud","unpaved","compacted","grass_paver","artificial_turf"}
UNSEALED_PALETTES={7,14,15,16,19,30}
def tags(e):return {t.attrib["k"]:t.attrib["v"] for t in e.findall("tag")}
def surface(t):
    return t.get("bridge") in (None,"no") and t.get("tunnel") in (None,"no") and t.get("layer","0")=="0" and t.get("indoor")!="yes" and t.get("level","0")=="0"
def acquire_osm(root,nodes,project,bounds,source):
    """Reuse the already acquired OSM extract, including complete parking relations."""
    extent=box(*bounds);ways={w.attrib["id"]:w for w in root.findall("way")};out=[];missing=0
    def coords(w):
        refs=[n.attrib["ref"] for n in w.findall("nd")]
        return [project(*nodes[n]) for n in refs] if len(refs)>=2 and all(n in nodes for n in refs) else None
    def add(ident,t,g,kind):
        if g is None or not g.is_valid or g.is_empty:return
        g=g.intersection(extent)
        if g.is_empty or g.geom_type not in ("LineString","MultiLineString","Polygon","MultiPolygon","Point"):return
        out.append({"type":"Feature","id":ident,"geometry":mapping(g),"properties":{**t,"transport_kind":kind}})
    for wid,w in ways.items():
        t=tags(w);h=t.get("highway");a=t.get("amenity")
        if h not in ROAD_CLASSES and a not in ("parking","parking_space") and h not in ("crossing","street_lamp") and t.get("footway")!="crossing" and t.get("barrier")!="bollard":continue
        c=coords(w)
        if c is None:missing+=1;continue
        if a in ("parking","parking_space") and len(c)>=4 and c[0]==c[-1]:
            add("way/"+wid,t,Polygon(c),"parking" if a=="parking" else "bay")
        elif h in ROAD_CLASSES and t.get("area")!="yes":
            add("way/"+wid,t,LineString(c),"aisle" if t.get("service")=="parking_aisle" else "road")
        elif t.get("footway")=="crossing":
            add("way/"+wid,t,LineString(c),"crossing_line")
    for rel in root.findall("relation"):
        t=tags(rel);a=t.get("amenity")
        if a not in ("parking","parking_space") or t.get("type")!="multipolygon":continue
        rings={"outer":[],"inner":[]};complete=True
        for m in rel.findall("member"):
            role=m.attrib.get("role","")
            if role not in rings or m.attrib.get("type")!="way":complete=False;break
            w=ways.get(m.attrib["ref"]);c=coords(w) if w is not None else None
            if c is None:complete=False;break
            rings[role].append(LineString(c))
        if not complete or not rings["outer"]:missing+=1;continue
        outer=list(polygonize(unary_union(rings["outer"])));inner=list(polygonize(unary_union(rings["inner"]))) if rings["inner"] else []
        if not outer or (rings["inner"] and not inner):missing+=1;continue
        g=unary_union(outer)
        if inner:g=g.difference(unary_union(inner))
        add("relation/"+rel.attrib["id"],t,g,"parking" if a=="parking" else "bay")
    for n in root.findall("node"):
        t=tags(n);h=t.get("highway")
        if h not in ("crossing","stop","give_way","street_lamp","traffic_signals") and t.get("barrier")!="bollard":continue
        add("node/"+n.attrib["id"],t,Point(project(*nodes[n.attrib["id"]])),"control")
    dest=source/"transport";dest.mkdir(exist_ok=True);p=dest/"osm.geojson"
    p.write_text(json.dumps({"type":"FeatureCollection","features":out}))
    (dest/"receipt.json").write_text(json.dumps({"status":"available","sha256":sha(p),"features":len(out),"missing_members":missing,"licence":"ODbL-1.0","bounds_bng":list(bounds)}))
    return out

def load(source):
    root=source/"transport";p=root/"osm.geojson";r=root/"receipt.json"
    if not p.exists() or not r.exists():return [],{"status":"not_acquired"}
    receipt=json.loads(r.read_text())
    if receipt.get("status")!="available" or receipt.get("sha256")!=sha(p):raise ValueError("Transport evidence checksum mismatch")
    return json.loads(p.read_text())["features"],receipt

def lines(g):
    return list(g.geoms) if g.geom_type=="MultiLineString" else [g] if g.geom_type=="LineString" else []
def polygons(g):
    return list(g.geoms) if g.geom_type=="MultiPolygon" else [g] if g.geom_type=="Polygon" else []
def positive_lanes(t):
    try:return max(0,min(12,int(t.get("lanes","0"))))
    except (ValueError,TypeError):return 0
def local_direction(line,d):
    a=line.interpolate(max(0,d-1));b=line.interpolate(min(line.length,d+1))
    dx,dy=b.x-a.x,b.y-a.y;l=math.hypot(dx,dy)
    return (dx/l,dy/l) if l>.001 else None

def build(features,tf,ground,paths,roads,protected,material_labels,*,mode="standard",reviewed=(),ngd=None):
    """Paint a distinct overlay only on existing eligible top-surface cells.
    Mapped control/space locations are not measured paint geometry. Inferred
    bays use 3m x 5m voxel stalls, leaving a six-metre aisle, no synthetic roads.
    """
    if mode not in ("basic","standard","advanced"):raise ValueError("Unknown transport detail mode")
    paint=np.zeros(paths.shape,np.uint8);h,w=paths.shape;inv=~tf
    eligible=paths&~protected&~np.isin(material_labels,list(UNSEALED_PALETTES))
    road=eligible&roads
    report={"mode":mode,"features":dict(Counter(f["properties"].get("transport_kind") for f in features)),"per_feature":[],"measured_paint_accuracy_verified":False}
    if mode=="basic":return paint,{**report,"marking_cells":0,"counts":{}}
    def cell(x,y):
        a,b=inv*(x,y);return int(math.floor(b)),int(math.floor(a))
    def ok(p,mask):
        z,x=p;return 0<=z<h and 0<=x<w and bool(mask[z,x])
    def write(points,code,mask):
        good={p for p in points if ok(p,mask)}
        for z,x in good:
            if paint[z,x]==0 or code in (2,3,5,6,7,8):paint[z,x]=code
        return len(good)
    def trace(a,b):
        length=math.dist(a,b);n=max(1,int(math.ceil(length*3)))
        return {cell(a[0]+(b[0]-a[0])*i/n,a[1]+(b[1]-a[1])*i/n) for i in range(n+1)}
    def flat(pts):
        return bool(pts) and max(int(ground[p]) for p in pts)-min(int(ground[p]) for p in pts)<=1
    items=[(f,shape(f["geometry"])) for f in features if f.get("geometry")]
    items=[(f,g) for f,g in items if g.is_valid and not g.is_empty and surface(f["properties"])]
    roadways=[(f,l) for f,g in items if f["properties"].get("transport_kind")=="road" for l in lines(g)]
    aisles=[l for f,g in items if f["properties"].get("transport_kind")=="aisle" for l in lines(g)]
    all_lines=[l for f,l in roadways]+aisles
    tree=STRtree(all_lines) if all_lines else None
    junctions=[]
    if tree is not None:
        for i,line in enumerate(all_lines):
            for j in tree.query(line):
                if int(j)<=i:continue
                inter=line.intersection(all_lines[int(j)])
                if inter.geom_type=="Point":
                    # Do not erase a continued two-way line at a plain shared endpoint.
                    a=line.project(inter);b=all_lines[int(j)].project(inter)
                    da=local_direction(line,a);db=local_direction(all_lines[int(j)],b)
                    end_a=min(a,line.length-a)<.25;end_b=min(b,all_lines[int(j)].length-b)<.25
                    if end_a and end_b and da and db and abs(da[0]*db[0]+da[1]*db[1])>.94:continue
                    junctions.append(inter)
                elif inter.geom_type=="MultiPoint":junctions.extend(inter.geoms)
    jt=STRtree(junctions) if junctions else None
    for f,line in roadways:
        t=f["properties"];kind=t.get("highway");lanes=positive_lanes(t)
        if t.get("lane_markings")=="no" or t.get("surface") in UNSEALED or t.get("oneway") in ("yes","1","true","-1") or t.get("junction")=="roundabout":continue
        if lanes<2 and not (lanes==0 and kind in MAJOR):continue
        if kind=="service" and t.get("lane_markings")!="yes":continue
        if line.length<8:continue
        pts=set()
        for d in np.arange(2.,line.length-2.,.5):
            if d%9>=3:continue
            q=line.interpolate(float(d));p=cell(q.x,q.y);u=local_direction(line,float(d))
            if u is None or not ok(p,road):continue
            if jt is not None and len(jt.query(q.buffer(5),predicate="intersects")):continue
            nx,ny=-u[1],u[0]
            if not all(ok(cell(q.x+nx*k,q.y+ny*k),road) for k in (-1.5,1.5)):continue
            pts.add(p)
        n=write(pts,1,road)
        if n:report["per_feature"].append({"id":f["id"],"kind":"inferred_lane_divider","cells":n})
    # Marked crossing nodes only, projected to a nearby vehicular road.
    rt=STRtree([l for f,l in roadways]) if roadways else None
    for f,g in items:
        t=f["properties"];k=t.get("transport_kind")
        if k not in ("control","crossing_line") or rt is None:continue
        zebra=t.get("crossing") in ("zebra","marked") and (t.get("crossing:markings")=="zebra" or t.get("crossing")=="zebra")
        stop=t.get("highway")=="stop" and t.get("direction") in ("forward","backward")
        give=t.get("highway")=="give_way" and t.get("direction") in ("forward","backward")
        if not zebra and not (mode=="advanced" and (stop or give)):continue
        q=g if g.geom_type=="Point" else g.interpolate(.5,normalized=True)
        i=int(rt.nearest(q));rf,l=roadways[i];d=l.project(q);c=l.interpolate(d);u=local_direction(l,d)
        if c.distance(q)>2 or u is None or not ok(cell(c.x,c.y),road):continue
        # Stop/give-way require an actual nearby junction and known left-hand approach.
        if not zebra and (jt is None or not len(jt.query(c.buffer(15),predicate="intersects"))):continue
        nx,ny=-u[1],u[0];side_range={}
        for sign in (-1,1):
            vals=[]
            for v in np.arange(.5,8.,.5):
                p=cell(c.x+sign*v*nx,c.y+sign*v*ny)
                if not ok(p,road):break
                vals.append(sign*v)
            side_range[sign]=vals
        if min(map(len,side_range.values()))<2:continue
        across=sorted(side_range[-1]+[0.]+side_range[1]);pts=set()
        if zebra:
            for v in across:
                if math.floor(v)%2:continue
                for along in (-1.,0.,1.):
                    pts.add(cell(c.x+v*nx+along*u[0],c.y+v*ny+along*u[1]))
            code=2
        else:
            side=1 if t["direction"]=="forward" else -1
            for v in side_range[side]:
                if give and math.floor(abs(v))%2:continue
                pts.add(cell(c.x+v*nx,c.y+v*ny))
            code=5 if stop else 6
        n=write(pts,code,road)
        if n:report["per_feature"].append({"id":f["id"],"kind":MARKS[code],"cells":n})
    # Explicit individual parking spaces first. No assumed bays for grass lots.
    lots=[(f,p) for f,g in items if f["properties"].get("transport_kind")=="parking" and f["properties"].get("parking") not in ("underground","multi-storey","rooftop") and f["properties"].get("surface") not in UNSEALED for p in polygons(g)]
    bays=[(f,p) for f,g in items if f["properties"].get("transport_kind")=="bay" for p in polygons(g)]
    bay_tree=STRtree([p for f,p in bays]) if bays else None
    for f,p in bays:
        if f["properties"].get("surface") in UNSEALED or p.area<4 or p.area>80:continue
        pts=set()
        for a,b in zip(p.exterior.coords[:-1],p.exterior.coords[1:]):pts|=trace(a,b)
        n=write(pts,3,eligible)
        if n:report["per_feature"].append({"id":f["id"],"kind":MARKS[3],"cells":n})
    aisle_tree=STRtree(aisles) if aisles else None
    for f,p in lots:
        if p.area<100 or p.area>1_000_000:continue
        # Require mapped aisle alignment: no arbitrary rows in unstructured lots.
        if aisle_tree is None:continue
        local=[aisles[int(i)].intersection(p) for i in aisle_tree.query(p,predicate="intersects")]
        local=[l for g in local for l in lines(g) if l.length>=10]
        if not local:continue
        # Every known aisle and road is a protected corridor. At this scale
        # nominal 6m clearance is a procedural minimum, not measured width.
        obstacles=unary_union([l.buffer(3) for l in all_lines if l.intersects(p)])
        explicit=unary_union([bays[int(i)][1] for i in bay_tree.query(p,predicate="intersects")]) if bay_tree is not None else Polygon()
        interior=p.buffer(-.5)
        if interior.is_empty:continue
        placed=[];seen=set();n=0
        for l in sorted(local,key=lambda a:-a.length):
            for d in np.arange(1.5,l.length-1.5,3.):
                q=l.interpolate(float(d));u=local_direction(l,float(d))
                if u is None:continue
                for side in (-1,1):
                    nx,ny=-u[1]*side,u[0]*side
                    def point(a,b):return (q.x+u[0]*a+nx*b,q.y+u[1]*a+ny*b)
                    corners=[point(-1.5,3.1),point(1.5,3.1),point(1.5,8.1),point(-1.5,8.1)]
                    stall=Polygon(corners)
                    if not interior.covers(stall) or stall.intersection(obstacles).area>.05 or (not explicit.is_empty and stall.intersects(explicit)):continue
                    # Reject quantized overlaps, terrain steps, grass islands and
                    # partial stalls rather than clipping the stall into a fragment.
                    pts={cell(*point(a,b)) for a in np.arange(-1.25,1.26,.5) for b in np.arange(3.35,8.,.5)}
                    if pts&seen or any(not ok(v,eligible) for v in pts) or not flat(pts):continue
                    outline=trace(corners[0],corners[3])|trace(corners[1],corners[2])|trace(corners[2],corners[3])
                    if any(not ok(v,eligible) for v in outline):continue
                    if any(paint[v] not in (0,4) for v in outline):continue
                    n+=write(outline,4,eligible);seen|=pts;placed.append(stall)
        if n:report["per_feature"].append({"id":f["id"],"kind":MARKS[4],"bays":len(placed),"cells_before_overlap":n})
    # Reviewed paint geometry is the sole exact-location paint class.
    for f in reviewed:
        t=f["properties"]
        if t.get("reviewed_registration") is not True or not t.get("source_url") or not t.get("observed_date") or t.get("colour") not in ("white","yellow"):continue
        g=shape(f["geometry"]);pts=set()
        for l in lines(g):
            for a,b in zip(l.coords[:-1],l.coords[1:]):pts|=trace(a,b)
        for p in polygons(g):
            from rasterio.features import rasterize
            pts.update(zip(*np.where(rasterize([(mapping(p),1)],out_shape=paths.shape,transform=tf,dtype="uint8")>0)))
        write(pts,7 if t["colour"]=="white" else 8,eligible)
    report["counts"]={MARKS[int(k)]:int(n) for k,n in zip(*np.unique(paint[paint!=0],return_counts=True))}
    report["marking_cells"]=int(np.count_nonzero(paint))
    report["ngd_context_counts"]={k:len((ngd or {}).get(k,[])) for k in ("roadlink","streetlight")}
    report["limitations"]=["One-metre full-block surface paint is visually oversized; actual paint width is sub-block.","Parking rows and lane paint are procedural candidates, not surveyed markings.","No invented yellow restrictions, lights, bollards or kerbs; mapped infrastructure retained as context."]
    if np.any((paint!=0)&~eligible):raise ValueError("Transport paint crossed protected geometry")
    return paint,report

def resolve(source,tf,ground,paths,roads,protected,labels,*,mode="standard",ngd=None):
    features,receipt=load(source)
    p=source/"transport"/"reviewed-paint.json";reviewed=[]
    if p.exists():
        data=json.loads(p.read_text())
        if data.get("crs")!="EPSG:27700":raise ValueError("Reviewed paint must use BNG")
        reviewed=data["features"]
    paint,r=build(features,tf,ground,paths,roads,protected,labels,mode=mode,reviewed=reviewed,ngd=ngd)
    r["source"]=receipt
    return paint,r

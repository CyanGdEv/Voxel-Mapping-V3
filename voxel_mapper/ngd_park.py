"""Bounded OS NGD discovery, acquisition and conservative park overlays."""
import json,os,re,threading
from contextlib import nullcontext
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from collections import Counter
import numpy as np
import requests
from shapely.geometry import shape,box,mapping
from voxel_mapper.os_survey import safe_ngd_next_params
from voxel_mapper.public_evidence import sha
BASE="https://api.os.uk/features/ngd/ofa/v1/collections"
ROLES=("structure","structureline","structurepoint","compoundstructure","fieldboundary",
       "land","landpoint","landform","landformline","landformpoint","roadtrackorpath",
       "pathlink","roadlink","water","waterpoint","waterlink","buildingpart","buildingaccesslocation","streetlight")
PAGE_LIMIT=20
STRUCTURE_LINE_PAGE_LIMIT=100
BNG="http://www.opengis.net/def/crs/EPSG/0/27700"
BNG_ODN="http://www.opengis.net/def/crs/EPSG/0/7405"
# OS NGD Water Links carry ODN-referenced vertex heights. Road Links also
# publish heighted geometry where available; asking for 7405 preserves Z
# instead of silently flattening it into a horizontal-only BNG response.
HEIGHTED_ROLES={"waterlink","waterpoint","roadlink"}

def select_collections(entries):
    choices={}
    for entry in entries:
        ident=str(entry.get("id",""))
        m=re.fullmatch(r"[a-z]+-[a-z]+-([a-z]+)-(\d+)",ident)
        if not m or m[1] not in ROLES:continue
        if m[1] not in choices or int(m[2])>choices[m[1]][0]:
            choices[m[1]]=(int(m[2]),ident)
    return {role:v[1] for role,v in choices.items()}

def acquire(source,bounds,*,key=None,get=None,max_pages=PAGE_LIMIT,workers=1,progress=None):
    if not 1<=workers<=4:raise ValueError('NGD workers must be 1..4')
    lock=threading.Lock()
    key=key or os.environ.get("OS_DATA_HUB_API_KEY")
    injected_get=get
    emit=progress or (lambda stage:None)
    def connection():
        return nullcontext(None) if injected_get is not None else requests.Session()
    if not 1<=max_pages<=PAGE_LIMIT:raise ValueError("NGD page budget exceeded")
    root=source/"ngd";root.mkdir(exist_ok=True);root.chmod(0o700)
    report={"bounds_bng":list(bounds),"collections":{},"requests":0,
            "request_limit":1+(len(ROLES)-1)*max_pages+STRUCTURE_LINE_PAGE_LIMIT,"lineage":"Ordnance Survey; shared MasterMap lineage",
            "licence":"Premium OS terms; encrypted private outputs only"}
    def request(url,params,request_get):
        with lock:
            if report['requests']>=report['request_limit']:raise ValueError('NGD request budget exhausted')
            report["requests"]+=1
        try:r=request_get(url,params={**params,"key":key},timeout=(10,45),allow_redirects=False)
        except requests.RequestException:raise ValueError("network_error") from None
        if r.status_code!=200:raise ValueError("HTTP_"+str(r.status_code))
        return r.json()
    try:
        if not key:raise ValueError("missing_credential")
        with connection() as session:
            catalogue=request(BASE,{},injected_get if session is None else session.get)
        choices=select_collections(catalogue["collections"])
        report["catalogue_status"]="available"
    except Exception as exc:
        report["catalogue_status"]=str(exc) if str(exc).startswith("HTTP_") else type(exc).__name__
        choices={}
    extent=box(*bounds)
    def collect_role(role):
        if role not in choices:return role,{'collection':None,'status':'not_listed','features':0}
        emit('ngd_'+role+'_start')
        try:
            with connection() as session:
                return collect_pages(role,injected_get if session is None else session.get)
        finally:
            emit('ngd_'+role+'_end')
    def collect_pages(role,request_get):
        ident=choices.get(role);row={"collection":ident,"status":"not_listed","features":0}
        if not ident:return role,row
        requested_crs=BNG_ODN if role in HEIGHTED_ROLES else BNG
        endpoint=BASE+"/"+ident+"/items";params={"bbox":",".join(map(str,bounds)),"bbox-crs":BNG,"crs":requested_crs,"limit":100}
        seen=set();pages=set();features=[];matched=None;rejected=0
        try:
            complete=False
            page_budget=STRUCTURE_LINE_PAGE_LIMIT if role=="structureline" else max_pages
            for i in range(page_budget):
                token=json.dumps({k:str(v) for k,v in params.items()},sort_keys=True)
                if token in pages:raise ValueError("pagination_loop")
                pages.add(token);data=request(endpoint,params,request_get)
                if data.get("type")!="FeatureCollection":raise ValueError("invalid_feature_collection")
                if isinstance(data.get("numberMatched"),int):
                    if matched is not None and matched!=data["numberMatched"]:raise ValueError("inventory_changed")
                    matched=data["numberMatched"]
                for f in data["features"]:
                    p=f.get("properties",{});fid=str(p.get("osid") or f.get("id") or "")
                    if not fid or fid in seen:raise ValueError("duplicate_or_missing_osid")
                    seen.add(fid)
                    if not f.get("geometry"):rejected+=1;continue
                    g=shape(f["geometry"])
                    if not g.is_valid or g.is_empty:rejected+=1;continue
                    # Native BNG output only; a geographic response cannot be
                    # mistaken for metres or silently transformed.
                    if not g.intersects(extent):
                        if abs(g.bounds[0])<=180 and abs(g.bounds[1])<=90:raise ValueError("unexpected_geographic_crs")
                        rejected+=1;continue
                    clipped=g.intersection(extent)
                    if clipped.is_empty:rejected+=1;continue
                    features.append({"type":"Feature","id":fid,"geometry":mapping(clipped),"properties":p})
                next_link=next((l["href"] for l in data.get("links",[]) if l.get("rel")=="next"),None)
                if not next_link:
                    complete=True;break
                nxt=safe_ngd_next_params(endpoint,next_link)
                # Keep the bounded query and explicit CRS even if the server
                # returns only an offset in its pagination link.
                fixed={"bbox":",".join(map(str,bounds)),"bbox-crs":BNG,"crs":requested_crs,"limit":"100"}
                if any(k in nxt and str(nxt[k])!=v for k,v in fixed.items()):
                    raise ValueError("pagination_query_changed")
                params={**nxt,**fixed}
            row.update(returned=len(seen),rejected=rejected,number_matched=matched,requested_crs=requested_crs,
                       height_datum="ODN" if requested_crs==BNG_ODN else None,
                       z_vertex_count=sum(_z_vertices(f.get("geometry")) for f in features))
            if not complete or (matched is not None and len(seen)!=matched):
                row["status"]="incomplete";return role,row
            path=root/(role+".geojson")
            # No links or request URLs are retained in private data payloads.
            path.write_text(json.dumps({"type":"FeatureCollection","features":features}).replace(key,"[REDACTED]"));path.chmod(0o600)
            row.update(status="complete",features=len(features),sha256=sha(path),description_counts=dict(Counter(str(f["properties"].get("description","")) for f in features)))
        except Exception as exc:
            row["status"]=str(exc) if str(exc).startswith("HTTP_") else type(exc).__name__
        return role,row
    scheduled=("structureline",)+tuple(role for role in ROLES if role!="structureline")
    with ThreadPoolExecutor(max_workers=workers) as pool:
        collected=dict(pool.map(collect_role,scheduled))
    report["collections"]={role:collected[role] for role in ROLES}
    (root/"report.json").write_text(json.dumps(report,indent=2));return report

def load(source):
    root=source/"ngd"
    if not (root/"report.json").exists():return {},{"catalogue_status":"not_acquired"}
    report=json.loads((root/"report.json").read_text());layers={}
    for role,r in report["collections"].items():
        if r["status"]!="complete":continue
        path=root/(role+".geojson")
        if sha(path)!=r["sha256"]:raise ValueError("NGD source hash mismatch")
        layers[role]=json.loads(path.read_text())["features"]
    return layers,report

def _z_vertices(geometry):
    """Count heighted coordinates without treating XY-only coordinates as Z=0."""
    if not geometry:return 0
    def walk(value):
        if isinstance(value,(list,tuple)):
            if value and all(isinstance(v,(int,float)) for v in value):return int(len(value)>=3)
            return sum(walk(v) for v in value)
        return 0
    return walk(geometry.get("coordinates",[]))

def structural_features(layers,areas,lines):
    from voxel_mapper.park_structures import kind
    from shapely.ops import unary_union
    # Exact existing same-kind geometry is retained; classify overlapping
    # generic obstruction lines with explicit wall evidence at cell level.
    existing={}
    for layer,features in (("area",areas),("line",lines)):
        for f in features:
            k=kind(f["properties"],layer)
            if k in ("bridge","wall","rock","fence","unknown") and f.get("geometry"):
                g=shape(f["geometry"])
                if g.is_valid and not g.is_empty:existing.setdefault((layer,k),[]).append(g)
    union={k:unary_union(v) for k,v in existing.items()}
    line_buffers={}
    out={"area":[],"line":[],"point":[]};counts=Counter()
    for role in ("structure","structureline","fieldboundary","structurepoint","landform","landformline","landformpoint","buildingaccesslocation"):
        for f in layers.get(role,[]):
            p=f["properties"];desc=str(p.get("description","")).lower();g=shape(f["geometry"])
            if role=="fieldboundary" and desc!="wall":continue
            if role=="buildingaccesslocation":term="Entrance"
            elif desc in ("wall","retaining wall","sea wall"):term="Retaining Wall" if desc=="retaining wall" else "Wall"
            elif desc in ("fence","railing"):term="Fence"
            elif desc in ("rock","boulder","cliff","rock outcrop","scree"):term="Rock"
            elif desc in ("footbridge","bridge") and "path" in str(p.get("networkover","")).lower():term="Footbridge"
            elif desc=="footbridge":term="Footbridge"
            elif desc=="built obstruction" and role=="structureline":term="Built Obstruction"
            elif desc in ("gate","stile","entrance","opening"):term=desc.title()
            else:continue
            layer="area" if g.geom_type in ("Polygon","MultiPolygon") else "line" if g.geom_type in ("LineString","MultiLineString") else "point" if g.geom_type in ("Point","MultiPoint") else None
            if not layer:continue
            prop={"TOID":"ngd:"+str(f["id"]),"DescriptiveTerm":term,"DescriptiveGroup":"Structure","source":"OS NGD","ngd_role":role,"ngd_description":desc,"networkover":p.get("networkover"),"networkunder":p.get("networkunder")}
            if term=="Built Obstruction":prop["PhysicalPresence"]="Obstructing"
            k=kind(prop,layer)
            old=union.get((layer,k))
            if old is not None and k:
                # Avoid re-adding same geometry, especially bridge polygons.
                if layer=="area" and g.area>0 and g.intersection(old).area/g.area>.75:counts["matched_existing"]+=1;continue
                if layer=="line" and g.length>0:
                    if k not in line_buffers:line_buffers[k]=old.buffer(.5)
                    if g.intersection(line_buffers[k]).length/g.length>.9:counts["matched_existing"]+=1;continue
            if term=="Footbridge" and layer!="area":continue
            if k is None and term not in ("Entrance","Gate","Stile","Opening"):continue
            out[layer].append({"type":"Feature","geometry":mapping(g),"properties":prop});counts[term]+=1
    return out,dict(counts)

def surface_masks(layers,cells,paths,buildings,water,bridge,*,return_report=False):
    """Use OS water polygons and explicitly attributed watercourse widths.

    Water Link widths and ODN vertex heights are retained as source evidence.
    They do not create shoreline or bed voxels: a buffered network centreline
    would invent lateral geometry. OS water polygons remain the shoreline
    evidence, while surveyed bed rasters are handled by bathymetry.load_beds.
    """
    ngd_path=np.zeros_like(paths);ngd_water=np.zeros_like(paths)
    for f in layers.get("water",[]):
        g=shape(f["geometry"])
        if g.geom_type not in ("Polygon","MultiPolygon"):continue
        z,x=cells(g,False);ngd_water[z,x]=True
    width_counts={"reported_with_valid_geometry":0,"missing_or_invalid":0,"width_m_range":None,"derivation_methods":{}}
    widths=[]
    for f in layers.get("waterlink",[]):
        p=f.get("properties",{});raw=p.get("width_average",p.get("width"))
        try:width=float(raw)
        except (TypeError,ValueError):
            width_counts["missing_or_invalid"]+=1;continue
        if not np.isfinite(width) or not 0<width<=500:
            width_counts["missing_or_invalid"]+=1;continue
        g=shape(f["geometry"])
        if g.geom_type not in ("LineString","MultiLineString") or g.is_empty:
            width_counts["missing_or_invalid"]+=1;continue
        widths.append(width)
        method=str(p.get("width_derivationmethod") or p.get("widthderivationmethod") or "unspecified")
        width_counts["derivation_methods"][method]=width_counts["derivation_methods"].get(method,0)+1
    width_counts["reported_with_valid_geometry"]=len(widths)
    if widths:width_counts["width_m_range"]=[min(widths),max(widths)]
    width_counts["used_to_create_shoreline"]=False
    width_counts["reason"]="Water Link is a network centreline; width-based buffering would infer shoreline geometry."
    ngd_water&=~(paths|buildings|water)
    for f in layers.get("roadtrackorpath",[]):
        p=f["properties"];d=str(p.get("description","")).lower()
        # No blanket road/curtilage, ford, roofed path or unmade track promotion.
        if d not in ("path","path and steps","pavement","pavement and steps","cycle way","towing path"):continue
        if str(p.get("status","")).lower() in ("under construction","proposed"):continue
        cover=str(p.get("landcovera","")).lower()
        if cover and not any(v in cover for v in ("made","artificial")):continue
        g=shape(f["geometry"])
        if g.geom_type not in ("Polygon","MultiPolygon"):continue
        z,x=cells(g,False);ngd_path[z,x]=True
    ngd_path&=~(paths|buildings|water|ngd_water|bridge)
    return (ngd_path,ngd_water,width_counts) if return_report else (ngd_path,ngd_water)

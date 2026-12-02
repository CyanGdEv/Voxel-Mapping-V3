"""Bounded Mapillary image discovery and optional attributed thumbnail cache."""
import hashlib
import json
import math
from pathlib import Path
from urllib.parse import urlsplit
import requests

GRAPH="https://graph.mapillary.com"
FIELDS="id,captured_at,computed_geometry,geometry,computed_compass_angle,compass_angle,sequence,is_pano,creator"
def sha(data):return hashlib.sha256(data).hexdigest()
def bbox_check(bbox):
    if len(bbox)!=4:raise ValueError("Expected west,south,east,north")
    w,s,e,n=map(float,bbox)
    if not all(map(math.isfinite,(w,s,e,n))) or not (-180<=w<e<=180 and -90<=s<n<=90):
        raise ValueError("Invalid non-antimeridian bounding box")
    if (e-w)*(n-s)>=.01:raise ValueError("Mapillary bbox must be smaller than .01 square degrees")
    return w,s,e,n

def graph_json(session,token,path,params):
    # Never attach the credential to query strings, reports or CDN requests.
    try:
        with session.get(GRAPH+path,params=params,headers={"Authorization":"OAuth "+token},timeout=(10,35),allow_redirects=False) as response:
            if response.status_code!=200:raise RuntimeError("Mapillary Graph HTTP "+str(response.status_code))
            if len(response.content)>12_000_000:raise RuntimeError("Graph response exceeds budget")
            value=response.json()
    except requests.RequestException:
        raise RuntimeError("Mapillary Graph request failed") from None
    if not isinstance(value,dict) or "error" in value:raise RuntimeError("Invalid Graph response")
    return value

def clean_row(row,bbox):
    ident=str(row.get("id",""))
    if not ident.isascii() or not ident.isdigit() or len(ident)>32:return None
    if row.get("is_pano") is not False:return None
    geom=row.get("computed_geometry") or row.get("geometry") or {}
    if geom.get("type")!="Point":return None
    coords=geom.get("coordinates",[])
    if len(coords)!=2:return None
    try:lon,lat=map(float,coords)
    except (ValueError,TypeError):return None
    w,s,e,n=bbox
    if not (w<=lon<=e and s<=lat<=n):return None
    seq=row.get("sequence")
    if isinstance(seq,dict):seq=seq.get("id")
    creator=row.get("creator") or {}
    if not isinstance(creator,dict):creator={}
    return {"id":ident,"lon":lon,"lat":lat,"captured_at":row.get("captured_at"),
            "compass_angle":row.get("computed_compass_angle",row.get("compass_angle")),
            "sequence":str(seq) if seq else None,
            "capture_group":"mapillary:sequence:"+str(seq) if seq else None,
            "creator":creator.get("username"),"creator_id":creator.get("id"),
            "source_url":"https://www.mapillary.com/app/?pKey="+ident,
            "status":"unregistered"}

def discover(session,token,bbox,limit=500):
    bbox=bbox_check(bbox)
    if not token or not 1<=limit<=2000:raise ValueError("Token and bounded result limit required")
    value=graph_json(session,token,"/images",{"bbox":",".join(map(str,bbox)),
                    "fields":FIELDS,"limit":limit,"is_pano":"false"})
    data=value.get("data")
    if not isinstance(data,list):raise RuntimeError("Missing Graph data collection")
    found={}
    for item in data:
        if isinstance(item,dict):
            row=clean_row(item,bbox)
            if row:found[row["id"]]=row
    return {"bbox":list(bbox),"returned_count":len(data),"usable_count":len(found),
            "possibly_truncated":len(data)>=limit or bool(value.get("paging",{}).get("next")),
            "images":[found[k] for k in sorted(found)],
            "licence_note":"Mapillary imagery; retain contributor attribution and verify applicable imagery terms before redistribution.",
            "registration_ready":False}

def download_thumbnail(session,token,ident,cache,max_bytes=4_000_000):
    if not ident.isascii() or not ident.isdigit():raise ValueError("Invalid image ID")
    cache=Path(cache);cache.mkdir(parents=True,exist_ok=True)
    path=cache/(ident+".jpg");meta=cache/(ident+".json")
    if path.exists() and meta.exists():
        data=path.read_bytes();m=json.loads(meta.read_text())
        if len(data)<=max_bytes and m.get("sha256")==sha(data) and m.get("id")==ident:
            return {**m,"cached":True}
        raise ValueError("Cached image hash or budget mismatch")
    detail=graph_json(session,token,"/"+ident,{"fields":"id,thumb_1024_url"})
    url=detail.get("thumb_1024_url")
    if not url:return {"id":ident,"status":"thumbnail_unavailable"}
    p=urlsplit(url);host=(p.hostname or "").lower()
    if p.scheme!="https" or p.username or p.password or p.port not in (None,443) or not (host.endswith(".fbcdn.net") or host=="fbcdn.net" or host.endswith(".mapillary.com")):
        raise ValueError("Unexpected thumbnail host")
    try:
        with session.get(url,stream=True,timeout=(10,35),allow_redirects=False) as response:
            if response.status_code!=200:raise RuntimeError("Thumbnail HTTP "+str(response.status_code))
            if response.headers.get("Content-Type","").split(";")[0].lower()!="image/jpeg":
                raise RuntimeError("Expected JPEG thumbnail")
            buf=bytearray()
            for part in response.iter_content(65536):
                buf.extend(part)
                if len(buf)>max_bytes:raise RuntimeError("Thumbnail byte budget exceeded")
    except requests.RequestException:
        raise RuntimeError("Thumbnail request failed") from None
    data=bytes(buf)
    if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
        raise RuntimeError("Invalid JPEG boundaries")
    path.write_bytes(data)
    m={"id":ident,"status":"downloaded","file":path.name,"sha256":sha(data),"bytes":len(data)}
    meta.write_text(json.dumps(m,indent=2))
    return {**m,"cached":False}

def acquire(session,token,bbox,output,*,limit=500,max_images=0,max_total_bytes=40_000_000):
    if not 0<=max_images<=100 or not 0<max_total_bytes<=100_000_000:
        raise ValueError("Invalid acquisition budget")
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    report=discover(session,token,bbox,limit)
    # Round robin by capture sequence instead of taking hundreds of adjacent frames.
    groups={}
    for row in report["images"]:
        if row["capture_group"]:groups.setdefault(row["capture_group"],[]).append(row)
    for seq in groups.values():seq.sort(key=lambda r:(str(r["captured_at"]),r["id"]),reverse=True)
    chosen=[]
    while groups and len(chosen)<max_images:
        for group in sorted(list(groups)):
            chosen.append(groups[group].pop(0))
            if not groups[group]:del groups[group]
            if len(chosen)>=max_images:break
    total=0
    for row in chosen:
        remaining=max_total_bytes-total
        if remaining<=0:break
        try:
            result=download_thumbnail(session,token,row["id"],output/"photos",min(4_000_000,remaining))
        except (RuntimeError,ValueError) as exc:
            # Error messages are deliberately credential-free.
            result={"status":"download_failed","reason":str(exc)}
        row["thumbnail"]=result
        total+=result.get("bytes",0)
    report.update(downloaded_bytes=total,selected_for_download=len(chosen),
                  downloaded_images=sum(r.get("thumbnail",{}).get("status")=="downloaded" for r in report["images"]),
                  capture_groups=len({r["capture_group"] for r in report["images"] if r["capture_group"]}))
    (output/"inventory.json").write_text(json.dumps(report,indent=2))
    return report

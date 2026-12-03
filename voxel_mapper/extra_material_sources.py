"""Additional non-aerial material evidence; provenance and spatial scope retained."""
import json,os,re,subprocess,tempfile,shutil,datetime
from pathlib import Path
from html.parser import HTMLParser
from collections import Counter
import numpy as np
from shapely.geometry import shape,mapping,box,LineString
from shapely.ops import transform,substring
from voxel_mapper.public_evidence import sha
from voxel_mapper.surface_palettes import OSM_CODES
from voxel_mapper.survey import BASE

class Sections(HTMLParser):
    """Keep heading context and individual visible list/paragraph statements."""
    def __init__(self):
        super().__init__(convert_charrefs=True);self.hidden=0;self.tag=None;self.parts=[];self.heading=[];self.rows=[]
    def handle_starttag(self,t,a):
        if t in ("script","style","noscript","svg","nav","footer","header"):self.hidden+=1
        if not self.hidden and t in ("h2","h3","h4","h5","li","p"):
            self.tag=t;self.parts=[]
    def handle_data(self,d):
        if not self.hidden and self.tag:self.parts.append(d)
    def handle_endtag(self,t):
        if t in ("script","style","noscript","svg","nav","footer","header"):self.hidden=max(0,self.hidden-1)
        if t!=self.tag:return
        text=" ".join(" ".join(self.parts).split())
        if t.startswith("h"):
            level=int(t[1]);self.heading=[(n,s) for n,s in self.heading if n<level]+[(level,text)]
        elif text:self.rows.append((" / ".join(s for _,s in self.heading),text))
        self.tag=None;self.parts=[]

def route_observations(html):
    from voxel_mapper.material_pipeline import PATTERNS
    p=Sections();p.feed(html);rows=[]
    for heading,text in p.rows:
        if not re.search(r"\b(surface|surfacing|paving|path|walkway|footpath|flooring|slope|car park|chippings|resurfacing)\b",text,re.I):continue
        terms=sorted(k for k,v in PATTERNS.items() if re.search(v,text,re.I))
        if re.search(r"\b(chippings|aggregate|hoggin)\b",text,re.I):terms.append("aggregate_unspecified")
        if not terms:continue
        rows.append({"section":heading[:200],"statement":text[:280],"materials":sorted(set(terms)),
          "mixed":len(set(terms))>1,"weathering_mentioned":bool(re.search(r"\b(cracked|weathered|worn|uneven)\b",text,re.I)),
          "status":"route_registration_required","may_assign_blocks":False})
    return rows[:100]

def projected_groups(source,bounds):
    from voxel_mapper.acquisition import ensure_ea_grid
    from pyproj.transformer import TransformerGroup
    grid=ensure_ea_grid(source)
    if grid["status"]!="downloaded":raise ValueError("Datum grid unavailable")
    groups=[TransformerGroup(a,b,always_xy=True,allow_ballpark=False) for a,b in ((27700,4326),(4326,27700))]
    if any(not g.best_available or not g.transformers or not 0<=g.transformers[0].accuracy<=1 for g in groups):raise ValueError("Accurate BNG transform required")
    return groups[0].transformers[0].transform_bounds(*bounds,densify_pts=21),groups[1].transformers[0].transform

# Overture v2 RoadSurface enum. Paved/unpaved/paving_stones do not resolve composition.
OVERTURE_CODES={"gravel":7,"dirt":30,"metal":18}
OVERTURE_VALUES=set(OVERTURE_CODES)|{"unknown","paved","unpaved","paving_stones"}
def fraction_line(line,start,end):
    # Linear references follow cumulative ellipsoidal distance, not the clipped line.
    from pyproj import Geod
    geod=Geod(ellps="WGS84");coords=list(line.coords);lengths=[]
    for a,b in zip(coords,coords[1:]):lengths.append(geod.inv(*a[:2],*b[:2])[2])
    total=sum(lengths)
    if total<=0:return None
    cum=np.r_[0.,np.cumsum(lengths)]
    lo,hi=start*total,end*total
    def at(d):
        i=min(len(lengths)-1,max(0,int(np.searchsorted(cum,d,side="right")-1)))
        a,b=coords[i],coords[i+1];az,_,_=geod.inv(*a[:2],*b[:2]);x,y,_=geod.fwd(*a[:2],az,max(0,d-cum[i]));return x,y
    return LineString([at(lo)]+[tuple(coords[i][:2]) for i in range(1,len(coords)-1) if lo<cum[i]<hi]+[at(hi)])

def overture_features(data,project,bounds):
    rows=[];clip=box(*bounds)
    for f in data.get("features",[]):
        p=f.get("properties",{});rules=p.get("road_surface") or []
        if p.get("subtype")!="road" or not f.get("id",p.get("id")):continue
        g=shape(f["geometry"])
        if g.geom_type!="LineString" or not g.is_valid or g.is_empty:continue
        if isinstance(rules,str):rules=[{"value":rules}]
        if not isinstance(rules,list):continue
        # Unknown grade-separated locations remain review-only.
        flagged=bool(p.get("road_flags") or p.get("level_rules") or p.get("level"))
        for rule in rules:
            if not isinstance(rule,dict) or rule.get("value") not in OVERTURE_VALUES:continue
            pair=rule.get("between",[0,1])
            if not isinstance(pair,(list,tuple)) or len(pair)!=2:continue
            a,b=pair
            if not isinstance(a,(int,float)) or not isinstance(b,(int,float)) or not 0<=a<b<=1:continue
            segment=fraction_line(g,a,b)
            if segment is None:continue
            segment=transform(project,segment).intersection(clip)
            if segment.is_empty or segment.geom_type not in ("LineString","MultiLineString") or segment.length<2:continue
            rows.append({"type":"Feature","id":str(f.get("id",p.get("id")))+":"+str(a)+":"+str(b),
              "geometry":mapping(segment),"properties":{"surface":rule["value"],"between":[a,b],"grade_uncertain":flagged,
              "source_lineage":p.get("sources",[]),"source_version":p.get("version"),"name":(p.get("names") or {}).get("primary")}})
    return rows

def duckdb_overture(bbox,path):
    """Bounded alternate official cloud GeoParquet query in a timed child."""
    import sys
    release="2026-11-18.0"
    script=r"""
import sys,json,duckdb
from pathlib import Path
bounds=json.loads(sys.argv[1]);out=Path(sys.argv[2]);release=sys.argv[3]
con=duckdb.connect(config={'threads':2,'memory_limit':'512MB'})
con.execute('INSTALL httpfs; LOAD httpfs; INSTALL spatial; LOAD spatial;')
url='s3://overturemaps-us-west-2/release/'+release+'/theme=transportation/type=segment/*'
con.execute("SET s3_region='us-west-2'")
columns={r[0]:r[1] for r in con.execute("DESCRIBE SELECT * FROM read_parquet(?,hive_partitioning=1)",[url]).fetchall()}
required={'id','subtype','road_surface','bbox','geometry'}
if not required<=set(columns):raise ValueError('Missing required Overture columns')
geom='geometry' if columns['geometry'].startswith('GEOMETRY') else 'ST_GeomFromWKB(geometry)'
optional=[k for k in ('road_flags','level_rules','level','version','sources','names') if k in columns]
fields=['id','subtype','road_surface']+optional
# Do not accept absent grade evidence as at-grade.
if not any(k in optional for k in ('road_flags','level_rules','level')):raise ValueError('Missing grade metadata')
sql='SELECT '+','.join(fields)+',ST_AsGeoJSON('+geom+') FROM read_parquet(?,hive_partitioning=1) WHERE bbox.xmin<=? AND bbox.xmax>=? AND bbox.ymin<=? AND bbox.ymax>=? AND subtype=\'road\' AND road_surface IS NOT NULL LIMIT 10001'
rows=con.execute(sql,[url,bounds[2],bounds[0],bounds[3],bounds[1]]).fetchall()
if len(rows)>10000:raise ValueError('Overture feature budget')
features=[{'type':'Feature','id':r[0],'properties':dict(zip(fields,r[:-1])),'geometry':json.loads(r[-1])} for r in rows]
out.write_text(json.dumps({'type':'FeatureCollection','features':features},default=str))
"""
    subprocess.run([sys.executable,"-c",script,json.dumps(list(bbox)),str(path),release],check=True,timeout=180,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    return release

def acquire_overture(source,bounds):
    root=source/"materials";root.mkdir(exist_ok=True);receipt=root/"overture-receipt.json";report={"status":"unavailable","bounds":list(bounds),"licence":"ODbL-1.0","source":"Overture Maps transportation","source_url":"https://docs.overturemaps.org/guides/transportation/roads/"}
    try:
        cli=shutil.which("overturemaps")
        if cli is None:raise ValueError("Optional Overture CLI not installed")
        with tempfile.TemporaryDirectory() as t:
            tmp=Path(t);bbox,project=projected_groups(tmp,bounds);raw=tmp/"segments.geojson"
            result=subprocess.run([cli,"download","--bbox="+",".join(map(str,bbox)),"-f","geojson","--type=segment","-o",str(raw)],check=False,timeout=180,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
            if result.returncode:
                message=result.stderr.decode("utf-8",errors="replace").lower()
                report["failure_category"]=next((name for name,words in (("network",("timeout","connection","ssl","dns")),("access",("403","access denied","forbidden")),("schema",("arrow","schema","parquet")),("cli",("no such option","invalid value","usage:"))) if any(w in message for w in words)),"unclassified")
                if report["failure_category"]!="schema":raise ValueError("Overture download failed")
                raw.unlink(missing_ok=True)
                report["fallback_attempted"]="duckdb_geoparquet"
                report["release"]=duckdb_overture(bbox,raw)
                report["retrieval_method"]="duckdb_geoparquet"
            else:report["retrieval_method"]="cli_geojson"
            if raw.stat().st_size>50_000_000:raise ValueError("Overture byte budget")
            rows=overture_features(json.loads(raw.read_text()),project,bounds)
            path=root/"overture-surfaces.geojson";path.write_text(json.dumps({"type":"FeatureCollection","features":rows}))
            report.update(status="available",sha256=sha(path),raw_sha256=sha(raw),retrieved_at=datetime.date.today().isoformat(),features=len(rows),surface_counts=dict(Counter(f["properties"]["surface"] for f in rows)))
    except Exception as exc:report["reason"]=type(exc).__name__
    receipt.write_text(json.dumps(report,indent=2));return report

def gridrefs(bounds):
    x0,y0,x1,y1=bounds;out=[]
    letters="ABCDEFGHJKLMNOPQRSTUVWXYZ"
    for e in range(x0//1000,(x1-1)//1000+1):
        for n in range(y0//1000,(y1-1)//1000+1):
            e100,n100=e//100,n//100
            a=(19-n100)-(19-n100)%5+(e100+10)//5
            b=((19-n100)*5)%25+e100%5
            if 0<=a<25 and 0<=b<25:out.append(letters[a]+letters[b]+f"{e%100:02}{n%100:02}")
    if len(out)>16:raise ValueError("Geograph request budget")
    return out

def acquire_geograph(source,bounds,get=None):
    import requests,xml.etree.ElementTree as ET
    root=source/"materials";root.mkdir(exist_ok=True);key=os.environ.get("GEOGRAPH_API_KEY")
    report={"status":"credential_required","photos":[],"licence":"CC-BY-SA-2.0","policy":"Photo coordinates describe subject or camera, never a registered paving observation."}
    if key:
        report["status"]="available";get=get or requests.get
        for grid in gridrefs(bounds):
            try:
                with get("https://api.geograph.org.uk/api/Gridref/"+grid+"/"+key,timeout=(8,20),allow_redirects=False,stream=True) as r:
                    r.raise_for_status();data=bytearray()
                    for chunk in r.iter_content(65536):
                        data.extend(chunk)
                        if len(data)>2_000_000:raise ValueError("Geograph response budget")
                xml=ET.fromstring(data)
                if xml.find("status").get("state")!="ok":raise ValueError("Geograph status")
                for im in xml.findall("image")[:200]:
                    url=im.get("url","");u=im.find("user");loc=im.find("location")
                    if not re.fullmatch(r"https://www\.geograph\.org\.uk/photo/\d+",url) or u is None or loc is None:continue
                    report["photos"].append({"url":url,"title":im.findtext("title"),"photographer":u.text,"grid":grid,"location":dict(loc.attrib),"status":"review_required"})
            except Exception as exc:report["status"]="partial";report["reason"]=type(exc).__name__
    (root/"geograph-report.json").write_text(json.dumps(report,indent=2));return report

def line_seeds(source,evidence,path_areas,cells,paths,labels,blocked):
    """Only explicit material-bearing line cells inside unique mapped polygons.
    No generic paved -> asphalt conversion and no assumed full-width repaint.
    """
    from voxel_mapper.material_fusion import polygon_grid
    polygons=polygon_grid(path_areas,cells,paths);seeds=np.zeros_like(labels);conflict=np.zeros_like(paths)
    for row in evidence:
        code=row.get("render_code")
        g=row["geometry"]
        if not code or row.get("bridge") or row.get("tunnel") or g.geom_type not in ("LineString","MultiLineString") or g.length<2:continue
        # The half-metre neighbourhood is only a line observation proxy.
        z,x=cells(g.buffer(.5),False);use=paths[z,x]&(polygons[z,x]>0)&~blocked[z,x]
        z,x=z[use],x[use]
        conflict[z,x]|=(seeds[z,x]!=0)&(seeds[z,x]!=code)
        seeds[z,x]=code
    conflict|=(seeds!=0)&(labels!=0)&(seeds!=labels)
    seeds[conflict|(labels!=0)]=0
    return seeds,conflict

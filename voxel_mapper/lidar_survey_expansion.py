"""Published EA intensity and earlier national ground-return surveys.

Keep sensor products and epochs distinct. Historical observations are coverage
evidence only; a change in intensity is not evidence of resurfacing.
"""
import datetime,json,re,tempfile,time,zipfile
from pathlib import Path
import numpy as np
from voxel_mapper.survey import BASE
from voxel_mapper.public_evidence import sha
from voxel_mapper.lidar_material import rasterise_archive
PRODUCT="national_lidar_programme_intensity"
CLOUD="national_lidar_programme_point_cloud"

def inventory(data):
    if data.get("count")!=len(data.get("results",[])) or data["count"]>2000:raise ValueError("Incomplete catalogue")
    rows=[]
    for entry in data["results"]:
        product=entry["product"]["id"];year=entry["year"]["id"];tile=entry["tile"]["id"];res=entry["resolution"]["id"]
        if not re.fullmatch(r"20\d{2}|19\d{2}",year) or not re.fullmatch(r"[A-Z]{2}\d{4}",tile) or not re.fullmatch(r"[0-9.]+",res):continue
        # Record site-specific historical products without assuming their archive format.
        if product not in (PRODUCT,CLOUD) and not ("lidar" in product.lower() and "point_cloud" in product.lower()):continue
        if not re.fullmatch(r"[a-z0-9_]+",product):continue
        url=f"{BASE}/{product}/{year}/{res}/{tile}"
        if entry.get("uri")!=url:continue
        rows.append({"product":product,"year":year,"tile":tile,"resolution":res,"url":url})
    unique={(r["product"],r["year"],r["tile"],r["resolution"]):r for r in rows}
    return sorted(unique.values(),key=lambda r:(r["product"],r["tile"],r["year"],r["resolution"]))

def select(rows):
    grouped={}
    for row in rows:
        if row["resolution"]=="1" and row["product"] in (PRODUCT,CLOUD):
            grouped.setdefault((row["product"],row["tile"]),[]).append(row)
    published=[];historical=[]
    for (product,tile),items in sorted(grouped.items()):
        items=sorted(items,key=lambda r:r["year"],reverse=True)
        if product==PRODUCT:published.append(items[0])
        elif len(items)>1:historical.append(items[1])
    if len(published)>4 or len(historical)>4:raise ValueError("Survey tile budget exceeded")
    return published,historical

def read_published(archive,row,bounds):
    import rasterio
    from rasterio.io import MemoryFile
    from rasterio.windows import from_bounds,Window
    x0,y0,x1,y1=bounds;w=x1-x0;h=y1-y0
    vals=np.full((h,w),np.nan,np.float32)
    with zipfile.ZipFile(archive) as z:
        entries=[e for e in z.infolist() if e.filename.lower().endswith(".tif")]
        if len(entries)!=1 or entries[0].file_size>150_000_000:raise ValueError("One bounded intensity GeoTIFF required")
        entry=entries[0];name=Path(entry.filename).name
        match=re.fullmatch(r"(?:INTENSITY(?:_LZ)?|INT|ISM)_"+re.escape(row["tile"])+r"_(P_\d+)_(\d{8})_(\d{8})\.tif",name,re.I)
        if not match or not match[2].startswith(row["year"]):raise ValueError("Unrecognised published intensity filename: "+name[:100])
        start,end=[datetime.datetime.strptime(v,"%Y%m%d").date() for v in match.groups()[1:]]
        if end<start:raise ValueError("Reversed survey dates")
        with MemoryFile(z.read(entry)) as mem,mem.open() as ds:
            if ds.crs is None or ds.crs.to_epsg()!=27700 or ds.res!=(1,1) or ds.count!=1 or ds.transform.b!=0 or ds.transform.d!=0 or ds.transform.a!=1 or ds.transform.e!=-1:raise ValueError("Native aligned BNG intensity required")
            lo=max(x0,ds.bounds.left);hi=min(x1,ds.bounds.right);south=max(y0,ds.bounds.bottom);north=min(y1,ds.bounds.top)
            if hi<=lo or north<=south:raise ValueError("No raster overlap")
            if any(int(v)!=v for v in (lo,hi,south,north)):raise ValueError("Noninteger native grid")
            window=from_bounds(lo,south,hi,north,ds.transform)
            crop=ds.read(1,window=window,masked=True).astype(np.float32).filled(np.nan)
            vals[int(y1-north):int(y1-south),int(lo-x0):int(hi-x0)]=crop
    return vals,{"survey_id":match[1],"start":start.isoformat(),"end":end.isoformat(),"archive_sha256":sha(archive),"archive_member":name,"cells":int(np.isfinite(vals).sum())}

def acquire(source,bounds):
    import requests,rasterio
    from rasterio.transform import from_bounds
    from shapely.geometry import box,mapping
    from voxel_mapper.extra_material_sources import projected_groups
    root=source/"materials";root.mkdir(exist_ok=True)
    report={"schema":"ea-material-surveys-v1","bounds":list(bounds),"status":"unavailable","published":[],"historical":[],"catalogue":[],"licence":"OGL-3.0","attribution":"Contains Environment Agency information © Environment Agency and/or database right","policy":"Published intensity includes surface objects; historical returns are not current material labels. No raw/published or temporal intensity averaging."}
    x0,y0,x1,y1=bounds;w=x1-x0;h=y1-y0
    if not 0<w*h<=4_000_000:raise ValueError("Survey grid budget")
    try:
        with tempfile.TemporaryDirectory(prefix="ea-material-surveys-") as t:
            tmp=Path(t);bbox,_=projected_groups(tmp,bounds)
            r=requests.post(BASE+"/search",json=mapping(box(*bbox)),headers={"Content-Type":"application/geo+json"},timeout=(10,45));r.raise_for_status()
            if len(r.content)>2_000_000:raise ValueError("Catalogue byte budget")
            rows=inventory(r.json());report["catalogue"]=rows;published,historical=select(rows)
            for kind,selected in (("published",published),("historical",historical)):
                vals=np.full((h,w),np.nan,np.float32);ids=np.zeros((h,w),np.uint16);ambiguous=np.zeros((h,w),bool)
                for row in selected:
                    entry={**row,"status":"unavailable"};report[kind].append(entry)
                    archive=tmp/"survey.zip"
                    try:
                        size=0;start=time.monotonic()
                        with requests.get(row["url"],stream=True,timeout=(10,60)) as response:
                            response.raise_for_status()
                            with archive.open("wb") as f:
                                for chunk in response.iter_content(1_000_000):
                                    size+=len(chunk)
                                    if size>768_000_000 or time.monotonic()-start>180:raise ValueError("Survey download budget")
                                    f.write(chunk)
                        if kind=="published":v,details=read_published(archive,row,bounds)
                        else:v,details=rasterise_archive(archive,row["tile"],row["year"],bounds)
                        present=np.isfinite(v);ambiguous|=present&(ids!=0)
                        use=present&(ids==0)&~ambiguous;vals[use]=v[use];ids[use]=len(report[kind])
                        entry.update(status="available",**details)
                    except Exception as exc:
                        entry["reason"]=str(exc)[:140] if isinstance(exc,ValueError) else type(exc).__name__
                    finally:archive.unlink(missing_ok=True)
                vals[ambiguous]=np.nan;ids[ambiguous]=0
                if not ids.any():continue
                profile=dict(driver="GTiff",width=w,height=h,count=1,crs="EPSG:27700",transform=from_bounds(*bounds,w,h),compress="deflate")
                intensity=root/(kind+"-intensity.tif");survey=root/(kind+"-survey.tif")
                with rasterio.open(intensity,"w",dtype="float32",nodata=-9999,**profile) as ds:ds.write(np.where(np.isfinite(vals),vals,-9999),1)
                with rasterio.open(survey,"w",dtype="uint16",nodata=0,**profile) as ds:ds.write(ids,1)
                report[kind+"_raster"]={"sha256":sha(intensity),"survey_sha256":sha(survey),"observed_cells":int((ids!=0).sum()),"overlap_withheld":int(ambiguous.sum())}
            report["status"]="available" if any(k+"_raster" in report for k in ("published","historical")) else "catalogue_only"
    except Exception as exc:report["reason"]=type(exc).__name__
    (root/"published-intensity-catalogue.json").write_text(json.dumps(report,indent=2));return report

def resolve_context(root,bounds,paths):
    import rasterio
    from rasterio.transform import from_bounds
    receipt=root/"published-intensity-catalogue.json"
    if not receipt.exists():return {"status":"not_acquired"}
    r=json.loads(receipt.read_text())
    if r.get("schema")!="ea-material-surveys-v1" or r.get("bounds")!=list(bounds):raise ValueError("Survey receipt mismatch")
    result={"status":r["status"],"survey_inventory":r["catalogue"]}
    for kind in ("published","historical"):
        meta=r.get(kind+"_raster")
        if not meta:continue
        path=root/(kind+"-intensity.tif");index=root/(kind+"-survey.tif")
        if sha(path)!=meta["sha256"] or sha(index)!=meta["survey_sha256"]:raise ValueError("Survey raster checksum mismatch")
        with rasterio.open(path) as a,rasterio.open(index) as b:
            expected=from_bounds(*bounds,paths.shape[1],paths.shape[0])
            if any(ds.crs is None or ds.crs.to_epsg()!=27700 or ds.shape!=paths.shape or ds.transform!=expected for ds in (a,b)):raise ValueError("Survey grid mismatch")
            values=a.read(1,masked=True).astype(np.float32).filled(np.nan);ids=b.read(1)
            if np.any(ids>len(r[kind])) or not np.array_equal(ids!=0,np.isfinite(values)):raise ValueError("Survey index invalid")
        result[kind]={"observed_paving_cells":int((paths&(ids!=0)).sum()),"status":"context_only","reason":"Requires epoch-specific calibration and ground visibility validation before material placement"}
    return result

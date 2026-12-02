"""Bounded public EA ground intensity and survey-local material calibration."""
import json,re,tempfile,zipfile,time,datetime,hashlib,shutil
from pathlib import Path
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.survey import BASE
SCHEMA="ea-material-intensity-v1"
MAX_ARCHIVE=768_000_000
MAX_POINTS=150_000_000

def select_tiles(catalogue):
    if catalogue.get("count")!=len(catalogue.get("results",[])) or catalogue["count"]>2000:raise ValueError("Incomplete survey catalogue")
    groups={}
    for row in catalogue["results"]:
        if row["product"]["id"]!="national_lidar_programme_point_cloud" or row["resolution"]["id"]!="1":continue
        year,tile=row["year"]["id"],row["tile"]["id"]
        if not re.fullmatch(r"20\d{2}",year) or not re.fullmatch(r"[A-Z]{2}\d{4}",tile):continue
        url=f"{BASE}/national_lidar_programme_point_cloud/{year}/1/{tile}"
        if row["uri"]!=url:raise ValueError("Unexpected point cloud URI")
        if tile not in groups or year>groups[tile][0]:groups[tile]=(year,url)
    if not 0<len(groups)<=4:raise ValueError("Point-cloud tile budget or availability")
    return [(tile,year,url) for tile,(year,url) in sorted(groups.items())]

def rasterise_archive(path,tile,year,bounds,*,surface_features=False):
    import laspy
    from voxel_mapper.point_cloud import is_bng
    x0,y0,x1,y1=bounds;w=x1-x0;h=y1-y0
    sums=np.zeros(h*w,np.float64);counts=np.zeros(h*w,np.uint32);scanned=0
    if surface_features:
        from voxel_mapper.lidar_surface_features import PlaneMoments
        moments=PlaneMoments(h*w)
    with zipfile.ZipFile(path) as z:
        infos=z.infolist()
        if len(infos)!=1 or infos[0].file_size>2_000_000_000:raise ValueError("Unexpected LAZ inventory")
        m=re.fullmatch(re.escape(tile)+r"_(P_\d+)_(\d{8})_(\d{8})\.laz",infos[0].filename)
        if not m or not m[2].startswith(year) or m[3]<m[2]:raise ValueError("Point-cloud survey identity differs")
        with z.open(infos[0]) as stream,laspy.open(stream) as reader:
            if not is_bng(reader.header.parse_crs()) or reader.header.point_count>MAX_POINTS:raise ValueError("Point-cloud CRS or point budget")
            for p in reader.chunk_iterator(500_000):
                scanned+=len(p)
                if scanned>MAX_POINTS:raise ValueError("Point budget exceeded")
                x,y=np.asarray(p.x),np.asarray(p.y)
                z_values=np.asarray(p.z) if surface_features else None
                valid=(np.asarray(p.classification)==2)&~np.asarray(p.withheld,bool)&~np.asarray(p.synthetic,bool)&np.isfinite(x)&np.isfinite(y)&(x>=x0)&(x<x1)&(y>y0)&(y<=y1)
                if surface_features:valid&=np.isfinite(z_values)
                xx=x[valid]-x0;yy=y1-y[valid]
                ix=np.floor(xx).astype(np.int64);iy=np.floor(yy).astype(np.int64)
                index=iy*w+ix
                np.add.at(sums,index,np.asarray(p.intensity)[valid]);np.add.at(counts,index,1)
                if surface_features:moments.add(index,xx-ix,yy-iy,z_values[valid])
            if scanned!=reader.header.point_count:raise ValueError("Truncated point cloud")
    values=np.full(h*w,np.nan,np.float32);valid=counts>=2;values[valid]=sums[valid]/counts[valid]
    details={"tile":tile,"year":year,"survey_id":m[1],"start":m[2],"end":m[3],"archive_sha256":sha(path),"points_scanned":scanned,"cells":int(valid.sum())}
    if not surface_features:return values.reshape(h,w),details
    density=np.where(valid,counts,np.nan).astype(np.float32);roughness=moments.finish(counts)
    details.update(density_cells=int(valid.sum()),roughness_cells=int(np.isfinite(roughness).sum()))
    return values.reshape(h,w),details,density.reshape(h,w),roughness.reshape(h,w)

def acquire(source,bounds,cache=None):
    import requests,rasterio
    from rasterio.transform import from_bounds
    from pyproj.transformer import TransformerGroup
    from shapely.geometry import box,mapping
    from voxel_mapper.acquisition import ensure_ea_grid,USER_AGENT
    root=source/"materials";root.mkdir(exist_ok=True)
    receipt=root/"intensity-receipt.json";out=root/"ground-intensity.tif";survey=root/"ground-intensity-survey.tif"
    density_path=root/"ground-return-density.tif";roughness_path=root/"ground-plane-roughness.tif"
    x0,y0,x1,y1=bounds;w=x1-x0;h=y1-y0
    if not 0<w*h<=4_000_000:raise ValueError("Intensity extent budget")
    report={"schema":SCHEMA,"bounds":list(bounds),"status":"unavailable","tiles":[],"licence":"OGL-3.0","attribution":"Contains Environment Agency information © Environment Agency and/or database right"}
    cached=None
    if cache is not None:
        cache=Path(cache);cache.mkdir(parents=True,exist_ok=True)
        a,b=cache.resolve(),source.resolve()
        if a==b or a in b.parents or b in a.parents or cache.is_symlink():raise ValueError("Isolated public LiDAR cache required")
        cached=cache/hashlib.sha256(json.dumps([SCHEMA,"ground-plane-moments-v1",list(bounds)]).encode()).hexdigest()[:24]
    try:
        if cached and cached.is_dir() and not cached.is_symlink():
            try:
                prior=json.loads((cached/receipt.name).read_text());age=(datetime.datetime.now(datetime.timezone.utc)-datetime.datetime.fromisoformat(prior["created"])).total_seconds()/86400
                if prior["schema"]!=SCHEMA or prior["bounds"]!=list(bounds) or prior["status"]!="available" or not 0<=age<=30:raise ValueError("Cache identity")
                if prior.get("surface_feature_schema")!="ground-plane-moments-v1":raise ValueError("Missing surface features")
                for f,k in ((out,"sha256"),(survey,"survey_sha256"),(density_path,"density_sha256"),(roughness_path,"roughness_sha256")):
                    p=cached/f.name
                    if p.is_symlink() or p.stat().st_size>100_000_000 or sha(p)!=prior[k]:raise ValueError("Cache integrity")
                    shutil.copyfile(p,f)
                prior["cache_hit"]=True;receipt.write_text(json.dumps(prior));return prior
            except (OSError,ValueError,KeyError,TypeError):
                for f in (out,survey,density_path,roughness_path):f.unlink(missing_ok=True)
        with tempfile.TemporaryDirectory(prefix="ea-intensity-") as t:
            tmp=Path(t);grid=ensure_ea_grid(tmp)
            if grid["status"]!="downloaded":raise ValueError("OSTN15 unavailable")
            group=TransformerGroup(27700,4326,always_xy=True,allow_ballpark=False)
            if not group.best_available or not group.transformers or not 0<=group.transformers[0].accuracy<=1:raise ValueError("Accurate BNG transformation required")
            bbox=group.transformers[0].transform_bounds(*bounds,densify_pts=21)
            with requests.post(BASE+"/search",json=mapping(box(*bbox)),headers={"User-Agent":USER_AGENT,"Content-Type":"application/geo+json"},timeout=(10,45)) as response:
                response.raise_for_status()
                if len(response.content)>2_000_000:raise ValueError("Catalogue byte budget")
                tiles=select_tiles(response.json())
            vals=np.full((h,w),np.nan,np.float32);ids=np.zeros((h,w),np.uint16);ambiguous=np.zeros((h,w),bool)
            density=np.full((h,w),np.nan,np.float32);roughness=np.full((h,w),np.nan,np.float32)
            for i,(tile,year,url) in enumerate(tiles,1):
                archive=tmp/"tile.zip"
                for attempt in range(2):
                    size=0;start=time.monotonic()
                    try:
                        with requests.get(url,headers={"User-Agent":USER_AGENT},stream=True,timeout=(10,75)) as response:
                            response.raise_for_status()
                            with archive.open("wb") as f:
                                for chunk in response.iter_content(1_000_000):
                                    size+=len(chunk)
                                    if size>MAX_ARCHIVE or time.monotonic()-start>180:raise ValueError("LAZ download budget")
                                    f.write(chunk)
                        break
                    except (requests.exceptions.Timeout,requests.exceptions.ConnectionError,requests.exceptions.ChunkedEncodingError):
                        archive.unlink(missing_ok=True)
                        report["transient_download_failures"]=report.get("transient_download_failures",0)+1
                        if attempt==1:raise
                        time.sleep(2)
                v,details,d,r=rasterise_archive(archive,tile,year,bounds,surface_features=True);archive.unlink()
                present=np.isfinite(v);ambiguous|=present&(ids!=0)
                use=present&(ids==0)&~ambiguous;vals[use]=v[use];ids[use]=i;density[use]=d[use];roughness[use]=r[use]
                report["tiles"].append(details)
            vals[ambiguous]=np.nan;ids[ambiguous]=0;density[ambiguous]=np.nan;roughness[ambiguous]=np.nan
            if not np.any(ids):raise ValueError("No eligible ground observations")
            profile=dict(driver="GTiff",width=w,height=h,count=1,crs="EPSG:27700",transform=from_bounds(*bounds,w,h),compress="deflate")
            with rasterio.open(out,"w",dtype="float32",nodata=-9999,**profile) as ds:ds.write(np.where(np.isfinite(vals),vals,-9999),1)
            with rasterio.open(survey,"w",dtype="uint16",nodata=0,**profile) as ds:ds.write(ids,1)
            for path,array in ((density_path,density),(roughness_path,roughness)):
                with rasterio.open(path,"w",dtype="float32",nodata=-9999,**profile) as ds:ds.write(np.where(np.isfinite(array),array,-9999),1)
        report.update(status="available",created=datetime.datetime.now(datetime.timezone.utc).isoformat(),sha256=sha(out),survey_sha256=sha(survey),observed_cells=int((ids!=0).sum()),overlap_withheld=int(ambiguous.sum()),cache_hit=False,surface_feature_schema="ground-plane-moments-v1",density_sha256=sha(density_path),roughness_sha256=sha(roughness_path),density_cells=int(np.isfinite(density).sum()),roughness_cells=int(np.isfinite(roughness).sum()),roughness_minimum_returns=6,roughness_units="metres RMS residual after planar detrending",density_units="eligible class-2 returns per square metre")
        if cached:
            with tempfile.TemporaryDirectory(dir=cache) as t:
                stage=Path(t)/"entry";stage.mkdir()
                for f in (out,survey,density_path,roughness_path):shutil.copyfile(f,stage/f.name)
                (stage/receipt.name).write_text(json.dumps(report))
                try:stage.rename(cached)
                except OSError:pass
    except Exception as exc:
        for f in (out,survey,density_path,roughness_path):f.unlink(missing_ok=True)
        report.update(status="unavailable",reason=type(exc).__name__)
    receipt.write_text(json.dumps(report,indent=2));return report

def infer(values,surveys,reviewed,paths,labels,blocked):
    """Same-survey robust intervals, four-class coverage and spatial holdout."""
    result=np.zeros_like(labels);rows=[]
    z,x=np.indices(labels.shape);hold=((z//32+x//32)%3)==0
    for sid in np.unique(surveys[surveys!=0]):
        eligible=(surveys==sid)&paths&np.isfinite(values)&~blocked
        intervals={};validation=[]
        for code in (1,2,3,4):
            train=eligible&(reviewed==code)&~hold;test=eligible&(reviewed==code)&hold
            if train.sum()<100 or test.sum()<30:continue
            if len(np.unique((z[train]//32)*10000+x[train]//32))<2:continue
            lo,hi=np.percentile(values[train],[10,90]);intervals[code]=(float(lo),float(hi))
        if set(intervals)!={1,2,3,4}:rows.append({"survey":int(sid),"status":"insufficient_reviewed_calibration"});continue
        hits=np.zeros(labels.shape,np.uint8);candidate=np.zeros_like(labels)
        for code,(lo,hi) in intervals.items():
            match=eligible&(values>=lo)&(values<=hi);hits[match]+=1;candidate[match]=code
        candidate[hits!=1]=0;good=True
        for code in intervals:
            selected=eligible&hold&(reviewed!=0)&(candidate==code);actual=eligible&hold&(reviewed==code)
            correct=int((selected&(reviewed==code)).sum());n=int(selected.sum());recall=correct/int(actual.sum());precision=correct/n if n else 0.
            validation.append({"code":code,"precision":precision,"recall":recall,"predicted":n})
            if n<20 or precision<.8 or recall<.3:good=False
        use=eligible&(labels==0)&(reviewed==0)&(candidate!=0)
        if good:result[use]=candidate[use]
        rows.append({"survey":int(sid),"status":"calibrated_candidate" if good else "validation_failed","validation":validation,"assigned":int(use.sum()) if good else 0})
    return result,rows

"""Acquire only the matched DTM and raw cloud needed by ride segmentation."""
import datetime,io,json,re,tempfile,zipfile
from pathlib import Path
import numpy as np
import requests
from voxel_mapper.survey import BASE
from voxel_mapper.public_evidence import sha

def candidates(catalogue,limit=3):
    if catalogue.get("count")!=len(catalogue.get("results",[])) or catalogue.get("count",0)>2000:
        raise ValueError("Incomplete catalogue")
    groups={}
    for row in catalogue["results"]:
        prod=row["product"]["id"];year=row["year"]["id"];tile=row["tile"]["id"]
        if prod not in ("national_lidar_programme_dtm","national_lidar_programme_point_cloud") or row["resolution"]["id"]!="1":continue
        if not re.fullmatch(r"20\d{2}",year) or not re.fullmatch(r"[A-Z]{2}\d{4}",tile):continue
        expected=f"{BASE}/{prod}/{year}/1/{tile}"
        if row["uri"]!=expected:raise ValueError("Unexpected advertised URI")
        group=groups.setdefault((year,tile),{})
        if prod in group:raise ValueError("Duplicate advertised product")
        group[prod]=expected
    return [(y,t,p) for (y,t),p in sorted(groups.items(),reverse=True) if len(p)==2][:limit]

def crop_dtm(archive,bounds,output,year,tile):
    import rasterio
    from rasterio.io import MemoryFile
    from rasterio.windows import from_bounds
    from shapely.geometry import box
    with zipfile.ZipFile(archive) as z:
        entries=[e for e in z.infolist() if e.filename.lower().endswith(".tif")]
        if len(entries)!=1 or entries[0].file_size>150000000:raise ValueError("Expected one bounded DTM")
        name=entries[0].filename
        m=re.fullmatch(r"DTM_"+tile+r"_(P_\d+)_(\d{8})_(\d{8})\.tif",name)
        if not m:raise ValueError("Survey member identity mismatch")
        sid,start,end=m.groups()
        start_date=datetime.datetime.strptime(start,"%Y%m%d").date();end_date=datetime.datetime.strptime(end,"%Y%m%d").date()
        if start_date.year!=int(year) or end_date<start_date:raise ValueError("Survey date mismatch")
        with MemoryFile(z.read(entries[0])) as memory,memory.open() as src:
            if src.crs is None or src.crs.to_epsg()!=27700 or src.res!=(1,1) or src.count!=1 or not box(*src.bounds).covers(box(*bounds)):
                raise ValueError("Native DTM coverage mismatch")
            win=from_bounds(*bounds,src.transform)
            if any(abs(v-round(v))>1e-7 for v in (win.row_off,win.col_off,win.width,win.height)):
                raise ValueError("Native DTM alignment mismatch")
            values=src.read(1,window=win,masked=True).astype(np.float32).filled(np.nan)
            if np.isfinite(values).mean()<.99:raise ValueError("Incomplete DTM")
            profile=src.profile.copy();profile.update(width=values.shape[1],height=values.shape[0],transform=src.window_transform(win),dtype="float32",nodata=-9999,compress="deflate")
            with rasterio.open(output,"w",**profile) as dest:dest.write(np.where(np.isfinite(values),values,-9999),1)
    return {"survey_id":sid,"survey_start":start,"survey_end":end,"archive_file":name}

def fetch_archive(url,path,budget):
    # Bounded stream, no invented URL or silent fallback to a different product.
    with requests.get(url,stream=True,timeout=(10,90)) as response:
        response.raise_for_status()
        size=0
        with path.open("wb") as f:
            for part in response.iter_content(1000000):
                size+=len(part)
                if size>budget:raise ValueError("Download byte budget exceeded")
                f.write(part)
    if not zipfile.is_zipfile(path):raise ValueError("Not a ZIP archive")

def acquire(catalogue,bounds,output,*,download=fetch_archive):
    from voxel_mapper.point_cloud import crop_archive
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    if (output/"lidar-evidence.json").exists():raise ValueError("Fresh acquisition required")
    (output/"national-survey-catalogue.json").write_text(json.dumps(catalogue,indent=2))
    attempts=[]
    def record(): (output/"acquisition-attempts.json").write_text(json.dumps(attempts,indent=2))
    for year,tile,products in candidates(catalogue):
        row={"year":year,"tile":tile,"products":products,"status":"attempting"};attempts.append(row);record()
        try:
            with tempfile.TemporaryDirectory(dir=output) as directory:
                stage=Path(directory);dtm=stage/"dtm.zip";cloud=stage/"cloud.zip"
                download(products["national_lidar_programme_dtm"],dtm,150000000)
                survey=crop_dtm(dtm,bounds,stage/"ea-national-dtm.tif",year,tile)
                download(products["national_lidar_programme_point_cloud"],cloud,768000000)
                selection={"filename":f'{tile}_{survey["survey_id"]}_{survey["survey_start"]}_{survey["survey_end"]}.laz'}
                path,details=crop_archive(cloud,selection,bounds,stage)
                report={"bounds_bng":list(bounds),"horizontal_crs":"EPSG:27700","vertical_datum":"ODN",
                    "survey":survey,"lineage_family":"environment-agency-"+survey["survey_id"],
                    "classified_cloud":details,"dtm_sha256":sha(stage/"ea-national-dtm.tif"),
                    "source_archives":{"dtm":sha(dtm),"point_cloud":sha(cloud)},"license":"OGL-3.0",
                    "attribution":"Contains Environment Agency information © Environment Agency and/or database right",
                    "world_blocks_changed":0}
                for name in ("ea-point-cloud.las","ea-national-dtm.tif"):
                    (stage/name).replace(output/name)
                (output/"lidar-evidence.json").write_text(json.dumps(report,indent=2))
                row["status"]="validated";record();return report
        except (requests.RequestException,ValueError,OSError,zipfile.BadZipFile,RuntimeError) as exc:
            row["status"]="unavailable";row["reason"]=str(exc);record()
    record()
    raise ValueError("No advertised DTM/cloud pair passed acquisition and survey identity checks")

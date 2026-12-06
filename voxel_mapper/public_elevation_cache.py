"""Bounded cache for unmodified Environment Agency public elevation rasters only.

Never pass a mixed source directory as cache_root. Cache hits preserve the
original acquisition timestamp; validation is identical for fresh and reused grids.
"""
import datetime as dt
import json
import shutil
import tempfile
from pathlib import Path
import numpy as np
from voxel_mapper.public_evidence import sha

SCHEMA="ea-public-elevation-v1"
MAX_BYTES=100_000_000

def validate_grid(path,bounds,surface):
    import rasterio
    from rasterio.transform import from_bounds
    x0,y0,x1,y1=bounds
    if path.is_symlink() or not path.is_file() or not 0<path.stat().st_size<=MAX_BYTES:
        raise ValueError("Invalid public elevation file")
    with rasterio.open(path) as ds:
        if ds.crs is None or ds.crs.to_epsg()!=27700 or ds.count!=1 or ds.shape!=(y1-y0,x1-x0) or ds.transform!=from_bounds(*bounds,x1-x0,y1-y0):
            raise ValueError("EA source does not match exact native grid")
        valid=np.isfinite(ds.read(1,masked=True).astype(float).filled(np.nan))
        if not surface and not valid.all():raise ValueError("Incomplete terrain; no synthetic terrain fallback")

def now():return dt.datetime.now(dt.timezone.utc)

def acquire_cached(cache_root,source,bounds,surface,fetch,*,max_age_days=7):
    if not 0<max_age_days<=3650:raise ValueError("Public cache age must be 1–3650 days")
    cache_root=Path(cache_root);source=Path(source)
    c=cache_root.resolve();s=source.resolve()
    if c==s or c in s.parents or s in c.parents:raise ValueError("Public cache must be isolated from mixed source directory")
    name="ea-dsm.tif" if surface else "ea-dtm.tif"
    dest=source/name
    if dest.exists() or dest.is_symlink():raise ValueError("Fresh elevation destination required")
    cache_root.mkdir(parents=True,exist_ok=True)
    if cache_root.is_symlink():raise ValueError("Public cache symlink rejected")
    raster=cache_root/name;manifest=cache_root/(name+".json")
    try:
        if manifest.is_symlink() or not manifest.is_file() or manifest.stat().st_size>8192:raise ValueError("Invalid public cache receipt")
        m=json.loads(manifest.read_text());age=(now()-dt.datetime.fromisoformat(m["created"])).total_seconds()/86400
        if m["schema"]!=SCHEMA or m["bounds"]!=list(bounds) or m["surface"] is not surface or not 0<=age<=max_age_days:raise ValueError("Public cache identity or age differs")
        validate_grid(raster,bounds,surface)
        if raster.stat().st_size!=m["bytes"] or sha(raster)!=m["sha256"]:raise ValueError("Public cache checksum differs")
        shutil.copyfile(raster,dest)
        return {"status":"hit","age_days":round(age,3)}
    except (OSError,ValueError,KeyError,TypeError,OverflowError):
        if dest.exists():dest.unlink()
    # Only the dedicated EA acquisition function may populate this cache.
    # A separate staging directory avoids capturing OS/NGD or mixed outputs.
    with tempfile.TemporaryDirectory(prefix="ea-public-",dir=cache_root) as tmp:
        stage=Path(tmp);fetch(bounds,stage,surface)
        fresh=stage/name;validate_grid(fresh,bounds,surface)
        m={"schema":SCHEMA,"bounds":list(bounds),"surface":surface,"created":now().isoformat(),"bytes":fresh.stat().st_size,"sha256":sha(fresh)}
        receipt=stage/"receipt.json";receipt.write_text(json.dumps(m,sort_keys=True))
        shutil.copyfile(fresh,dest)
        fresh.replace(raster);receipt.replace(manifest)
    return {"status":"miss","age_days":0}

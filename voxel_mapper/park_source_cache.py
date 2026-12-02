"""Opt-in, authenticated source snapshots for authorised local OS builds."""
import datetime as dt
import io,json,os,zipfile,hashlib
from pathlib import Path,PurePosixPath
from tools.os_export_crypto import encrypt,decrypt,MAX_BYTES
from voxel_mapper.public_evidence import sha
SCHEMA="voxel-source-cache-v1"
# Deliberately exclude API response pages, raw credentials, request URLs and
# arbitrary files. Only final merged source layers and bounded evidence receipts.
FILES={"config.json","ea-dtm.tif","ea-dsm.tif","ride-guide.geojson","ride-guide-receipt.json","tiger-water.geojson","tiger-water-receipt.json",
"os/acquisition-report.json","os/Topography_TopographicArea.geojson","os/Topography_TopographicLine.geojson","os/Topography_TopographicPoint.geojson",
"ngd/report.json","materials/document-report.json","materials/osm-surfaces.geojson","materials/osm-surfaces-receipt.json","materials/reviewed-materials.json","materials/ground-intensity.tif",
"transport/osm.geojson","transport/receipt.json","transport/reviewed-paint.json","bathymetry/catalogue.json"}
REQUIRED={"config.json","ea-dtm.tif","ea-dsm.tif","os/acquisition-report.json","os/Topography_TopographicArea.geojson","os/Topography_TopographicLine.geojson","os/Topography_TopographicPoint.geojson","ngd/report.json"}
def allowed(name):
    from voxel_mapper.ngd_park import ROLES
    return name in FILES or name in {"ngd/"+r+".geojson" for r in ROLES}
def now():return dt.datetime.now(dt.timezone.utc)
def create(source,dest,password,park,bounds):
    if dest.exists():raise ValueError("Cache destination already exists")
    if (source/"bathymetry/manifest.json").exists():raise ValueError("Registered bathymetry requires separate authorised storage; cannot omit it")
    entries={}
    for path in source.rglob("*"):
        if path.is_symlink():raise ValueError("Symlink in source snapshot")
        if not path.is_file():continue
        name=path.relative_to(source).as_posix()
        if allowed(name):entries[name]=path
    if not REQUIRED<=entries.keys():raise ValueError("Incomplete source snapshot")
    if sum(p.stat().st_size for p in entries.values())>MAX_BYTES:raise ValueError("Cache source byte budget exceeded")
    # Fail closed if a live credential is present even inside encrypted data.
    key=os.environ.get("OS_DATA_HUB_API_KEY","").encode()
    manifest={"schema":SCHEMA,"park":park,"bounds":list(bounds),"created":now().isoformat(),"files":{}}
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",zipfile.ZIP_DEFLATED,compresslevel=4) as z:
        for name,path in sorted(entries.items()):
            data=path.read_bytes()
            if key and key in data:raise ValueError("Credential in source cache")
            manifest["files"][name]={"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data)}
            z.writestr(name,data)
        z.writestr("manifest.json",json.dumps(manifest,sort_keys=True))
    dest.parent.mkdir(parents=True,exist_ok=True)
    payload=encrypt(buf.getvalue(),password)
    with dest.open("xb") as f:f.write(payload)
    dest.chmod(0o600)
    return manifest

def restore(cache,dest,password,park,bounds,*,max_age_days=7):
    if not 0<max_age_days<=30:raise ValueError("Cache age must be 1–30 days")
    if cache.stat().st_size>MAX_BYTES+49:raise ValueError("Cache byte budget exceeded")
    if dest.exists() and any(dest.iterdir()):raise ValueError("Fresh source destination required")
    clear=decrypt(cache.read_bytes(),password)
    with zipfile.ZipFile(io.BytesIO(clear)) as z:
        infos=z.infolist();names=[i.filename for i in infos]
        if len(names)!=len(set(names)) or sum(i.file_size for i in infos)>MAX_BYTES:raise ValueError("Invalid cache archive inventory")
        if "manifest.json" not in names:raise ValueError("Cache manifest missing")
        m=json.loads(z.read("manifest.json"));created=dt.datetime.fromisoformat(m["created"])
        age=(now()-created).total_seconds()/86400
        if m.get("schema")!=SCHEMA or m.get("park")!=park or m.get("bounds")!=list(bounds):raise ValueError("Cache identity mismatch")
        if not 0<=age<=max_age_days:raise ValueError("Cache expired; explicit fresh acquisition required")
        files=m["files"]
        if set(names)!=(set(files)|{"manifest.json"}) or not REQUIRED<=files.keys() or any(not allowed(n) for n in files):raise ValueError("Unexpected cache member")
        for name,record in files.items():
            data=z.read(name)
            if len(data)!=record["bytes"] or hashlib.sha256(data).hexdigest()!=record["sha256"]:raise ValueError("Cache source checksum mismatch")
        dest.mkdir(parents=True,exist_ok=True);dest.chmod(0o700)
        for name in files:
            p=dest/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(z.read(name));p.chmod(0o600)
    return {"status":"reused","age_days":round(age,3),"files":len(files),"source_cache_sha256":sha(cache),"mapping_requests":0,"source_created":m["created"],"source_hashes":{n:r["sha256"] for n,r in files.items()}}

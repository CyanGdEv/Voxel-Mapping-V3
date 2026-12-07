"""Automatic, independently encrypted MasterMap and NGD snapshots.

Only for licensed local/private storage. No raw pages or credentials are cached.
"""
import datetime as dt
import hashlib,io,json,os,re,shutil,tempfile,zipfile
from pathlib import Path
from tools.os_export_crypto import encrypt,decrypt,MAX_BYTES
from voxel_mapper.public_evidence import sha

SCHEMA="premium-os-source-v1"
MASTER_FILES={"acquisition-report.json","Topography_TopographicArea.geojson","Topography_TopographicLine.geojson","Topography_TopographicPoint.geojson"}

def authorised_environment(env=None):
    env=os.environ if env is None else env
    if env.get("GITHUB_ACTIONS")!="true":return True
    if env.get("RUNNER_ENVIRONMENT")!="self-hosted":return False
    try:return json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text())["repository"]["private"] is True
    except (OSError,ValueError,KeyError,TypeError):return False

def now():return dt.datetime.now(dt.timezone.utc)

def inventory(source,group,bounds):
    if group=="os":
        from tools.build_os_park import verify_os
        verify_os(source,bounds)
        return MASTER_FILES
    if group!="ngd":raise ValueError("Unknown cache group")
    from voxel_mapper.ngd_park import ROLES,load
    report=json.loads((source/"report.json").read_text())
    rows=report["collections"]
    if report.get("bounds_bng")!=list(bounds) or report.get("catalogue_status")!="available" or set(rows)!=set(ROLES):
        raise ValueError("NGD catalogue incomplete")
    if any(r["status"] not in ("complete","not_listed") for r in rows.values()):
        raise ValueError("NGD collection incomplete")
    if not any(r["status"]=="complete" for r in rows.values()):raise ValueError("NGD catalogue empty")
    layers,_=load(source.parent)
    return {"report.json"}|{role+".geojson" for role in layers}

class PremiumOSCache:
    def __init__(self,root,park,bounds,password,*,max_age_days=7,refresh=False):
        if not authorised_environment():raise ValueError("Premium cache requires authorised private storage")
        if not re.fullmatch(r"[a-z0-9-]+",park) or not 1<=max_age_days<=30 or len(password)<20:raise ValueError("Invalid premium cache configuration")
        self.root=Path(root);self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
        if self.root.is_symlink():raise ValueError("Premium cache symlink rejected")
        self.root.chmod(0o700)
        self.park=park;self.bounds=list(bounds);self.password=password;self.age=max_age_days;self.refresh=refresh
        self.identity=hashlib.sha256(json.dumps([SCHEMA,park,self.bounds],sort_keys=True).encode()).hexdigest()[:24]
    def path(self,group):
        if group not in ("os","ngd"):raise ValueError("Unknown cache group")
        return self.root/(self.park+"-"+group+"-"+self.identity+".enc")
    def _restore(self,file,source,group):
        if file.is_symlink() or not 49<=file.stat().st_size<=MAX_BYTES+49:raise ValueError("Invalid cache file")
        with zipfile.ZipFile(io.BytesIO(decrypt(file.read_bytes(),self.password))) as z:
            infos=z.infolist();names=[i.filename for i in infos]
            if len(names)!=len(set(names)) or sum(i.file_size for i in infos)>MAX_BYTES or "manifest.json" not in names:raise ValueError("Invalid cache inventory")
            m=json.loads(z.read("manifest.json"))
            if (m["schema"],m["park"],m["bounds"],m["group"])!=(SCHEMA,self.park,self.bounds,group):raise ValueError("Cache identity mismatch")
            age=(now()-dt.datetime.fromisoformat(m["created"])).total_seconds()/86400
            if not 0<=age<=self.age:raise ValueError("Cache expired")
            files=m["files"]
            from voxel_mapper.ngd_park import ROLES
            allowed=MASTER_FILES if group=="os" else {"report.json"}|{r+".geojson" for r in ROLES}
            if set(names)!=(set(files)|{"manifest.json"}) or not set(files)<=allowed:raise ValueError("Unexpected cache member")
            # Stage in the private run directory; never extract arbitrary paths.
            with tempfile.TemporaryDirectory(prefix="os-cache-restore-",dir=source.parent) as t:
                staged=Path(t)/group;staged.mkdir(mode=0o700)
                for name,r in files.items():
                    data=z.read(name)
                    if len(data)!=r["bytes"] or hashlib.sha256(data).hexdigest()!=r["sha256"]:raise ValueError("Cache checksum mismatch")
                    p=staged/name;p.write_bytes(data);p.chmod(0o600)
                if inventory(staged,group,self.bounds)!=set(files):raise ValueError("Cache source inventory mismatch")
                staged.rename(source)
        return {"status":"hit","requests":0,"age_days":round(age,3)}
    def _save(self,file,source,group):
        names=inventory(source,group,self.bounds)
        m={"schema":SCHEMA,"park":self.park,"bounds":self.bounds,"group":group,"created":now().isoformat(),"files":{}}
        key=os.environ.get("OS_DATA_HUB_API_KEY","").encode()
        if sum((source/n).stat().st_size for n in names)>MAX_BYTES:raise ValueError("Cache byte budget exceeded")
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,"w",zipfile.ZIP_DEFLATED,compresslevel=4) as z:
            for name in sorted(names):
                p=source/name
                if p.is_symlink():raise ValueError("Cache member symlink rejected")
                data=p.read_bytes()
                if key and key in data:raise ValueError("Credential in source cache")
                m["files"][name]={"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()}
                z.writestr(name,data)
            z.writestr("manifest.json",json.dumps(m,sort_keys=True))
        payload=encrypt(buffer.getvalue(),self.password)
        with tempfile.NamedTemporaryFile(dir=self.root,delete=False) as f:
            tmp=Path(f.name)
            try:f.write(payload);f.flush();os.fsync(f.fileno())
            except BaseException:tmp.unlink(missing_ok=True);raise
        try:os.replace(tmp,file)
        finally:tmp.unlink(missing_ok=True)
    def acquire(self,source,group,fetch):
        source=Path(source)
        if source.exists() or source.is_symlink():raise ValueError("Fresh premium source destination required")
        root=self.root.resolve();parent=source.parent.resolve()
        if root==parent or root in parent.parents or parent in root.parents:raise ValueError("Premium cache must be isolated from run source directory")
        file=self.path(group)
        if not self.refresh and file.exists():
            try:return self._restore(file,source,group)
            except (OSError,ValueError,KeyError,TypeError,OverflowError,zipfile.BadZipFile):pass
        if not os.environ.get("OS_DATA_HUB_API_KEY"):raise ValueError("Fresh OS acquisition requires credential")
        fetch()
        report=json.loads((source/("acquisition-report.json" if group=="os" else "report.json")).read_text())
        result={"status":"miss","requests":report.get("requests_made" if group=="os" else "requests")}
        try:self._save(file,source,group);result["saved"]=True
        except (OSError,ValueError,KeyError,TypeError,zipfile.BadZipFile):result["saved"]=False
        return result

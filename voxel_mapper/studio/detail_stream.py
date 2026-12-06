"""Local camera-driven detail from a verified regional Bedrock archive.

Open only a private disposable copy of the published database. Never open
the original staging database, modify the export or acquire provider data.
All methods are called on one dedicated executor thread.
"""
import base64,json,shutil,struct,tempfile,zipfile
from pathlib import Path
from collections import OrderedDict
import numpy as np
from voxel_mapper.public_evidence import sha
from .bedrock_storage import Database
from .phase55_native import palette,read_section,get_optional
from .regional_world import read_plan

MAX_EXTRACT=8*1024**3
MAX_MEMBERS=50000
MAX_CACHE=12

def chunk_volume(db,x,z,states):
    prefix=struct.pack("<ii",x,z)
    if db.get(prefix+b"\x2c")!=b"\x2a":raise ValueError("Unsupported detail chunk version.")
    result=np.zeros((16,384,16),dtype="<u2")
    for sy in range(-4,20):
        raw=get_optional(db,prefix+b"\x2f"+struct.pack("b",sy))
        if raw is not None:result[:,(sy+4)*16:(sy+5)*16,:]=read_section(raw,sy,states)
    return result

def with_halo(get,x,z,w,h):
    if not (0<=x<w and 0<=z<h):raise ValueError("Detail chunk outside verified extent.")
    out=np.zeros((18,384,18),dtype="<u2")
    out[1:17,:,1:17]=get(x,z)
    if x>0:out[0,:,1:17]=get(x-1,z)[15,:,:]
    if x+1<w:out[17,:,1:17]=get(x+1,z)[0,:,:]
    if z>0:out[1:17,:,0]=get(x,z-1)[:,:,15]
    if z+1<h:out[1:17,:,17]=get(x,z+1)[:,:,0]
    return out

class DetailSession:
    def __init__(self):
        self.db=None;self.temp=None;self.job=None;self.cache=OrderedDict()
    def close(self):
        if self.db is not None:self.db.close();self.db=None
        if self.temp is not None:self.temp.cleanup();self.temp=None
        self.job=None;self.cache.clear()
    def open(self,root,folder):
        self.close()
        root,folder=Path(root),Path(folder)
        m=json.loads((folder/"job.json").read_text())
        if m.get("status")!="completed" or m.get("request",{}).get("engine") not in ("regional-offline","regional-live"):
            raise ValueError("Detail streaming currently requires a completed regional Bedrock world.")
        plan=read_plan(root/"private-regional"/folder.name/"plan.json")
        receipt=json.loads((folder/"export-validation.json").read_text())
        archive=folder/"regional.mcworld"
        if (m.get("plan_sha256")!=plan["plan_sha256"] or receipt.get("plan_sha256")!=plan["plan_sha256"] or
            receipt.get("archive_roundtrip_passed") is not True or receipt.get("overlap_hash_agreement") is not True or
            receipt.get("chunks")!=plan["chunks"] or receipt.get("full_volume_voxels_checked")!=plan["chunks"]*98304 or
            receipt.get("output_sha256")!=sha(archive)):
            raise ValueError("Completed archive or validation receipt differs.")
        self.temp=tempfile.TemporaryDirectory(prefix="voxel-detail-",dir=root)
        try:
            dest=Path(self.temp.name);(dest/"db").mkdir()
            with zipfile.ZipFile(archive) as z:
                members=z.infolist()
                if len(members)>MAX_MEMBERS or len({m.filename for m in members})!=len(members):raise ValueError("Unsupported detail archive inventory.")
                files=[m for m in members if m.filename.startswith("db/") and not m.is_dir()]
                total=sum(m.file_size for m in files)
                if not files or total>MAX_EXTRACT or shutil.disk_usage(dest).free<total+512*1024**2:
                    raise ValueError("Insufficient private detail-cache storage.")
                for info in files:
                    name=info.filename[3:]
                    if not name or "/" in name or "\\" in name or name in (".","..") or ":" in name:
                        raise ValueError("Unsafe native database member.")
                    with z.open(info) as source,(dest/"db"/name).open("xb") as target:
                        shutil.copyfileobj(source,target,length=1024*1024)
            self.db=Database(dest/"db")
            self.states=palette();self.w=plan["width_m"]//16;self.h=plan["height_m"]//16
            self.job=folder.name
            return {"id":self.job,"width_chunks":self.w,"height_chunks":self.h,"min_y":-64,"height":384,
                    "palette_size":len(self.states),"max_resident_chunks":9}
        except BaseException:self.close();raise
    def volume(self,x,z):
        key=(x,z)
        if key not in self.cache:
            self.cache[key]=chunk_volume(self.db,x,z,self.states)
            if len(self.cache)>MAX_CACHE:self.cache.popitem(last=False)
        self.cache.move_to_end(key)
        return self.cache[key]
    def read(self,job,x,z):
        if job!=self.job or self.db is None:raise ValueError("Open the verified world detail session first.")
        if type(x) is not int or type(z) is not int:raise ValueError("Invalid detail chunk coordinate.")
        cells=with_halo(self.volume,x,z,self.w,self.h)
        return {"id":job,"x":x,"z":z,"encoding":"u16le-xyz-halo-v1","data":base64.b64encode(cells.tobytes()).decode("ascii")}

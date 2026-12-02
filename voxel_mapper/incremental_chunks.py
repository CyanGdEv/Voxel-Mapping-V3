"""Content-addressed native chunk reuse. Full volume verification remains mandatory."""
import hashlib,json,struct
from pathlib import Path
import numpy as np
from voxel_mapper.public_evidence import sha
SCHEMA="native-chunk-content-v1"
def digest(v,start):
    h=hashlib.sha256();h.update(struct.pack("<iiii",start,*v.shape));h.update(np.asarray(v,dtype="<u2",order="C").tobytes());return h.hexdigest()
def codec_identity(names,spec,version,biomes):
    data=json.dumps({"schema":SCHEMA,"palette":[spec(n) for n in names],"version":version,"biomes":hashlib.sha256(biomes).hexdigest()},sort_keys=True).encode()
    return hashlib.sha256(data).hexdigest()
def prior_records(world,report,work,meta,identity):
    from voxel_mapper.bedrock_patch import snapshot,extract_archive
    if world is None and report is None:return {},{},"cold"
    if world is None or report is None:raise ValueError("Both verified prior world and receipt required")
    old=json.loads(report.read_text())
    if old.get("archive_roundtrip_passed") is not True or old.get("output_sha256")!=sha(world):raise ValueError("Prior archive verification failed")
    for k in ("park","shape","bounds_bng","grid_transform","vertical_offset_m"):
        if old.get(k)!=meta.get(k):raise ValueError("Prior world registration differs")
    c=old.get("incremental_chunks",{})
    if c.get("codec_identity")!=identity or c.get("schema")!=SCHEMA:return {},{},"codec_changed"
    hashes=c.get("content_hashes",{})
    if len(hashes)!=old.get("chunks"):raise ValueError("Prior chunk receipt incomplete")
    extract_archive(world,work);records=snapshot(work)
    return records,hashes,"eligible"
def reusable(records,prefix,v,start,previous_hash,current_hash):
    if previous_hash!=current_hash:return None
    out={}
    for i in range(0,v.shape[1],16):
        key=prefix+b"\x2f"+struct.pack("b",(start+i)//16)
        if v[:,i:i+16,:].any():
            if key not in records:return None
            out[key]=records[key]
    for suffix in (b"\x2b",b"\x2c",b"\x36"):
        key=prefix+suffix
        if key not in records:return None
        out[key]=records[key]
    return out

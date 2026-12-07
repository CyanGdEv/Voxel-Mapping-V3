"""Air-only placement of independently reviewed original measured geometry."""
from collections import Counter
import numpy as np

ROLES={"ride_track","ride_support","ride_theming","ride_platform","queue_structure","building","vegetation","other"}

def plan(ledger,approval,arrays,block_ids,block_at):
    """Approval selects exact eligible cells and explicit materials; no guessing."""
    h,w=arrays["ground_y"].shape
    if h%16 or w%16:raise ValueError("Chunk aligned baseline required")
    if ledger.get("original_las_replayed") is not True or ledger.get("grid",{}).get("frame")!="production_baseline":
        raise ValueError("Replayed production grid required")
    gate={}
    for r in ledger["strict_gate"]["proposals"]:
        p=tuple(r["xyz"])
        if p in gate:raise ValueError("Duplicate gate cell")
        if r["status"]=="directly_supported_review_candidate" and r["supporting_source_ids"]==["survey"]:
            gate[p]=r
    records={}
    for r in ledger["records"]:
        p=tuple(r["xyz"])
        if p in records:raise ValueError("Duplicate ledger cell")
        records[p]=r
    approved={};counts=Counter()
    for row in approval:
        p=tuple(row["xyz"])
        if len(p)!=3 or any(type(i) is not int for i in p) or p in approved:
            raise ValueError("Unique integer approved cell required")
        approved[p]=row
    edits=[]
    for p,row in sorted(approved.items()):
        x,y,z=p;record=records.get(p);g=gate.get(p)
        if record is None or g is None or record["status"]!="direct_review_candidate" or record["unknown_returns"]!=0 or not record["original_source_indices"]:
            counts["unsupported_or_unreviewed"]+=1;continue
        labels=record["reviewed_roles"]
        if labels!=[[row["feature_id"],row["role"]]] or g["feature_id"]!=row["feature_id"] or row["role"] not in ROLES:
            counts["semantic_mismatch"]+=1;continue
        if not (0<=x<w and 0<=z<h and -64<=y<=319):
            counts["outside_grid"]+=1;continue
        if y<=int(arrays["ground_y"][z,x]):
            counts["ground_protected"]+=1;continue
        name=row["block"]
        # Explicit material, restricted to known full solid blocks. No guessed
        # rail, stair, fence or slab orientation from point occupancy.
        if name not in {"stone","stone_bricks","cobblestone","andesite","oak_planks","brick_block","sandstone","white_concrete","light_gray_concrete","gray_wool","white_wool"} or name not in block_ids:
            counts["unsupported_material"]+=1;continue
        if block_at(x,y,z)!=0:
            counts["occupied_protected"]+=1;continue
        edits.append((p,block_ids[name]));counts["approved_air_addition"]+=1
    edits.sort(key=lambda r:(r[0][2]//16*(w//16)+r[0][0]//16,r[0]))
    coords=np.asarray([p for p,_ in edits],np.int32).reshape(-1,3)
    blocks=np.asarray([v for _,v in edits],np.uint16)
    chunks=np.asarray([p[2]//16*(w//16)+p[0]//16 for p,_ in edits],np.int64)
    offsets=np.r_[0,np.cumsum(np.bincount(chunks,minlength=(h//16)*(w//16)))].astype(np.int64)
    return {"measured_xyz":coords,"measured_block":blocks,"measured_chunk_offsets":offsets},{
        "counts":dict(counts),"placed_voxels":len(edits),"existing_nonair_changed":0,
        "inferred_voxels":0,"unapproved_voxels_changed":0,"minecraft_client_tested":False}

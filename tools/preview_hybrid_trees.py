"""Create 20 hybrid custom trees and export a verified synthetic Bedrock world."""
import argparse,json
from pathlib import Path
import numpy as np
from voxel_mapper.hybrid_tree import generate
from voxel_mapper.public_evidence import sha
from tools.generate_surveyed_park import ID,NAMES,export
from tools.build_public_park import make_reference

SPECS=[("broadleaf",h,w) for h,w in [(7,7),(9,9),(10,13),(12,11),(13,15),(15,13),(16,17),(18,19),(20,17),(22,21)]]+[
("conifer",h,w) for h,w in [(8,5),(10,7),(12,7),(14,9),(15,7),(17,9),(18,11),(20,9),(22,11),(24,13)]]

def prepare(root):
    shape=(128,160);g=np.full(shape,63,np.int16)
    a={k:np.full(shape,-32768,np.int16) for k in ("roof_y","wall_top","seam_low","boundary_top","canopy_y","trunk_top")}
    a.update(ground_y=g,ground_material=np.full(shape,ID["grass_block"],np.uint16),roof_half=np.zeros(shape,bool),step_slabs=np.zeros(shape,bool),lowcover=np.zeros(shape,np.uint16))
    # Generous separation, simple stone inspection paths between rows.
    for z in (32,64,96):a["ground_material"][z-1:z+2,:]=ID["normal_stone_slab"] if False else ID["stone"]
    blocks={};rows=[]
    for i,(family,h,w) in enumerate(SPECS):
        b,r=generate(family,h,w,7310+i)
        if not b or min(r["log_blocks"],r["fence_blocks"],r["slab_blocks"])<=0:raise ValueError(f"Tree {i+1} failed hybrid morphology: {r}")
        x,z=16+32*(i%5),16+32*(i//5)
        for (dx,dy,dz),n in b.items():
            p=(x+dx,64+dy,z+dz)
            if p in blocks:raise ValueError("Overlapping demonstration trees")
            blocks[p]=n
        rows.append({**r,"tree":i+1,"origin_xyz":[x,64,z]})
    xyz=np.array(list(blocks),np.int32);ids=np.array([ID[blocks[tuple(p)]] for p in xyz],np.uint16)
    chunk=xyz[:,2]//16*(shape[1]//16)+xyz[:,0]//16;order=np.argsort(chunk,kind="stable")
    a.update(forest_xyz=xyz[order],forest_block=ids[order],forest_chunk_offsets=np.r_[0,np.cumsum(np.bincount(chunk,minlength=(shape[0]//16)*(shape[1]//16)))].astype(np.int64))
    packed=root/"packed";packed.mkdir(parents=True,exist_ok=False)
    np.savez_compressed(packed/"park.npz",**a)
    meta={"park":"Hybrid custom trees - 20 specimens","shape":list(shape),"ground_base_y":48,"spawn_xyz":[16,65,32],
          "native_palette":NAMES,"payload_sha256":sha(packed/"park.npz"),"trees":rows,
          "tree_blocks":len(blocks),"synthetic_preview":True,"minecraft_client_tested":False}
    (packed/"park.json").write_text(json.dumps(meta,indent=2))
    return meta

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    root=a.output;meta=prepare(root);ref=make_reference(root/"reference")
    result=export(root/"packed",root/"Hybrid_Custom_Trees_20.mcworld",root/"world",ref)
    print(json.dumps({"trees":len(meta["trees"]),"tree_blocks":meta["tree_blocks"],"verified_voxels":result["full_volume_voxels_checked"],"archive_roundtrip_passed":result["archive_roundtrip_passed"]}))
if __name__=="__main__":main()

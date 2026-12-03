"""Native-safe diff of old canopy shells and metric trees; retain unrelated edits."""
import json
from pathlib import Path
import numpy as np
from tools.generate_surveyed_park import chunk_volume,NAMES,native_block_spec
from voxel_mapper.feature_continuity import NativeBlocks
from voxel_mapper.public_evidence import sha


def prepare(old_packed,new_packed,native,output):
    old=dict(np.load(old_packed/'park.npz'));new=dict(np.load(new_packed/'park.npz'));meta=json.loads((new_packed/'park.json').read_text());base=meta['ground_base_y'];height,width=meta['shape'];reader=NativeBlocks(native);changed_columns=(old['canopy_y']!=new['canopy_y'])|(old['trunk_top']!=new['trunk_top']);z,x=np.where(changed_columns);chunks=set((z//16*(width//16)+x//16).tolist());chunks.update(np.flatnonzero(np.diff(new['forest_chunk_offsets'])>0).tolist());
    if 'forest_chunk_offsets' in old:chunks.update(np.flatnonzero(np.diff(old['forest_chunk_offsets'])>0).tolist())
    edits=[];conflicts=0
    for chunk in sorted(chunks):
        cx,cz=chunk%(width//16),chunk//(width//16);a,start=chunk_volume(old,cx,cz,base);b,start2=chunk_volume(new,cx,cz,base);assert start==start2;top=max(a.shape[1],b.shape[1]);a=np.pad(a,((0,0),(0,top-a.shape[1]),(0,0)));b=np.pad(b,((0,0),(0,top-b.shape[1]),(0,0)))
        for lx,ly,lz in zip(*np.where(a!=b)):
            xyz=[cx*16+int(lx),start+int(ly),cz*16+int(lz)];before,bs=native_block_spec(NAMES[int(a[lx,ly,lz])]);after,states=native_block_spec(NAMES[int(b[lx,ly,lz])]);actual,actualstates=reader.get(*xyz)
            if actual!=before or actualstates!=bs:conflicts+=1;continue
            if before==after and bs==states:continue
            edits.append({'xyz':xyz,'before':before,'before_states':bs,'after':after,'states':states,'kind':'observed_metric_forest_procedural_reconstruction'})
    report={'operation_family':'structures','edits':edits,'forest_generation':meta['forest_generation'],'native_conflicts_retained':conflicts,'source_hashes':{str(p):sha(p)for p in [old_packed/'park.npz',new_packed/'park.npz']},'limitations':meta['forest_generation']['limitations']};output.write_text(json.dumps(report,indent=2));print('Forest patch',len(edits),'native conflicts retained',conflicts,flush=True)

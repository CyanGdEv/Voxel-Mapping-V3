"""Bounded reviewed-patch palette experiment; never accepts new material labels."""
import argparse,json
from collections import Counter
from pathlib import Path
import numpy as np
from affine import Affine
from PIL import Image
from tools.audit_path_colours import collect_cells
from voxel_mapper.ground_preview import BLOCKS,INDEX
from voxel_mapper.public_evidence import sha


def prepare(base,archive,output):
    if output.exists():raise ValueError('Fresh output required')
    meta=json.loads((base/'sources.json').read_text())
    if sha(base/'sources.npz')!=meta['payload_sha256']:raise ValueError('Base identity mismatch')
    arrays=dict(np.load(base/'sources.npz',allow_pickle=False));original=arrays['ground'];tf=Affine(*meta['grid_transform'])
    cells,conflicts=collect_cells(archive);changes=[];withheld=Counter()
    # Chunk-aligned crop includes the registered Mutiny Bay train/validation patches.
    x0,z0,w,h=384,320,320,256
    ground=original[z0:z0+h,x0:x0+w].copy();before=ground.copy()
    for (_,east,north),(label,rgb) in cells.items():
        col,row=~tf*(east,north);col,row=int(np.floor(col)),int(np.floor(row));x,z=col-x0,row-z0
        if not(0<=x<w and 0<=z<h):withheld['outside_crop']+=1;continue
        if int(arrays['accepted_ground_labels'][row,col])!=label:withheld['reviewed_label_disagreement']+=1;continue
        if ground[z,x]==INDEX['water']:withheld['water_conflict']+=1;continue
        # Conservative image-quality screening heuristic; not calibrated shadow detection.
        if max(rgb)<55 or min(rgb)>235:withheld['dark_or_clipped_image']+=1;continue
        if label==7:
            # Existing reviewed brick identity retained. Bond accents are display-only.
            block='brick_block'if (col+2*row)%7 else'cobblestone'
        elif label==6:
            # Brightness chooses only between neutral stone display blocks.
            block='smooth_stone'if np.mean(rgb)>=150 else'stone_bricks'if np.mean(rgb)>=95 else'stone'
        elif label==8:block='gray_concrete'
        else:withheld['fine_material_unknown']+=1;continue
        previous=BLOCKS[int(ground[z,x])];ground[z,x]=INDEX[block]
        if previous!=block:changes.append({'source_xz':[col,row],'crop_xz':[x,z],'terrain_y':int(arrays['dtm_y'][row,col]),'before':previous,'after':block,'reviewed_label':label,'observed_rgb':list(rgb)})
    cropped={k:(v[z0:z0+h,x0:x0+w].copy()if v.shape==original.shape else v.copy())for k,v in arrays.items()}
    cropped['ground']=ground
    output.mkdir(parents=True);np.savez_compressed(output/'sources.npz',**cropped)
    meta.update(shape=[h,w],grid_transform=list(tf*Affine.translation(x0,z0))[:6],payload_sha256=sha(output/'sources.npz'),block_palette=BLOCKS,
        spawn_xyz=[w//2,int(cropped['dtm_y'][h//2,w//2])+3,h//2],source_crop_xz=[x0,z0],production_repair=False,model_inference=False)
    (output/'sources.json').write_text(json.dumps(meta,indent=2))
    layout={'name':'Mutiny Bay - Reviewed Material Trial','spawn_xyz':meta['spawn_xyz'],'direction_markers':False,'views':[{'title':'REVIEWED PATCH MATERIAL TRIAL','role':'ground','height_role':'dtm_y','points':False,'x_offset':0,'z_offset':0}]}
    (output/'layout.json').write_text(json.dumps(layout,indent=2))
    receipt={'schema':'unaccepted-reviewed-material-trial-v1','base_sha256':sha(base/'sources.npz'),'archive_sha256':sha(archive),'changed_surface_blocks':len(changes),'withheld':dict(withheld),'duplicate_conflicts':conflicts,'new_accepted_labels':0,'elevations_changed':0,'changes':changes,'limitations':['Palette and brick accents are experimental display styles, not measured paving patterns.','Brightness screen is heuristic; residual shadows/weathering remain.','Unknown paving stays unchanged. No whole-polygon extrapolation.','Ground-only cropped derivative; source world preserved.']}
    (output/'changes.json').write_text(json.dumps(receipt,indent=2))
    colours=np.array([[0,0,0],[80,145,55],[125,88,58],[100,75,50],[85,70,55],[150,140,125],[125,125,125],[135,135,135],[155,85,65],[75,75,75],[170,170,170],[185,185,185],[215,200,145],[50,100,180],[140,110,65],[105,105,105]],dtype='uint8')
    for name,a in [('before',before),('after',ground)]:Image.fromarray(colours[a]).resize((w*3,h*3),Image.Resampling.NEAREST).save(output/(name+'.png'))
    print(json.dumps({k:v for k,v in receipt.items()if k not in ('changes',)},indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('base','archive','output'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();prepare(a.base,a.archive,a.output)

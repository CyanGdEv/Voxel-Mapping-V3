"""Spatial Lab colour-region preview from reviewed RGB; no material inference."""
import argparse,json
from collections import Counter
from pathlib import Path
import numpy as np
from affine import Affine
from PIL import Image
from tools.audit_path_colours import collect_cells
from voxel_mapper.path_colour_regions import colour_regions,rgb_to_lab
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
    observations=[]
    for (_,east,north),(label,rgb) in cells.items():
        col,row=~tf*(east,north);col,row=int(np.floor(col)),int(np.floor(row));x,z=col-x0,row-z0
        if not(0<=x<w and 0<=z<h):withheld['outside_crop']+=1;continue
        if int(arrays['accepted_ground_labels'][row,col])!=label:withheld['reviewed_label_disagreement']+=1;continue
        if ground[z,x]==INDEX['water']:withheld['water_conflict']+=1;continue
        lab=rgb_to_lab(rgb)
        if lab[0]<25 or lab[0]>95:withheld['dark_or_clipped_image']+=1;continue
        if lab[1]<-8 and lab[2]>8:withheld['green_colour_contamination_candidate']+=1;continue
        if label not in (6,7,8):withheld['fine_material_unknown']+=1;continue
        observations.append((col,row,x,z,label,rgb))
    ids,centres=colour_regions([o[5]for o in observations])
    # Approximate diagnostic swatches; not measured Minecraft texture averages.
    swatches={'stone':(125,125,125),'stone_bricks':(135,135,135),'smooth_stone':(185,185,185),'brick_block':(155,85,65),'gray_concrete':(75,75,75)}
    region_rows=[]
    for i,centre in enumerate(centres):
        region_rows.append({'region':i,'pixels':int(np.count_nonzero(ids==i)),'centre_lab':centre.tolist()})
    for o,region in zip(observations,ids):
        col,row,x,z,label,rgb=o
        choices=['stone','stone_bricks','smooth_stone']if label==6 else['brick_block']if label==7 else['gray_concrete']
        block=min(choices,key=lambda name:float(np.sum((rgb_to_lab(swatches[name])-centres[region])**2)))
        previous=BLOCKS[int(ground[z,x])];ground[z,x]=INDEX[block]
        if previous!=block:changes.append({'source_xz':[col,row],'crop_xz':[x,z],'terrain_y':int(arrays['dtm_y'][row,col]),'before':previous,'after':block,'reviewed_label':label,'observed_rgb':list(rgb),'colour_region':int(region)})
    # Source/region overlay retains original positions, with only screened reviewed cells coloured.
    source=np.full((h,w,3),30,dtype='uint8');overlay=source.copy();region_colours=np.array([[245,90,80],[65,150,245],[240,190,60],[150,85,220]],dtype='uint8')
    for o,region in zip(observations,ids):
        _,_,x,z,_,rgb=o;source[z,x]=rgb;overlay[z,x]=region_colours[region]
    cropped={k:(v[z0:z0+h,x0:x0+w].copy()if v.shape==original.shape else v.copy())for k,v in arrays.items()}
    cropped['ground']=ground
    output.mkdir(parents=True);np.savez_compressed(output/'sources.npz',**cropped)
    meta.update(shape=[h,w],grid_transform=list(tf*Affine.translation(x0,z0))[:6],payload_sha256=sha(output/'sources.npz'),block_palette=BLOCKS,
        spawn_xyz=[w//2,int(cropped['dtm_y'][h//2,w//2])+3,h//2],source_crop_xz=[x0,z0],production_repair=False,model_inference=False)
    (output/'sources.json').write_text(json.dumps(meta,indent=2))
    layout={'name':'Mutiny Bay - RGB Colour Region Trial','spawn_xyz':meta['spawn_xyz'],'direction_markers':False,'views':[{'title':'RGB COLOUR REGION TRIAL','role':'ground','height_role':'dtm_y','points':False,'x_offset':0,'z_offset':0}]}
    (output/'layout.json').write_text(json.dumps(layout,indent=2))
    receipt={'schema':'unaccepted-lab-region-trial-v1','regions':region_rows,'screened_observations':len(observations),'base_sha256':sha(base/'sources.npz'),'archive_sha256':sha(archive),'changed_surface_blocks':len(changes),'withheld':dict(withheld),'duplicate_conflicts':conflicts,'new_accepted_labels':0,'elevations_changed':0,'changes':changes,'limitations':['No arbitrary accents. Colour clusters retain source pixel positions. Approximate display swatches are not measured texture colours.','Brightness screen is heuristic; residual shadows/weathering remain.','Unknown paving stays unchanged. No whole-polygon extrapolation.','Ground-only cropped derivative; source world preserved.']}
    (output/'changes.json').write_text(json.dumps(receipt,indent=2))
    colours=np.array([[0,0,0],[80,145,55],[125,88,58],[100,75,50],[85,70,55],[150,140,125],[125,125,125],[135,135,135],[155,85,65],[75,75,75],[170,170,170],[185,185,185],[215,200,145],[50,100,180],[140,110,65],[105,105,105]],dtype='uint8')
    for name,a in [('before',before),('after',ground)]:Image.fromarray(colours[a]).resize((w*3,h*3),Image.Resampling.NEAREST).save(output/(name+'.png'))
    for name,image in [('source-reviewed-rgb',source),('colour-regions',overlay)]:Image.fromarray(image).resize((w*3,h*3),Image.Resampling.NEAREST).save(output/(name+'.png'))
    print(json.dumps({k:v for k,v in receipt.items()if k not in ('changes',)},indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('base','archive','output'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();prepare(a.base,a.archive,a.output)

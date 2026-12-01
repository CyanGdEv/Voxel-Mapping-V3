"""Restore a registered, explicit material annotation over inferred paving fill."""
import hashlib
import json
from pathlib import Path
import cv2
import numpy as np
from voxel_mapper.path_palette_recipes import WEATHERED_ASPHALT
from voxel_mapper.public_evidence import sha


def weathered_choice(x,z):
    value=int.from_bytes(hashlib.blake2b(f'{x}:{z}:weathered-v1'.encode(),digest_size=8).digest(),'little')%10000/100
    for name,weight in WEATHERED_ASPHALT:
        value-=weight
        if value<0:return 'minecraft:'+name
    raise AssertionError('Invalid palette')


def prepare(annotation,registration,prior_plan,output):
    annotation,registration,prior_plan,output=map(Path,(annotation,registration,prior_plan,output))
    reg=json.loads(registration.read_text());prior=json.loads(prior_plan.read_text());rgb=cv2.cvtColor(cv2.imread(str(annotation)),cv2.COLOR_BGR2RGB).astype(np.int16)
    if reg.get('annotation_sha256') and sha(annotation)!=reg['annotation_sha256']:raise ValueError('Annotation provenance mismatch')
    if reg.get('inliers',156)<30 or reg.get('median_inlier_residual_m',0)>1.5:raise ValueError('Insufficient annotation alignment')
    # Purple paint, excluding legend/UI and uncoloured imagery. This is a label
    # mask only: annotated RGB is never used as classifier colour evidence.
    yy,xx=np.indices(rgb.shape[:2]);mask=((rgb[:,:,2]>rgb[:,:,0]+15)&(rgb[:,:,0]>rgb[:,:,1]+15)&(rgb[:,:,2]>110)&(yy>=430)&(yy<=960)&(xx>=125)&(xx<=400)).astype(np.uint8)
    mask=cv2.morphologyEx(mask,cv2.MORPH_CLOSE,np.ones((3,3),np.uint8))
    warped=cv2.warpPerspective(mask,np.array(reg['homography_annotation_to_grid']), (2048,1088),flags=cv2.INTER_NEAREST)>0
    edits=[]
    for e in prior['edits']:
        x,y,z=e['xyz'];gx=x-2304
        if e.get('shape')!='full' or not warped[z,gx]:continue
        new=weathered_choice(x,z)
        edits.append(dict(xyz=e['xyz'],before=e['after'],after=new,states={},shape='full',kind='explicit_weathered_asphalt_annotation_overrides_inferred_brick'))
    if not edits:raise ValueError('Annotation does not intersect inferred brick')
    report={'operation_family':'structures','edits':edits,'source_hashes':{str(p):sha(p)for p in (annotation,registration,prior_plan)},'palette':WEATHERED_ASPHALT,'geometry_changed':False,'scope':'Explicit purple central Towers Street weathered-asphalt strip; only previous full-ground brick trial edits are eligible','registration':reg,'limitations':['Source-relative alignment, not surveyed accuracy; boundary may differ by roughly 1–2 blocks.','No material classifier deployed; annotated RGB is used only to decode the explicit purple label.'],'priority':'Explicit area annotations override point-seeded same-polygon inference.'}
    output.write_text(json.dumps(report,indent=2));np.savez_compressed(output.with_suffix('.npz'),weathered_annotation_mask=warped);print('Weathered asphalt correction',len(edits))

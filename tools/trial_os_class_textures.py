"""OS-class display defaults on fixed geometry; no image-model material inference."""
import json
from pathlib import Path
from collections import Counter
import numpy as np
from voxel_mapper.path_palette_recipes import RECIPES,NATIVE_STATES
from voxel_mapper.path_textures import apply_palette_textures
from voxel_mapper.public_evidence import sha

def class_default(properties):
    group=str(properties.get('DescriptiveGroup',''));term=str(properties.get('DescriptiveTerm',''))
    if 'Step'in term or 'Bridge'in term or 'bridge'in term:return None
    if properties.get('Make')!='Manmade':return None
    if 'Road Or Track'in group:return 3
    if 'Path'in group or group=='General Surface':return 4
    return None

def prepare(survey,packed,bridge,output):
    from rasterio.features import rasterize
    from affine import Affine
    from voxel_mapper.ground_preview import BLOCKS
    meta=json.loads((packed/'sources.json').read_text());a=dict(np.load(packed/'sources.npz'));tf=Affine(*meta['grid_transform']);features=json.loads(survey.read_text())['features'];polygons=[];roles=Counter()
    # Same completed Gardens envelope used in the geometry preview.
    x0,z0,w,h=258,579,580,275
    for f in features:
        code=class_default(f['properties'])
        if code:polygons.append((f['geometry'],code));roles[f['properties']['DescriptiveGroup']]+=1
    labels=rasterize(polygons,out_shape=(h,w),transform=tf*Affine.translation(x0,z0),fill=255,dtype='uint8');paths=labels!=255;protected=np.zeros((h,w),bool)
    for x,z in json.loads(bridge.read_text())['all_deck_cells']:
        x,z=x-x0,z-z0
        if 0<=x<w and 0<=z<h:protected[max(0,z-2):z+3,max(0,x-2):x+3]=True
    for f in features:
        if 'Step'in str(f['properties'].get('DescriptiveTerm')):protected|=rasterize([(f['geometry'],1)],out_shape=(h,w),transform=tf*Affine.translation(x0,z0),all_touched=True,dtype='uint8').astype(bool)
    height=a['dtm_y'][z0:z0+h,x0:x0+w];r=apply_palette_textures(np.full((h,w),'unchanged',object),labels,paths,height,protected,RECIPES,origin=(2304+x0,z0));edits=[]
    for z,x in zip(*np.where(paths&~protected)):
        gx,gz=int(x+x0),int(z+z0);old=BLOCKS[int(a['ground'][gz,gx])]
        if old not in ('stone','stone_bricks','brick_block','gray_concrete','smooth_stone','cobblestone','light_gray_concrete'):continue
        name=r['blocks'][z,x];edits.append({'xyz':[gx+2304,int(a['dtm_y'][gz,gx]),gz],'before':'minecraft:'+old,'after':'minecraft:'+name,'states':NATIVE_STATES.get(name,{}),'palette_class':int(labels[z,x]),'procedural_weathering':bool(r['procedural_weathering'][z,x])})
    report={'edits':edits,'source_sha256':sha(survey),'packed_sha256':sha(packed/'sources.npz'),'method':'OS_class_display_defaults_only','image_model_used':False,'geometry_changed':False,'scope':'Gardens configured acquisition envelope','class_counts':dict(Counter(e['palette_class']for e in edits)),'material_policy':'Manmade roads asphalt; paths/general manmade stone; defaults only, not OS-verified material. Red/brown paving not inferable from these attributes.','protected_step_bridge_cells':int(protected.sum())}
    output.write_text(json.dumps(report,indent=2));print('candidates',len(edits),report['class_counts'])

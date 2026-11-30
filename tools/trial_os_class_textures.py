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

def prepare(survey,packed,bridge,output,*,full_park=False,disable_legacy_styles=False):
    from rasterio.features import rasterize
    from affine import Affine
    from voxel_mapper.ground_preview import BLOCKS
    meta=json.loads((packed/'sources.json').read_text());a=dict(np.load(packed/'sources.npz'));tf=Affine(*meta['grid_transform']);features=json.loads(survey.read_text())['features'];polygons=[];roles=Counter()
    # Same completed Gardens envelope used in the geometry preview.
    x0,z0,w,h=(0,0,meta['shape'][1],meta['shape'][0])if full_park else(258,579,580,275)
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
    reset_count=0
    if disable_legacy_styles:
        legacy=np.isin(a['accepted_ground_labels'],[6,7,8,9])
        for gz,gx in zip(*np.where(legacy)):
            x,z=int(gx-x0),int(gz-z0)
            if not(0<=x<w and 0<=z<h)or paths[z,x]:continue
            old=BLOCKS[int(a['ground'][gz,gx])]
            if old not in ('stone','stone_bricks','brick_block','gray_concrete','smooth_stone','cobblestone','light_gray_concrete'):continue
            edits.append({'xyz':[int(gx+2304),int(a['dtm_y'][gz,gx]),int(gz)],'before':'minecraft:'+old,'after':'minecraft:stone','states':{},'palette_class':0,'procedural_weathering':False,'reason':'legacy_material_style_disabled_outside_OS_surface_coverage; neutral_stone_fallback_only'});reset_count+=1
    report={'edits':edits,'legacy_style_reset_cells':reset_count,'legacy_material_styling_disabled':disable_legacy_styles,'training_evidence_preserved':True,'source_sha256':sha(survey),'packed_sha256':sha(packed/'sources.npz'),'method':'OS_class_display_defaults_only','image_model_used':False,'geometry_changed':False,'scope':'full_cached_park_grid'if full_park else'Gardens configured acquisition envelope','class_counts':dict(Counter(e['palette_class']for e in edits)),'material_policy':'Manmade roads asphalt; paths/general manmade stone; defaults only, not OS-verified material. Red/brown paving not inferable from these attributes.','protected_step_bridge_cells':int(protected.sum())}
    output.write_text(json.dumps(report,indent=2));print('candidates',len(edits),report['class_counts'])

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('survey','packed','bridge','output'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--scope',choices=('gardens','park'),default='park')
    parser.add_argument('--keep-legacy-material-styles',action='store_true')
    args=parser.parse_args();prepare(args.survey,args.packed,args.bridge,args.output,full_park=args.scope=='park',disable_legacy_styles=not args.keep_legacy_material_styles)

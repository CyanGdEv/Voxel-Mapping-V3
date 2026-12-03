"""User-corrected area materials take priority over point-seeded brick fill."""
import json
from pathlib import Path
import numpy as np
from affine import Affine
from rasterio.features import rasterize
from shapely.geometry import shape,box,mapping
from voxel_mapper.feature_continuity import NativeBlocks
from voxel_mapper.public_evidence import sha
from tools.restore_annotated_paving import weathered_choice


def prepare(config,areas,packed,native,output):
    cfg=json.loads(config.read_text());features=json.loads(areas.read_text())['features'];meta=json.loads((packed/'sources.json').read_text());a=np.load(packed/'sources.npz');ground=a['dtm_y'];h,w=meta['shape'];tf=Affine(*meta['grid_transform']);envelope=box(*cfg['gardens_envelope_bng']);routes=set(cfg['weathered_route_toids']);geoms=[];used=[]
    for f in features:
        p=f['properties'];group=str(p.get('DescriptiveGroup',''))
        if p.get('Make')!='Manmade' or not any(s in group for s in ['Road Or Track','General Surface','Path']):continue
        g=shape(f['geometry'])
        scope=g if p['TOID']in routes else g.intersection(envelope)
        if scope.is_empty:continue
        geoms.append((mapping(scope),1));used.append(p['TOID'])
    mask=rasterize(geoms,out_shape=(h,w),transform=tf,dtype='uint8').astype(bool)
    exclusions=[(f['geometry'],1)for f in features if any(s in str(f['properties'].get('DescriptiveGroup',''))for s in ['Building','Inland Water'])]
    mask&=~rasterize(exclusions,out_shape=(h,w),transform=tf,dtype='uint8').astype(bool)
    reader=NativeBlocks(native);edits=[];retained=0
    full={'minecraft:'+n for n in ['stone','andesite','polished_andesite','cobblestone','stone_bricks','cracked_stone_bricks','mossy_stone_bricks','brick_block','hardened_clay','polished_granite','acacia_planks','gray_concrete','gray_wool','light_gray_concrete','smooth_stone','gravel','packed_mud','brown_terracotta','mud_bricks']}
    for z,x in zip(*np.where(mask)):
        xyz=[int(x)+2304,int(ground[z,x]),int(z)];old,states=reader.get(*xyz)
        # Existing full paving only: grass, plants, water, foundations and
        # partial steps do not become paving because an envelope covers them.
        if old not in full or states:retained+=1;continue
        new=weathered_choice(xyz[0],xyz[2])
        if new!=old:edits.append(dict(xyz=xyz,before=old,after=new,states={},shape='full',kind='explicit_gardens_lakeside_weathered_asphalt_override'))
    report={'operation_family':'structures','edits':edits,'user_area_override':cfg,'OS_features_intersected':used,'non_paving_or_partial_cells_retained':retained,'geometry_changed':False,'source_hashes':{str(p):sha(p)for p in [config,areas,packed/'sources.npz']},'limitations':['Gardens operational envelope follows the existing acquisition extent, not a surveyed garden boundary.','Partial steps retain their existing geometry and material.','No classifier or new aerial training labels are used.']}
    output.write_text(json.dumps(report,indent=2));np.savez_compressed(output.with_suffix('.npz'),scope_mask=mask);print('Weathered override',len(edits),'edits',len(used),'OS areas',flush=True)

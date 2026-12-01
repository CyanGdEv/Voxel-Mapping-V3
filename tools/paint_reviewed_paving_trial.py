"""Texture-only brick trial from human samples on fixed connected OS polygons."""
import json,heapq,hashlib
from pathlib import Path
from collections import Counter
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.feature_continuity import NativeBlocks
from voxel_mapper.path_palette_recipes import RECIPES

def brick_choice(x,z,shape='full'):
    choices=RECIPES[1] if shape=='full' else [('brick_slab' if shape=='slab' else 'brick_stairs',70),('polished_granite_slab' if shape=='slab' else 'polished_granite_stairs',20),('acacia_slab' if shape=='slab' else 'acacia_stairs',10)]
    value=int.from_bytes(hashlib.blake2b(f'{x}:{z}:brick-paint-v1'.encode(),digest_size=8).digest(),'little')%100
    for name,weight in choices:
        value-=weight
        if value<0:return 'minecraft:'+name
    raise AssertionError('Palette weights do not sum to100')

def connected_fill(mask,seeds):
    """Four-connected same-polygon fill; never close holes or jump components."""
    distance=np.full(mask.shape,np.inf);queue=[]
    for z,x in seeds:
        if mask[z,x]:distance[z,x]=0;heapq.heappush(queue,(0,z,x))
    while queue:
        d,z,x=heapq.heappop(queue)
        if d!=distance[z,x]:continue
        for nz,nx in [(z-1,x),(z+1,x),(z,x-1),(z,x+1)]:
            if 0<=nz<mask.shape[0] and 0<=nx<mask.shape[1] and mask[nz,nx] and d+1<distance[nz,nx]:distance[nz,nx]=d+1;heapq.heappush(queue,(d+1,nz,nx))
    return np.isfinite(distance),distance

def prepare(reviews,os_areas,packed,native,output,*,navigation=()):
    from affine import Affine
    from rasterio.features import rasterize
    from shapely.geometry import shape,mapping,Point
    from scipy.spatial import cKDTree
    from voxel_mapper.material_training_policy import active_policy
    review=json.loads(reviews.read_text());policy=active_policy()
    if policy.get('brick_polygon_trial_superseded'):raise ValueError('Broad brick polygon trial superseded by explicit Gardens/lakeside weathered-asphalt area corrections')
    if sha(reviews)!=policy.get('painting_trial_review_manifest_sha256',policy.get('active_reviewed_sample_manifest_sha256')):raise ValueError('Latest explicit user review required')
    if any(r.get('reviewer')!='user' or r.get('accepted_training_label') is not True or r['reviewed_appearance']!='brick' for r in review['reviews']):raise ValueError('Only confirmed brick samples may seed this trial')
    meta=json.loads((packed/'sources.json').read_text());a=np.load(packed/'sources.npz');ground=a['dtm_y'];tf=Affine(*meta['grid_transform']);h,w=meta['shape'];reader=NativeBlocks(native);byid={}
    for r in review['reviews']:byid.setdefault(r['TOID'],[]).append(r)
    features=json.loads(os_areas.read_text())['features'];byfeature={f['properties']['TOID']:f for f in features};exclude_geoms=[(f['geometry'],1) for f in features if any(s in str(f['properties'].get('DescriptiveGroup')) for s in ['Building','Inland Water'])]
    exclusion=rasterize(exclude_geoms,out_shape=(h,w),transform=tf,dtype='uint8').astype(bool);paint=np.zeros((h,w),bool);observed=np.zeros((h,w),bool);rows=[];distance=np.full((h,w),np.nan,np.float32)
    for toid,seeds in byid.items():
        f=byfeature[toid];p=f['properties'];g=shape(f['geometry'])
        if not g.is_valid or p.get('Make')!='Manmade' or not any(k in str(p.get('DescriptiveGroup')) for k in ['General Surface','Path','Road Or Track']):raise ValueError('Reviewed source is not valid OS paving')
        # Original geometry is rasterized unchanged; exclusion is material scope.
        mask=rasterize([(f['geometry'],1)],out_shape=(h,w),transform=tf,dtype='uint8').astype(bool)&~exclusion;zz,xx=np.where(mask);tree=cKDTree(np.column_stack([xx+.5,zz+.5]));points=[];snaps=[]
        for r in seeds:
            point=Point(r['easting_sample'],r['northing_sample'])
            if not g.covers(point):raise ValueError('Reviewed source coordinate outside its OS feature')
            x,z=~tf*(point.x,point.y);d,index=tree.query([x,z])
            if d>1.:raise ValueError('Reviewed seed cannot map to an interior voxel within1m')
            sx,sz=int(xx[index]),int(zz[index]);points.append((sz,sx));observed[sz,sx]=True;snaps.append(float(d))
        filled,dist=connected_fill(mask,points);paint|=filled;distance[filled]=dist[filled];rows.append({'TOID':toid,'source_geometry_sha256':hashlib.sha256(json.dumps(f['geometry'],sort_keys=True).encode()).hexdigest(),'confirmed_sample_points':len(seeds),'seed_snap_distance_m':snaps,'eligible_polygon_cells':int(mask.sum()),'inferred_connected_fill_cells':int(filled.sum()),'unseeded_component_cells_retained':int((mask&~filled).sum()),'max_fill_distance_m':float(dist[filled].max())})
    full={'minecraft:'+n for n in ['grass_block','dirt','coarse_dirt','dirt_with_roots','stone','andesite','polished_andesite','cobblestone','stone_bricks','cracked_stone_bricks','mossy_stone_bricks','brick_block','hardened_clay','polished_granite','acacia_planks','gray_concrete','gray_wool','light_gray_concrete','smooth_stone','gravel','packed_mud','brown_terracotta','mud_bricks','brown_mushroom_block']};edits={};counts=Counter()
    for z,x in zip(*np.where(paint)):
        xyz=(int(x)+2304,int(ground[z,x]),int(z));old,states=reader.get(*xyz)
        if old not in full or (states and old!='minecraft:brown_mushroom_block'):counts['non_full_or_non_ground_material_retained']+=1;continue
        new=brick_choice(xyz[0],xyz[2])
        if old!=new or states:edits[xyz]={'xyz':list(xyz),'before':old,'after':new,'states':{},'kind':'reviewed_brick_anchor_texture' if observed[z,x] else 'inferred_same_OS_polygon_brick_texture','shape':'full'}
    # Only already placed mapped steps may change to shape-equivalent brick
    # variants; no new stairs/slabs, orientation changes or height changes.
    for receipt in navigation:
        data=json.loads(receipt.read_text());placed=data.get('placed_transitions',[])+[e for e in data.get('edits',[]) if e.get('kind')=='mapped_step_DTM_transition_candidate']
        for e in placed:
            x,y,z=e['xyz'];gx=x-2304
            if not 0<=gx<w or not 0<=z<h or not paint[z,gx]:continue
            old,states=reader.get(x,y,z);shape='slab' if old.endswith('_slab') else 'stairs' if old.endswith('_stairs') else None
            if shape is None:continue
            properties={k:v for k,v in states.items() if k in ('minecraft:vertical_half','top_slot_bit','weirdo_direction','upside_down_bit')};new=brick_choice(x,z,shape)
            if old!=new:edits[(x,y,z)]={'xyz':[x,y,z],'before':old,'after':new,'states':properties,'before_states':states,'kind':'shape_preserving_brick_step_texture','shape':shape}
    np.savez_compressed(output.with_suffix('.npz'),paint_mask=paint,confirmed_seed_cells=observed,support_distance_m=distance)
    report={'operation_family':'structures','edits':list(edits.values()),'features':rows,'confirmed_reviewed_points':len(review['reviews']),'paint_scope':'Eight user-anchored OS paving polygons; wider connected fill inferred, not verified whole polygons','world_geometry_changed':False,'accepted_training_labels_expanded':False,'counts':dict(counts),'full_palette':RECIPES[1],'slab_and_stair_palette':'70%brick,20%polished granite,10%acacia; terracotta has no supported slab/stair so its30% maps to brick variants','source_hashes':{str(p):sha(p) for p in [reviews,os_areas,packed/'sources.npz',*navigation]},'limitations':['Test uses explicit human brick labels, not a partial classifier deployed park-wide.','Only connected same-polygon uncertain regions are completed. Large mixed-material polygons may be overgeneralized and need inspection.','Original OS holes, unseeded components, water, buildings, air and non-full surface geometry retained.','Brick recipe is a user-selected display pattern; exact brick colour was not independently surveyed.','No automatic weathered-asphalt inference is introduced by this brick-only trial.']}
    output.write_text(json.dumps(report,indent=2));print('Painting cells',int(paint.sum()),'edits',len(edits),'features',len(rows),'shapes',dict(Counter(e['shape']for e in edits.values())),flush=True)

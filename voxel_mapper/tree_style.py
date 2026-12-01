"""Temporary single-style lock from the user's slender tiered tree reference."""
import json
from functools import lru_cache
from pathlib import Path
import numpy as np
from voxel_mapper.forest_algorithm import generate


def active_style():
    p=Path(__file__).resolve().parents[1]/'configs/tree_style.json';cfg=json.loads(p.read_text())
    if cfg['active_style']not in ['slim_layered_fence','reference_world_catalog']or cfg['allowed_styles']!=[cfg['active_style']]:raise ValueError('Only the current user-approved tree reference set is enabled')
    return cfg


def reference_tree(height,observed_width,seed):
    cfg=active_style()
    if cfg['active_style']=='reference_world_catalog':
        from voxel_mapper.tree_reference_catalog import render
        return render(height,observed_width,seed,cfg)
    width=min(int(observed_width),cfg['maximum_crown_width_m'],max(3,int(round(height*cfg['crown_width_height_ratio']))));blocks,nodes,width=_cached_reference(height,width,int(seed)%8,cfg['trunk_block'],cfg['foliage_block'],cfg['maximum_crown_width_m'],cfg.get('foliage_growth_radius_m',0),cfg.get('tier_vertical_radius_ratio',.065),cfg.get('cover_upper_branches',False));return blocks.copy(),nodes,width


@lru_cache(maxsize=512)
def _cached_reference(height,width,variant,trunk_block,foliage_block,crown_cap,growth_radius,tier_radius_ratio,cover_branches):
    raw,nodes=generate(('spruce',height,width),7310+variant)
    count=max(2,min(5,int(round(height/4))));centres=np.linspace(max(2,height*.32),height-1,count);radius=max(.8,min(2.6,height*tier_radius_ratio));blocks={}
    for p,name in raw.items():
        x,y,z=p
        if abs(x)>(crown_cap-1)/2 or abs(z)>(crown_cap-1)/2:continue
        if name.endswith('_leaves'):
            if np.min(np.abs(centres-y))<=radius:blocks[p]=foliage_block
        elif abs(x)<=width/2 and abs(z)<=width/2:blocks[p]=trunk_block
    if growth_radius:
        # Grow rounded, uneven leaf masses out from foliage and upper branches.
        # The observed crown/height envelope is enforced again by fit_tree.
        seeds=[p for p,name in blocks.items()if name==foliage_block or cover_branches and p[1]>=max(2,int(height*.28))]
        leaves=set(p for p,name in blocks.items()if name==foliage_block)
        offsets=[(dx,dy,dz)for dx in range(-growth_radius,growth_radius+1)for dy in range(-growth_radius,growth_radius+1)for dz in range(-growth_radius,growth_radius+1)if dx*dx+dy*dy+dz*dz<=2*growth_radius*growth_radius]
        for x,y,z in seeds:
            for dx,dy,dz in offsets:
                q=(x+dx,y+dy,z+dz);qx,qy,qz=q
                if not 2<=qy<height or abs(qx)>(crown_cap-1)/2 or abs(qz)>(crown_cap-1)/2:continue
                radial=max(1.,(width/2+.8)*(1-.66*qy/height)+.35*np.sin(qy*.9+variant))
                if qx*qx+qz*qz>(radial+.6)**2:continue
                rough=((qx*73856093)^(qy*19349663)^(qz*83492791)^variant)%100
                if rough<88:leaves.add(q)
        wood={p:name for p,name in blocks.items()if name==trunk_block};blocks={p:foliage_block for p in leaves};blocks.update(wood)
    # A thin continuous fence stem keeps the reference silhouette and joins
    # separated foliage tiers. No log columns or slab roots are introduced.
    for y in range(height):blocks[(0,y,0)]=trunk_block
    return blocks,nodes,width

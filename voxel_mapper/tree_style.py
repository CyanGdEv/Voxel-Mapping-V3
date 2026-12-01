"""Temporary single-style lock from the user's slender tiered tree reference."""
import json
from pathlib import Path
import numpy as np
from voxel_mapper.forest_algorithm import generate


def active_style():
    p=Path(__file__).resolve().parents[1]/'configs/tree_style.json';cfg=json.loads(p.read_text())
    if cfg['allowed_styles']!=['slim_layered_fence']or cfg['active_style']!='slim_layered_fence':raise ValueError('Only the approved reference tree style is enabled')
    return cfg


def reference_tree(height,observed_width,seed):
    cfg=active_style();width=min(int(observed_width),cfg['maximum_crown_width_m'],max(3,int(round(height*cfg['crown_width_height_ratio']))));raw,nodes=generate(('spruce',height,width),seed)
    count=max(2,min(5,int(round(height/4))));centres=np.linspace(max(2,height*.32),height-1,count);radius=max(.65,min(1.6,height*.065));blocks={}
    for p,name in raw.items():
        x,y,z=p
        if name.endswith('_leaves'):
            if np.min(np.abs(centres-y))<=radius:blocks[p]=cfg['foliage_block']
        elif abs(x)<=width/2 and abs(z)<=width/2:blocks[p]=cfg['trunk_block']
    # A thin continuous fence stem keeps the reference silhouette and joins
    # separated foliage tiers. No log columns or slab roots are introduced.
    for y in range(height):blocks[(0,y,0)]=cfg['trunk_block']
    return blocks,nodes,width

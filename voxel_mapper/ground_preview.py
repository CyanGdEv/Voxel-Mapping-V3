"""Render-only natural ground styles, separate from accepted material labels.

Mapped surfaces and reviewed masks can guide a preview. Nominal widths, woodland
floor/background styles and support fill never become supervised training labels.
"""
import math
import re

import numpy as np

BLOCKS = ['air','grass_block','dirt','coarse_dirt','mud','gravel','stone',
          'stone_bricks','brick_block','gray_concrete','light_gray_concrete',
          'smooth_stone','sand','water','oak_planks','cobblestone']
INDEX = {name:i for i,name in enumerate(BLOCKS)}
# Reuse the production class/material distinction, with a Bedrock name alias.
from .ground_surface import SURFACE_CLASSES, DEFAULT_BLOCKS
REVIEWED = {code:DEFAULT_BLOCKS[label].split(':',1)[1] for code,label in SURFACE_CLASSES.items()if label in DEFAULT_BLOCKS}
REVIEWED = {code:('brick_block'if name=='bricks'else name) for code,name in REVIEWED.items()}
REVIEWED[9] = 'smooth_stone'  # Generic paving display, not a fine material label.

SURFACES = {'asphalt':'gray_concrete','concrete':'light_gray_concrete',
    'concrete:plates':'light_gray_concrete','paving_stones':'stone_bricks',
    'sett':'cobblestone','cobblestone':'cobblestone','gravel':'gravel',
    'fine_gravel':'gravel','compacted':'gravel','dirt':'dirt','earth':'dirt',
    'ground':'coarse_dirt','unpaved':'coarse_dirt','mud':'mud','grass':'grass_block',
    'sand':'sand','wood':'oak_planks','paved':'smooth_stone'}


def path_style(tags):
    """Published width if bounded/parseable; otherwise explicit nominal style."""
    road=tags.get('highway')
    if road not in ('footway','path','pedestrian','steps','track','service','tertiary','unclassified','living_street'):return None
    if tags.get('bridge')not in(None,'no')or tags.get('tunnel')not in(None,'no','building_passage'):return None
    try:elevated=float(tags.get('layer',0))>0
    except (TypeError,ValueError):elevated=False
    if elevated:return None
    raw=str(tags.get('width',''));match=re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*(?:m)?\s*',raw)
    width=float(match[1])if match else None
    published=width is not None and math.isfinite(width)and .5<=width<=20
    if not published:width=5. if road in('service','tertiary','unclassified','living_street')else 3.
    surface=tags.get('surface');block=SURFACES.get(surface,'smooth_stone')
    return {'width_m':width,'width_source':'published'if published else 'nominal_preview',
        'block':block,'material_source':'published_surface_tag'if surface in SURFACES else 'generic_paving_preview',
        'accepted_training_label':False}


def fill_ground_support(chunk,heights,base_y,stone_id):
    """Artificial solid support below DTM; no measured geology/soil-depth claim."""
    yy=np.asarray(heights).T;valid=yy!=-32768
    if not -64<=base_y<320 or np.any(yy[valid]<base_y)or np.any(yy[valid]>=320):raise ValueError('Bounded ground support required')
    if not valid.any():return
    for cy in range(base_y//16,int(yy[valid].max())//16+1):
        section=chunk.blocks.get_sub_chunk(cy).copy();y=np.arange(16)[None,:,None]+16*cy
        take=valid[:,None,:]&(y>=base_y)&(y<yy[:,None,:])
        section[take]=stone_id;chunk.blocks.add_sub_chunk(cy,section)

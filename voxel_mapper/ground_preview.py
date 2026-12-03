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


def water_multipolygons(elements):
    """Assemble complete OSM water relations, preserving islands and openings.

    Never close incomplete rings, snap endpoints, infer missing members or use
    a historical boundary to complete a present-day one. Malformed relations
    are reported as withheld in full, rather than partly filled.
    """
    from shapely.geometry import MultiLineString, MultiPolygon, Polygon, mapping
    from shapely.ops import polygonize_full
    from shapely.errors import GEOSException

    features, withheld = [], []
    for element in elements:
        tags = element.get('tags', {})
        if (element.get('type') != 'relation'
                or tags.get('type') != 'multipolygon'
                or not (tags.get('natural') == 'water'
                        or tags.get('waterway') == 'riverbank'
                        or tags.get('landuse') == 'reservoir')):
            continue
        identity = 'relation/' + str(element['id'])
        try:
            lines = {'outer': [], 'inner': []}
            members = element.get('members', [])
            if not members or len(members) > 10000:
                raise ValueError('Missing or excessive members')
            seen = set()
            for member in members:
                if member.get('type') != 'way' or member.get('role') not in lines:
                    raise ValueError('Unsupported water relation member/role')
                key = member['ref']
                if key in seen:
                    raise ValueError('Duplicate member')
                seen.add(key)
                geometry = member.get('geometry', [])
                if not 2 <= len(geometry) <= 100000:
                    raise ValueError('Missing or excessive member geometry')
                coords = [(point['lon'], point['lat']) for point in geometry]
                if any(not math.isfinite(x) or not math.isfinite(y)
                       or not -180 <= x <= 180 or not -90 <= y <= 90
                       for x, y in coords):
                    raise ValueError('Invalid geographic coordinates')
                lines[member['role']].append(coords)
            rings = {}
            for role, segments in lines.items():
                if not segments:
                    rings[role] = []
                    continue
                polygons, cuts, dangles, invalid = polygonize_full(MultiLineString(segments))
                if not cuts.is_empty or not dangles.is_empty or not invalid.is_empty:
                    raise ValueError('Incomplete or invalid ' + role + ' rings')
                rings[role] = list(polygons.geoms)
                # Nested same-role rings are ambiguous and cannot be silently
                # converted to the opposite role by polygonize.
                if any(p.interiors for p in rings[role]):
                    raise ValueError('Nested same-role rings')
            if not rings['outer']:
                raise ValueError('Missing outer ring')
            holes = [[] for _ in rings['outer']]
            for inner in rings['inner']:
                parents = [i for i, outer in enumerate(rings['outer'])
                           if outer.contains(inner)]
                if len(parents) != 1:
                    raise ValueError('Inner ring lacks one enclosing outer')
                holes[parents[0]].append(list(inner.exterior.coords))
            parts = [Polygon(outer.exterior.coords, holes[i])
                     for i, outer in enumerate(rings['outer'])]
            result = parts[0] if len(parts) == 1 else MultiPolygon(parts)
            if result.is_empty or not result.is_valid:
                raise ValueError('Invalid assembled water geometry')
            features.append({'type': 'Feature', 'id': identity,
                             'properties': dict(tags), 'geometry': mapping(result)})
        except (ValueError, KeyError, TypeError, GEOSException) as error:
            withheld.append({'source_feature': identity, 'reason': str(error)})
    return features, withheld

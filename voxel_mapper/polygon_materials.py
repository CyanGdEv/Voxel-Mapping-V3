"""Spatially scoped material evidence, never blanket polygon material labels."""
from collections import Counter

OSM_MATERIALS={
    'asphalt':'asphalt','concrete':'concrete','concrete:plates':'concrete',
    'paving_stones':'paving_unspecified','paved':'paved_unspecified',
    'sett':'stone_sett','cobblestone':'stone_sett','wood':'boardwalk',
    'gravel':'gravel','fine_gravel':'gravel','compacted':'compacted_unspecified',
    'brick':'brick','bricks':'brick','metal':'metal','grass':'grass',
    'dirt':'soil_unspecified','ground':'ground_unspecified','unpaved':'unsealed_unspecified',
}
PRECISE_MATERIALS={'asphalt','concrete','stone_sett','boardwalk','gravel','brick','metal'}


def match_polygon_material_sources(polygons,sources,*,inset_m=.2,minimum_line_m=2.):
    """Match interior line segments/areas, preserving holes and separate levels.

    Sources are projected XY geometries with explicit origin/lineage and labels.
    The inset affects matching only; original polygon boundaries stay unchanged.
    Multiple matches do not count as independent corroboration.
    """
    from shapely.geometry import shape,mapping
    from shapely.strtree import STRtree
    if not 0<=inset_m<=.5 or not 0<minimum_line_m<=5:raise ValueError('Bounded material matching tolerance required')
    geometries=[s['geometry']for s in sources];tree=STRtree(geometries);result=[]
    for feature in polygons:
        g=shape(feature['geometry']);props=feature['properties'];row={'TOID':props['TOID'],
            'source_group':props.get('DescriptiveGroup'),'source_version_date':props.get('VersionDate'),
            'polygon_material_verified':False,'material_candidate':None,'matches':[],
            'status':'unknown','verification_scope':'Matched source segments/areas only, never the whole polygon'}
        if not g.is_valid:row['status']='invalid_geometry';result.append(row);continue
        core=g.buffer(-inset_m)
        if core.is_empty:result.append(row);continue
        polygon_bridge='bridge'in str(props.get('DescriptiveTerm','')).lower()
        for i in tree.query(core):
            source=sources[int(i)];clipped=geometries[int(i)].intersection(core)
            area_source=source['geometry'].geom_type in('Polygon','MultiPolygon')
            measure=clipped.area if area_source else clipped.length
            if measure<(4 if area_source else minimum_line_m):continue
            vertical='unverified'if source.get('bridge',False)!=polygon_bridge or source.get('tunnel',False)else'compatible_mapped_level'
            evidence={k:v for k,v in source.items()if k!='geometry'}
            evidence.update(matched_length_m=float(clipped.length)if not area_source else None,
                matched_area_m2=float(clipped.area)if area_source else None,vertical_compatibility=vertical,
                matched_geometry=mapping(clipped),accepted_material_label=False)
            row['matches'].append(evidence)
        candidates={m['material']for m in row['matches']if m.get('material')in PRECISE_MATERIALS and m['vertical_compatibility']=='compatible_mapped_level'}
        if len(candidates)==1:row.update(status='single_mapped_material_candidate',material_candidate=next(iter(candidates)))
        elif candidates:row['status']='mixed_or_conflicting_mapped_materials'
        elif row['matches']:row['status']='broad_surface_information_only'
        row['candidate_materials']=sorted(candidates)
        row['source_families']=sorted({m['lineage_family']for m in row['matches']})
        row['independent_corroboration_established']=False
        result.append(row)
    return result

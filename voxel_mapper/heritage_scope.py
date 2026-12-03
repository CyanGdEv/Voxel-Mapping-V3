"""One-hop heritage review coverage; never infer that every neighbour is roofless."""
def protected_building_shapes(features, project, distance_m=8):
    from shapely.geometry import shape
    from shapely.ops import transform
    mapped=[(f,transform(project,shape(f['geometry']))) for f in features if f.get('geometry')]
    ruins=[g for f,g in mapped if f['properties'].get('historic')=='ruins' or f['properties'].get('ruins')=='yes' or f['properties'].get('building')=='ruins']
    # Compare only with original ruins, avoiding recursive expansion into modern buildings.
    return [(f.get('id'),g.buffer(distance_m)) for f,g in mapped if (f['properties'].get('building') or f['properties'].get('historic')=='ruins') and any(g.distance(r)<=distance_m for r in ruins)]

"""Merge bounded tiled OS intake without counting shared boundary features twice."""
import json
from pathlib import Path
from collections import Counter

def merge(root):
    reports=json.loads((root/'tile-reports.json').read_text())
    expected={'Topography_TopographicArea','Topography_TopographicLine','Topography_TopographicPoint'}
    if any({x['type']for x in r['layers']}!=expected for r in reports):raise ValueError('Missing expected layer report')
    summary={'complete':all(all(x['complete']for x in r['layers'])for r in reports),'new_requests':sum(r['requests_made']for r in reports),'layers':{}}
    for layer in ['Topography_TopographicArea','Topography_TopographicLine','Topography_TopographicPoint']:
        features={};duplicates=0
        for tile in sorted(root.glob('tile-*')):
            if not tile.is_dir():continue
            p=tile/(layer+'.geojson')
            if not p.exists():continue
            for f in json.loads(p.read_text())['features']:
                ident=f['properties']['TOID']
                if ident in features:
                    if f['geometry']!=features[ident]['geometry']or f['properties']!=features[ident]['properties']:raise ValueError('Conflicting shared feature revision')
                    duplicates+=1
                else:features[ident]=f
        data={'type':'FeatureCollection','crs':{'type':'name','properties':{'name':'EPSG:27700'}},'features':list(features.values())};(root/(layer+'.geojson')).write_text(json.dumps(data))
        summary['layers'][layer]={'unique_features':len(features),'duplicate_tile_observations':duplicates,'classifications':dict(Counter(str(f['properties'].get('DescriptiveGroup'))+' / '+str(f['properties'].get('DescriptiveTerm'))for f in features.values())),'height_attribute_counts':{key:sum(f['properties'].get(key)not in (None,'null','')for f in features.values())for key in ['AbsHMin','AbsH2','AbsHMax','RelH2','RelHMax','HeightAboveDatum','HeightAboveGroundLevel']}}
    (root/'merged-report.json').write_text(json.dumps(summary,indent=2));return summary

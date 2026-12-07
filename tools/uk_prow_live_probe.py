"""Verify a small, licensed public-rights-of-way sample on the live service."""
import json
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

CATALOGUE = 'https://ckan.publishing.service.gov.uk/api/3/action/package_show'
DATASET = '92081172-2856-47d0-8034-a37b57f50c60'
SERVICE = 'https://services2.arcgis.com/LrUbY6lLLgV3tEa5/arcgis/rest/services/PRoW_rowwork_ln_MASTER_view/FeatureServer'
BBOX = [-2.15, 54.94, -2.03, 55.0]


def fetch(url, params):
    request = Request(url + '?' + urlencode(params),
                      headers={'User-Agent': 'VoxelMapper/3 UK public dataset verification'})
    with urlopen(request, timeout=40) as response:
        body = response.read(10_000_001)
    if len(body) > 10_000_000:
        raise ValueError('Response exceeds byte budget')
    result = json.loads(body)
    if not isinstance(result, dict) or result.get('error'):
        raise ValueError('Service returned an error or invalid response')
    return result


def main(output):
    catalogue = fetch(CATALOGUE, {'id': DATASET})
    record = catalogue.get('result', {})
    if not catalogue.get('success') or record.get('license_id') != 'uk-ogl':
        raise ValueError('Catalogue does not confirm the expected OGL licence')
    if not any(r.get('url', '').rstrip('/') == SERVICE for r in record.get('resources', [])):
        raise ValueError('Catalogue does not identify the expected feature service')
    service = fetch(SERVICE, {'f': 'json'})
    layers = service.get('layers', [])
    if not isinstance(layers, list):
        raise ValueError('Feature service did not return layer metadata')
    samples = []
    for item in layers:
        layer_id = item.get('id')
        if not isinstance(layer_id, int):
            continue
        url = SERVICE + '/' + str(layer_id)
        metadata = fetch(url, {'f': 'json'})
        if metadata.get('geometryType') != 'esriGeometryPolyline':
            continue
        query = {'where': '1=1', 'geometry': ','.join(map(str, BBOX)),
                 'geometryType': 'esriGeometryEnvelope', 'inSR': 4326,
                 'spatialRel': 'esriSpatialRelIntersects', 'outSR': 4326,
                 'outFields': '*', 'returnGeometry': 'true', 'resultRecordCount': 5,
                 'f': 'geojson'}
        collection = fetch(url + '/query', query)
        if collection.get('type') != 'FeatureCollection' or not isinstance(collection.get('features'), list):
            raise ValueError('Feature query did not return GeoJSON')
        if not collection['features']:
            continue
        if any((f.get('geometry') or {}).get('type') not in ('LineString', 'MultiLineString')
               for f in collection['features']):
            raise ValueError('Feature query returned unexpected geometry')
        samples.append({'layer': layer_id, 'name': metadata.get('name'),
                        'attribution': metadata.get('copyrightText'),
                        'sample_count': len(collection['features'])})
    if not samples:
        raise ValueError('No supported right-of-way line samples found in the test area')
    from shapely.geometry import shape
    from voxel_mapper.gis_context import write_context_grid
    from voxel_mapper.open_gis import SOURCES, collect

    source = next(s for s in SOURCES if s['id'] == 'northumberland-prow')
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        features, report = collect(BBOX, {'sources': [source['id']]}, root)
        layer = report['layers'][0]
        if layer['status'] != 'available' or not features or layer['coverage_known']:
            raise ValueError('Registry adapter did not return usable unknown-coverage line evidence')
        point = shape(features[0]['geometry']).representative_point()
        bounds = [point.x-.0007, point.y-.0004, point.x+.0007, point.y+.0004]
        grid = write_context_grid(bounds, features, [layer], root)
        if not grid['channels'][0]['mapped_cells'] or grid['channels'][0]['coverage_known']:
            raise ValueError('Rights-of-way line did not reach the contextual grid')
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({'dataset': DATASET, 'licence': 'UK Open Government Licence',
                                  'publisher': (record.get('organization') or {}).get('title'),
                                  'catalogue': 'https://www.data.gov.uk/dataset/' + DATASET,
                                  'service': SERVICE, 'bbox_wgs84': BBOX,
                                  'limitations': 'Line context only; no measured width or surface.',
                                  'samples': samples, 'integration': {
                                      'accepted_features': len(features),
                                      'context_mapped_cells': grid['channels'][0]['mapped_cells'],
                                      'coverage_known': layer['coverage_known']}}, indent=2))
    print('Retrieved public-rights-of-way samples from', len(samples), 'line layer(s)')


if __name__ == '__main__':
    main(sys.argv[1])

"""Discover candidate UK datasets; catalogue metadata is not a licence check."""
import json
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

CATALOGUE = 'https://ckan.publishing.service.gov.uk/api/3/action/package_search'
QUERIES = (
    'Environment Agency vertical aerial photography',
    'Environment Agency oblique aerial photography',
    'Aerial Digimap Getmapping',
    'UKCEH lidar tree canopy',
    'UKCEH land cover 2025',
    'Environment Agency classified lidar point cloud',
    'British Geological Survey geology 10k 50k',
    'British Geological Survey superficial artificial ground',
    'National Library of Scotland historic maps',
    'Historic England open data',
    'Natural England public rights of way',
    'Forestry Commission woodland',
    'Natural Resources Wales lidar',
    'Scottish remote sensing lidar',
    'Northern Ireland coastal lidar',
)


def public_url(value):
    parts = urlsplit(value or '')
    if parts.scheme not in ('http', 'https') or not parts.hostname or parts.username:
        return None
    query = urlencode([(key, value) for key, value in parse_qsl(parts.query)
                       if key.lower() in ('filedatasetid', 'filename')])
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, ''))


def discover(query):
    url = CATALOGUE + '?' + urlencode({'q': query, 'rows': 10})
    request = Request(url, headers={'User-Agent': 'VoxelMapper/3 UK public dataset discovery'})
    with urlopen(request, timeout=30) as response:
        raw = response.read(5_000_001)
    if len(raw) > 5_000_000:
        raise ValueError('Catalogue response exceeds byte budget')
    payload = json.loads(raw)
    if not payload.get('success') or not isinstance(payload.get('result', {}).get('results'), list):
        raise ValueError('Invalid catalogue response')
    results = []
    for item in payload['result']['results']:
        results.append({
            'title': item.get('title'), 'name': item.get('name'),
            'catalogue_url': 'https://www.data.gov.uk/dataset/' + str(item.get('id', '')),
            'licence_id': item.get('license_id'), 'licence_title': item.get('license_title'),
            'description': str(item.get('notes') or '')[:3000],
            'publisher': (item.get('organization') or {}).get('title'),
            'updated': item.get('metadata_modified'),
            'resources': [{'name': r.get('name'), 'format': r.get('format'),
                           'url': public_url(r.get('url'))}
                          for r in item.get('resources', [])],
        })
    return {'query': query, 'status': 'available', 'count': payload['result'].get('count'),
            'candidates': results}


def main(output):
    rows = []
    for query in QUERIES:
        try:
            row = discover(query)
        except (URLError, OSError, ValueError, TypeError, KeyError) as exc:
            row = {'query': query, 'status': 'unavailable', 'error': str(exc)[:300]}
        rows.append(row)
        print(f"{query}: {row['status']}; {row.get('count', 0)} catalogue matches", flush=True)
        time.sleep(0.3)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({
        'catalogue': CATALOGUE,
        'policy': 'Search candidates only; coverage, access, licensing and actual downloads are not verified.',
        'queries': rows,
    }, indent=2))
    if not any(row['status'] == 'available' for row in rows):
        raise SystemExit('UK dataset catalogue was unavailable for every query')


if __name__ == '__main__':
    main(sys.argv[1])

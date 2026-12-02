"""Bounded private OS WFS intake; premium evidence is never open GIS ground truth."""
import json
import os
from pathlib import Path
import requests


def acquire_gardens(output, *, key=None, max_pages=4, bounds=(407170,343130,407750,343405), request_get=None):
    import xml.etree.ElementTree as ET
    key=key or os.environ.get('OS_DATA_HUB_API_KEY')
    if not key:raise ValueError('OS credential unavailable')
    if not 1<=max_pages<=30:raise ValueError('Bounded initial acquisition required')
    output=Path(output);output.mkdir(parents=True,exist_ok=True);output.chmod(0o700)
    if len(bounds)!=4 or not(bounds[0]<bounds[2]and bounds[1]<bounds[3]):raise ValueError('Valid bounded envelope required')
    identity_file=output/'query-bounds.json'
    if identity_file.exists()and json.loads(identity_file.read_text())!=list(bounds):raise ValueError('Cache envelope differs')
    legacy_report=output/'acquisition-report.json'
    if not identity_file.exists()and legacy_report.exists()and json.loads(legacy_report.read_text()).get('bbox_bng')!=list(bounds):raise ValueError('Legacy cache envelope differs')
    identity_file.write_text(json.dumps(list(bounds)));identity_file.chmod(0o600)
    endpoint='https://api.os.uk/features/v1/wfs';calls=0
    request_get=request_get or requests.get
    def get(params):
        nonlocal calls
        if calls>=1+3*max_pages:raise ValueError('Request budget exhausted')
        calls+=1

        try:r=request_get(endpoint,params=dict(params,key=key),timeout=(10,30),allow_redirects=False)
        except requests.RequestException:raise ValueError('OS network request failed; credential omitted')from None
        if r.status_code!=200:raise ValueError('OS status '+str(r.status_code))
        return r
    def save(name,value):
        path=output/name;path.write_text(json.dumps(value,indent=2).replace(key,'[REDACTED]'));path.chmod(0o600)
    report={'scope':'Initial Gardens bounding envelope, not final surveyed AOI','bbox_bng':list(bounds),
        'licence':'Premium OS account terms; redistribution rights unverified','maximum_requests':1+3*max_pages,'layers':[],
        'geometry_confidence':'provider geometry; accuracy unvalidated','elevation_confidence':'not assessed','material_confidence':'not assessed',
        'used_for_block_placement':False}
    try:
        if(output/'advertised-types.json').exists():names=json.loads((output/'advertised-types.json').read_text())
        else:
            capabilities=get({'service':'WFS','request':'GetCapabilities','version':'2.0.0'})
            root=ET.fromstring(capabilities.content)
            names=[n.text for n in root.findall('.//{http://www.opengis.net/wfs/2.0}FeatureType/{http://www.opengis.net/wfs/2.0}Name')]
            save('advertised-types.json',names)
        for suffix in ['Topography_TopographicArea','Topography_TopographicLine','Topography_TopographicPoint']:
            typename=next((n for n in names if n.split(':')[-1]==suffix),None)
            row={'type':suffix,'status':'not_advertised','features':0,'complete':False};report['layers'].append(row)
            if typename is None:continue
            features=[];matched=None
            try:
                for page in range(max_pages):
                    filename=suffix+'-'+str(page)+'.json'
                    if(output/filename).exists():data=json.loads((output/filename).read_text())
                    else:
                        response=get({'service':'WFS','version':'2.0.0','request':'GetFeature','typeNames':typename,
                            'outputFormat':'GEOJSON','srsName':'EPSG:27700',
                            'bbox':','.join(map(str,bounds))+',EPSG:27700','count':100,'startIndex':page*100})
                        data=response.json();save(filename,data)
                    if data.get('type')!='FeatureCollection':raise ValueError('Expected complete feature collection page')
                    batch=data['features'];features.extend(batch)
                    reported=data.get('numberMatched',data.get('totalFeatures'))
                    if str(reported).isdigit():
                        reported=int(reported)
                        if matched is not None and reported!=matched:raise ValueError('Inventory changed during pagination')
                        matched=reported
                    if matched is not None and len(features)>matched:raise ValueError('Page inventory exceeds advertised count')
                    if (matched is not None and len(features)==matched) or (matched is None and len(batch)<100):
                        row['complete']=True;break
                    if len(batch)<100:raise ValueError('Short page before advertised inventory completed')
                ids=[f.get('id')or f.get('properties',{}).get('TOID')or f.get('properties',{}).get('GmlID')for f in features]
                if None in ids or len(ids)!=len(set(ids)):raise ValueError('Missing or repeated feature IDs across pages')
                save(suffix+'.geojson',{'type':'FeatureCollection','crs':{'type':'name','properties':{'name':'EPSG:27700'}},'features':features})
                row.update(status='available'if row['complete']else'partial_page_budget',features=len(features),number_matched=matched)
            except (ValueError,requests.RequestException)as error:row.update(status='failed',error_type=type(error).__name__)
    except (ValueError,requests.RequestException)as error:report.update(status='blocked',error_type=type(error).__name__)
    report['requests_made']=calls;save('acquisition-report.json',report);return report


def acquire_paving(output,*,key=None,bounds=(406912,342896,408960,343984),max_pages=30):
    """Cache bounded surveyed path/road/manmade-surface candidates, without material inference."""
    import hashlib
    import xml.etree.ElementTree as ET
    key=key or os.environ.get('OS_DATA_HUB_API_KEY')
    if not key:raise ValueError('OS credential unavailable')
    if not 1<=max_pages<=30:raise ValueError('Initial park page budget exceeded')
    output=Path(output);output.mkdir(parents=True,exist_ok=True);output.chmod(0o700)
    endpoint='https://api.os.uk/features/v1/wfs';calls=0
    def request(params):
        nonlocal calls
        calls+=1
        try:r=requests.get(endpoint,params=dict(params,key=key),timeout=(10,45),allow_redirects=False)
        except requests.RequestException:raise ValueError('OS network request failed; credential omitted')from None
        if r.status_code!=200:raise ValueError('OS WFS status '+str(r.status_code)+': '+r.text.replace(key,'[REDACTED]')[:600])
        return r
    schema_file=output/'schema.xml'
    if not schema_file.exists():
        r=request({'service':'WFS','version':'2.0.0','request':'DescribeFeatureType','typeNames':'Topography_TopographicArea'})
        schema_file.write_bytes(r.content.replace(key.encode(),b'[REDACTED]'));schema_file.chmod(0o600)
    schema=ET.fromstring(schema_file.read_bytes());geometry=next((e.attrib['name']for e in schema.iter()if e.attrib.get('type','').startswith('gml:')and 'name'in e.attrib),None)
    if not geometry:raise ValueError('No advertised geometry property')
    west,south,east,north=bounds
    filter_xml=f'''<fes:Filter xmlns:fes="http://www.opengis.net/fes/2.0" xmlns:gml="http://www.opengis.net/gml/3.2"><fes:And><fes:BBOX><fes:ValueReference>{geometry}</fes:ValueReference><gml:Envelope srsName="EPSG:27700"><gml:lowerCorner>{west} {south}</gml:lowerCorner><gml:upperCorner>{east} {north}</gml:upperCorner></gml:Envelope></fes:BBOX><fes:Or><fes:PropertyIsLike wildCard="*" singleChar="?" escapeChar="!"><fes:ValueReference>DescriptiveGroup</fes:ValueReference><fes:Literal>*Path*</fes:Literal></fes:PropertyIsLike><fes:PropertyIsLike wildCard="*" singleChar="?" escapeChar="!"><fes:ValueReference>DescriptiveGroup</fes:ValueReference><fes:Literal>*Road Or Track*</fes:Literal></fes:PropertyIsLike><fes:And><fes:PropertyIsEqualTo><fes:ValueReference>DescriptiveGroup</fes:ValueReference><fes:Literal>General Surface</fes:Literal></fes:PropertyIsEqualTo><fes:PropertyIsEqualTo><fes:ValueReference>Make</fes:ValueReference><fes:Literal>Manmade</fes:Literal></fes:PropertyIsEqualTo></fes:And></fes:Or></fes:And></fes:Filter>'''
    identity=hashlib.sha256(filter_xml.encode()).hexdigest();features=[];seen=set();complete=False
    for page in range(max_pages):
        path=output/(identity+'-'+str(page)+'.json')
        if path.exists():data=json.loads(path.read_text())
        else:
            response=request({'service':'WFS','version':'2.0.0','request':'GetFeature','typeNames':'Topography_TopographicArea','outputFormat':'GEOJSON','srsName':'EPSG:27700','filter':filter_xml,'count':100,'startIndex':page*100})
            data=response.json();path.write_text(json.dumps(data).replace(key,'[REDACTED]'));path.chmod(0o600)
        if data.get('type')!='FeatureCollection':raise ValueError('Unexpected OS feature response')
        batch=data['features']
        for f in batch:
            identity_id=f.get('properties',{}).get('TOID')
            if not identity_id or identity_id in seen:raise ValueError('Pagination contains missing/repeated TOIDs')
            seen.add(identity_id);features.append(f)
        if len(batch)<100:complete=True;break
    result={'type':'FeatureCollection','crs':{'type':'name','properties':{'name':'EPSG:27700'}},'features':features}
    path=output/'surface-candidates.geojson';path.write_text(json.dumps(result));path.chmod(0o600)
    report={'schema':'park-surveyed-surface-intake-v1','bounds_bng':list(bounds),'complete':complete,'features':len(features),'requests_made':calls,'maximum_requests':31,'page_limit':max_pages,'query_sha256':identity,'source':'OS MasterMap Topography via OS Features API','licence':'Premium OS account terms; redistribution unverified','material_labels_inferred':False,'source_file_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
    path=output/'report.json';path.write_text(json.dumps(report,indent=2));path.chmod(0o600)
    return report


def acquire_ngd_path_surfaces(output,*,key=None,bounds=(406912,342896,408960,343984),max_pages=8):
    """Bounded NGD Path Link intake; surface categories are broad constraints."""
    from pyproj import Transformer
    from urllib.parse import urlsplit,urljoin,parse_qsl
    import hashlib
    key=key or os.environ.get('OS_DATA_HUB_API_KEY')
    if not key:raise ValueError('OS credential unavailable')
    if not 1<=max_pages<=8:raise ValueError('Bounded NGD page budget required')
    output=Path(output);output.mkdir(parents=True,exist_ok=True);output.chmod(0o700)
    endpoint='https://api.os.uk/features/ngd/ofa/v1/collections/trn-ntwk-pathlink-3/items'
    bbox=Transformer.from_crs(27700,4326,always_xy=True).transform_bounds(*bounds)
    params={'bbox':','.join(map(str,bbox)),'limit':100};features=[];seen=set();calls=0;complete=False
    for page in range(max_pages):
        identity=hashlib.sha256(json.dumps(params,sort_keys=True).encode()).hexdigest();path=output/(identity+'.json')
        if path.exists():data=json.loads(path.read_text())
        else:
            calls+=1
            try:r=requests.get(endpoint,params=dict(params,key=key),timeout=(10,40),allow_redirects=False)
            except requests.RequestException:raise ValueError('NGD request failed; credential omitted')from None
            if r.status_code!=200:raise ValueError('NGD status '+str(r.status_code))
            data=r.json();path.write_text(json.dumps(data).replace(key,'[REDACTED]'));path.chmod(0o600)
        if data.get('type')!='FeatureCollection':raise ValueError('NGD feature collection required')
        for f in data['features']:
            identity_id=f.get('id')or f.get('properties',{}).get('osid')
            if not identity_id or identity_id in seen:raise ValueError('NGD repeated/missing feature identity')
            seen.add(identity_id);features.append(f)
        next_link=next((l['href']for l in data.get('links',[])if l.get('rel')=='next'),None)
        if next_link is None:complete=True;break
        params=safe_ngd_next_params(endpoint,next_link)
    path=output/'path-surfaces.geojson';path.write_text(json.dumps({'type':'FeatureCollection','features':features}));path.chmod(0o600)
    from collections import Counter
    report={'schema':'ngd-path-surface-intake-v1','collection':'trn-ntwk-pathlink-3','complete':complete,'features':len(features),'requests_made':calls,
        'bounds_bng':list(bounds),'coordinate_crs':'OGC CRS84 longitude/latitude; only XY used','surface_types':dict(Counter(f['properties'].get('surfacetype','null')for f in features)),
        'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'lineage_family':'ordnance-survey','licence':'Premium OS account terms; redistribution unverified',
        'material_policy':'Sealed/unsealed constraints only; no brick/asphalt/concrete/stone inference from sealed.'}
    path=output/'report.json';path.write_text(json.dumps(report,indent=2));path.chmod(0o600);return report


def safe_ngd_next_params(endpoint,next_link):
    """Never forward credentials to an untrusted pagination destination."""
    from urllib.parse import urlsplit,urljoin,parse_qsl
    parts=urlsplit(urljoin(endpoint,next_link));expected=urlsplit(endpoint)
    if parts.scheme!='https'or parts.netloc!=expected.netloc or parts.path!=expected.path:raise ValueError('Untrusted NGD pagination destination')
    return {k:v for k,v in parse_qsl(parts.query)if k.lower()not in('key','access_token','token')}

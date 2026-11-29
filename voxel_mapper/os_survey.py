"""Bounded private OS WFS intake; premium evidence is never open GIS ground truth."""
import json
import os
from pathlib import Path
import requests


def acquire_gardens(output, *, key=None, max_pages=4):
    import xml.etree.ElementTree as ET
    key=key or os.environ.get('OS_DATA_HUB_API_KEY')
    if not key:raise ValueError('OS credential unavailable')
    if not 1<=max_pages<=4:raise ValueError('Bounded initial acquisition required')
    output=Path(output);output.mkdir(parents=True,exist_ok=True);output.chmod(0o700)
    endpoint='https://api.os.uk/features/v1/wfs';calls=0
    def get(params):
        nonlocal calls
        if calls>=13:raise ValueError('Request budget exhausted')
        calls+=1
        r=requests.get(endpoint,params=dict(params,key=key),timeout=(10,30),allow_redirects=False)
        if r.status_code!=200:raise ValueError('OS status '+str(r.status_code))
        return r
    def save(name,value):
        path=output/name;path.write_text(json.dumps(value,indent=2).replace(key,'[REDACTED]'));path.chmod(0o600)
    report={'scope':'Initial Gardens bounding envelope, not final surveyed AOI','bbox_bng':[407170,343130,407750,343405],
        'licence':'Premium OS account terms; redistribution rights unverified','maximum_requests':13,'layers':[],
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
                            'bbox':'407170,343130,407750,343405,EPSG:27700','count':100,'startIndex':page*100})
                        data=response.json();save(filename,data)
                    if data.get('type')!='FeatureCollection':raise ValueError('Expected complete feature collection page')
                    batch=data['features'];features.extend(batch);matched=data.get('numberMatched',data.get('totalFeatures'))
                    if len(batch)<100 or (str(matched).isdigit()and len(features)>=int(matched)):
                        row['complete']=True;break
                ids=[f.get('id')or f.get('properties',{}).get('TOID')or f.get('properties',{}).get('GmlID')for f in features]
                if None in ids or len(ids)!=len(set(ids)):raise ValueError('Missing or repeated feature IDs across pages')
                save(suffix+'.geojson',{'type':'FeatureCollection','crs':{'type':'name','properties':{'name':'EPSG:27700'}},'features':features})
                row.update(status='available'if row['complete']else'partial_page_budget',features=len(features),number_matched=matched)
            except (ValueError,requests.RequestException)as error:row.update(status='failed',error_type=type(error).__name__)
    except (ValueError,requests.RequestException)as error:report.update(status='blocked',error_type=type(error).__name__)
    report['requests_made']=calls;save('acquisition-report.json',report);return report

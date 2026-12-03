"""Metadata-only checks for the actual high-detail reconstruction products."""
import uuid
import xml.etree.ElementTree as ET
import requests

def test(acquisition,key):
    if not key:raise ValueError('Save an OS Data Hub key first')
    job='backend-check:'+uuid.uuid4().hex
    def get(url,params=None):
        acquisition.reserve('os-features-ngd',job)
        try:r=requests.get(url,params=params,headers={'key':key},timeout=(10,30),allow_redirects=False)
        except requests.RequestException:raise ValueError('OS connection failed; credentials were not logged') from None
        if r.status_code in (401,403):raise ValueError('OS authentication or product permission denied. Enable OS Features (MasterMap) and OS NGD in your project.')
        if r.status_code==429:raise ValueError('OS provider rate or quota limit reached')
        if r.status_code!=200:raise ValueError('OS metadata service unavailable')
        return r
    r=get('https://api.os.uk/features/v1/wfs',{'service':'WFS','request':'GetCapabilities','version':'2.0.0'})
    names={node.text.split(':')[-1] for node in ET.fromstring(r.content).iter() if node.tag.endswith('Name') and node.text}
    needed={'Topography_TopographicArea','Topography_TopographicLine','Topography_TopographicPoint'}
    if not needed<=names:raise ValueError('OS Features key does not advertise the required MasterMap area, line and point datasets')
    r=get('https://api.os.uk/features/ngd/ofa/v1/collections')
    if not isinstance(r.json().get('collections'),list) or not r.json()['collections']:raise ValueError('OS NGD collections are unavailable for this key')
    return 'OS MasterMap and NGD metadata connected. Generation will enforce coverage, pagination, data integrity and your request budgets.'

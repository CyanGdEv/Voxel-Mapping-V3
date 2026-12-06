"""OS raster requests use vault credentials in headers, never in URLs."""
import base64
import requests
import uuid

_MAP_SESSION="map:"+uuid.uuid4().hex

def tile(acquisition, z, x, y):
    if any(isinstance(v,bool) or not isinstance(v,int) for v in (z,x,y)) or not 0 <= z <= 20 or not (0 <= x < 2**z and 0 <= y < 2**z):
        raise ValueError('Invalid map tile')
    import keyring
    key=keyring.get_password('VoxelMapperStudio','os-data-hub')
    if not key:
        raise ValueError('Save an OS Data Hub project key first. Enable OS Maps API in that project.')
    def load():
        try:
            response=requests.get(f'https://api.os.uk/maps/raster/v1/zxy/Outdoor_3857/{z}/{x}/{y}.png',headers={'key':key},timeout=20,allow_redirects=False)
        except requests.RequestException:
            raise ValueError('OS map connection failed. Check connectivity.') from None
        if response.status_code in (401,403):
            raise ValueError('OS authentication or permission denied. Check the key and enable OS Maps API in your project.')
        if response.status_code == 429:
            raise ValueError('OS provider rate or quota limit reached.')
        if response.status_code != 200 or not response.content.startswith(b'\x89PNG\r\n\x1a\n'):
            raise ValueError('OS map tile unavailable for this area or zoom.')
        return 'data:image/png;base64,'+base64.b64encode(response.content).decode('ascii')
    # OS lists premium master-map viewing at £0.0331 per 15-tile view;
    # reserve a conservative per-tile estimate for premium zoom levels.
    return acquisition.cached(f'os-map:Outdoor_3857:{z}:{x}:{y}',load,'os-maps',_MAP_SESSION,
                             cost_millipence=221 if z>=17 else 0,persistent=True)[0]

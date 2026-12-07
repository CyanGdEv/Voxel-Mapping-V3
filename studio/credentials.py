"""OS-native credential vault only. Never fall back to plaintext keyring."""
import xml.etree.ElementTree as ET
from studio.budget import reserve, BudgetExceeded

SERVICE="Voxel Mapper Studio"
ACCOUNT="OS Data Hub"
ENDPOINT="https://api.os.uk/features/v1/wfs"
ALLOWED={"keyring.backends.Windows","keyring.backends.macOS","keyring.backends.SecretService","keyring.backends.kwallet"}

def vault():
    try:
        import keyring
        backend=keyring.get_keyring()
        if type(backend).__module__ not in ALLOWED:raise RuntimeError()
        return backend
    except Exception:
        raise ValueError("OS credential vault unavailable. Install the Studio extra and configure your system credential manager.") from None

def get_key():
    try:return vault().get_password(SERVICE,ACCOUNT)
    except Exception:raise ValueError("Unable to read OS credential vault.") from None

def status():
    try:return {"vault_available":True,"stored":bool(get_key())}
    except ValueError:return {"vault_available":False,"stored":False}

def store(key):
    if not isinstance(key,str) or not 8<=len(key)<=512 or any(not c.isascii() or c.isspace() or ord(c)<33 or ord(c)>126 for c in key):
        raise ValueError("Enter a valid API key without whitespace.")
    try:vault().set_password(SERVICE,ACCOUNT,key)
    except Exception:raise ValueError("Unable to save key in OS credential vault.") from None
    return {"stored":True}

def remove():
    try:
        backend=vault()
        if backend.get_password(SERVICE,ACCOUNT):backend.delete_password(SERVICE,ACCOUNT)
    except Exception:raise ValueError("Unable to remove stored credential.") from None
    return {"stored":False}

def test_connection():
    key=get_key()
    if not key:raise ValueError("Save an OS Data Hub key first.")
    import requests
    reserve("OS Data Hub")
    # Fixed provider endpoint, no redirects. OS WFS uses the key query
    # parameter; never expose the request URL or errors to the client.
    try:
        with requests.Session() as session:
            session.trust_env=False
            with session.get(ENDPOINT,params={"service":"WFS","version":"2.0.0","request":"GetCapabilities","key":key},
                             timeout=(10,20),allow_redirects=False,stream=True) as r:
                code=r.status_code
                if code in (401,403):return {"status":"denied","message":"OS rejected authentication or product permissions."}
                if code==429:return {"status":"limited","message":"OS provider rate limit reached."}
                if code!=200:return {"status":"unavailable","message":f"OS returned HTTP {code}."}
                raw=bytearray()
                for chunk in r.iter_content(65536):
                    raw.extend(chunk)
                    if len(raw)>2_000_000:return {"status":"unavailable","message":"Capabilities response exceeded safe size."}
        root=ET.fromstring(raw)
        names={n.text.split(":")[-1] for n in root.findall(".//{http://www.opengis.net/wfs/2.0}FeatureType/{http://www.opengis.net/wfs/2.0}Name") if n.text}
        required={"Topography_TopographicArea","Topography_TopographicLine","Topography_TopographicPoint"}
        if not required<=names:return {"status":"incomplete","message":"Required MasterMap WFS layers not advertised. Check project products."}
        return {"status":"advertised","message":"Required WFS layers advertised. Feature access, quota and licensing remain unverified."}
    except Exception:return {"status":"unavailable","message":"OS connection or capabilities response failed."}
